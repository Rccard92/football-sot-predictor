"""Job della pipeline live V4 (docs/v4/ROADMAP.md, Fase 0 e Fase 3; docs/v4/API.md, job admin).

Ogni job: una riga `cecchino_v4_jobs` (uuid, heartbeat, contatore chiamate, risultato), un solo job
dello stesso nome in esecuzione, job senza heartbeat da 30 minuti marcati `stale`. Il budget e' del
client (`V4ApiClient.ensure_budget`): `BudgetGuardStop` e quota esaurita chiudono il job in `failed`
con il messaggio, lasciando in tabella quanto gia' salvato (i job sono ripristinabili).

Persistenza qui, calcolo puro in `normalize.py`. Le quote finiscono solo nel registro.
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from sqlalchemy import JSON, case, func, or_, select, text, update
from sqlalchemy.orm import Session

from app.services.api_football_client import ApiFootballError, ApiFootballQuotaExhausted
from app.services.api_usage_context import BudgetGuardStop
from app.models.cecchino_v4 import (
    CecchinoV4Fixture,
    CecchinoV4FixtureFull,
    CecchinoV4Injury,
    CecchinoV4Job,
    CecchinoV4LeagueDay,
    CecchinoV4OddsSnapshot,
    CecchinoV4PlayerMinutes,
    CecchinoV4PlayerOdds,
    CecchinoV4TeamMap,
)
from app.services.cecchino_v4 import settings as v4_settings
from app.services.cecchino_v4.constants import (
    BOOKMAKER_BET365_ID,
    BOOKMAKER_BETFAIR_ID,
    BOOKMAKERS,
    CLOSING_MINUTES_BEFORE_KICKOFF,
    FIXTURE_HORIZON_DAYS,
    LEAGUE_BY_CODE,
    LEAGUES,
)
from app.services.cecchino_v4.history.team_mapping import map_team_detail
from app.services.cecchino_v4.live.client import V4ApiClient, api_calls_today
from app.services.cecchino_v4.live.normalize import (
    COVERAGE_FAMILIES,
    FINAL_STATUSES,
    LINEUPS_OFFICIAL,
    ROME_TZ,
    api_season_for,
    market_family,
    normalize_events,
    normalize_fixture,
    normalize_injuries,
    normalize_lineups,
    normalize_odds_item,
    normalize_players,
    norm_player_name,
    reconcile_roster,
    normalize_standings,
    link_player_name,
    player_lines_of,
    normalize_statistics,
    odds_item_fixture_id,
    rome_date,
    snapshot_kind_for,
)

logger = logging.getLogger(__name__)

STALE_MINUTES = 30
HEARTBEAT_EVERY_ITEMS = 5
POST_MATCH_DELAY = timedelta(hours=2)
POST_MATCH_REFRESH_DAYS = 3
LINEUPS_WINDOW = timedelta(minutes=65)
CLOSING_WINDOW = timedelta(minutes=CLOSING_MINUTES_BEFORE_KICKOFF + 5)
SNAPSHOT_REPEAT_GAP = timedelta(hours=3)
ODDS_SNAPSHOT_DAYS = 3  # oggi, domani, dopodomani
COVERAGE_DAYS = 7
TEAM_MAP_MIN_CONFIDENCE = 0.80

JOB_RUNNING = "running"
JOB_DONE = "done"
JOB_FAILED = "failed"
JOB_STALE = "stale"

FIXTURE_UPDATABLE_FIELDS = (
    "league_code", "api_league_id", "competition", "season_label", "round", "match_date", "kickoff_at",
    "status", "home_team_api_id", "away_team_api_id", "home_team", "away_team", "referee", "venue_city",
)


class JobAlreadyRunning(Exception):
    """Esiste gia' un job con lo stesso nome in esecuzione."""


class UnknownJob(Exception):
    """Nome di job non previsto."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _json_missing(column):
    """Colonna JSON vuota: SQL NULL oppure JSON `null` (SQLAlchemy salva Python None come 'null')."""
    return or_(column.is_(None), column == JSON.NULL)


def _aware(dt: datetime | None) -> datetime | None:
    """SQLite restituisce datetime senza fuso: li trattiamo come UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


# --- contesto di esecuzione -----------------------------------------------------------------------------
@dataclass
class JobContext:
    db: Session
    job: CecchinoV4Job
    client: V4ApiClient
    now: datetime
    params: dict[str, Any]
    history_names: dict[str, set[str]] | None = None
    clock: Callable[[], datetime] = field(default=_utcnow)
    _items: int = 0

    @property
    def today(self) -> date:
        return rome_date(self.now)

    def season(self, day: date | None = None) -> int:
        if self.params.get("season") is not None:
            return int(self.params["season"])
        return api_season_for(day or self.today)

    def heartbeat(self, step: str | None = None, progress: float | None = None, *, force: bool = False) -> None:
        self._items += 1
        if not force and self._items % HEARTBEAT_EVERY_ITEMS != 0:
            return
        self.job.heartbeat_at = self.clock()
        if step is not None:
            self.job.step = str(step)[:160]
        if progress is not None:
            self.job.progress_pct = float(max(0.0, min(100.0, progress)))
        self.job.api_calls = int(self.client.calls)
        self.db.commit()

    def names_for(self, league_code: str) -> set[str]:
        if self.history_names is None:
            from app.services.cecchino_v4.history.team_mapping import load_history_team_names

            self.history_names = load_history_team_names(include_lockbox=True)
        return self.history_names.get(league_code, set())


# --- campionati con mercati statistici ------------------------------------------------------------------------
STAT_COVERAGE_LOOKBACK_DAYS = 10
STAT_COVERAGE_MIN_SNAPSHOTS = 3


def league_stat_coverage(db: Session, *, now: datetime | None = None) -> dict[str, dict[str, Any]]:
    """Per campionato: istantanee recenti e quante contengono almeno un mercato statistico (STAT:...).
    `active` e' False solo quando ci sono abbastanza istantanee e nessuna ha mercati statistici."""
    ref = now or _utcnow()
    since = ref - timedelta(days=STAT_COVERAGE_LOOKBACK_DAYS)
    rows = db.execute(
        select(CecchinoV4Fixture.league_code, CecchinoV4OddsSnapshot.markets_json)
        .join(CecchinoV4OddsSnapshot, CecchinoV4OddsSnapshot.fixture_id == CecchinoV4Fixture.id)
        .where(CecchinoV4OddsSnapshot.taken_at >= since)
    ).all()
    out: dict[str, dict[str, Any]] = {lg.code: {"snapshots": 0, "with_stats": 0, "stats": set()} for lg in LEAGUES}
    for code, markets in rows:
        rec = out.setdefault(code, {"snapshots": 0, "with_stats": 0, "stats": set()})
        rec["snapshots"] += 1
        keys = [k for k in (markets or {}) if str(k).startswith("STAT:")]
        if keys:
            rec["with_stats"] += 1
            rec["stats"].update(k.split(":")[1] for k in keys)
    for code, rec in out.items():
        rec["active"] = not (rec["snapshots"] >= STAT_COVERAGE_MIN_SNAPSHOTS and rec["with_stats"] == 0)
        rec["stats"] = sorted(rec["stats"])
    return out


def _leagues_with_stat_markets(ctx: JobContext):
    """Campionati da leggere: quelli non ancora osservati o con almeno un mercato statistico recente."""
    coverage = league_stat_coverage(ctx.db, now=ctx.now)
    selected = _selected_leagues(ctx)
    if ctx.params.get("league_code"):
        return selected
    return tuple(lg for lg in selected if coverage.get(lg.code, {}).get("active", True))


# --- job: gestione righe ---------------------------------------------------------------------------------
def mark_stale_jobs(db: Session, *, now: datetime | None = None, stale_minutes: int = STALE_MINUTES) -> int:
    """Job `running` senza heartbeat da `stale_minutes` -> `stale`. Ritorna quanti."""
    ref = now or _utcnow()
    cutoff = ref - timedelta(minutes=stale_minutes)
    rows = list(db.scalars(select(CecchinoV4Job).where(CecchinoV4Job.status == JOB_RUNNING, CecchinoV4Job.heartbeat_at < cutoff)).all())
    for row in rows:
        row.status = JOB_STALE
        row.finished_at = ref
        row.error_message = f"Nessun heartbeat da oltre {stale_minutes} minuti: job considerato fermo."
    if rows:
        db.commit()
    return len(rows)


def running_job(db: Session, name: str) -> CecchinoV4Job | None:
    return db.scalars(select(CecchinoV4Job).where(CecchinoV4Job.name == name, CecchinoV4Job.status == JOB_RUNNING).limit(1)).first()


def recent_jobs(db: Session, *, limit: int = 30) -> list[dict[str, Any]]:
    rows = db.scalars(select(CecchinoV4Job).order_by(CecchinoV4Job.created_at.desc()).limit(int(limit))).all()
    return [job_to_dict(r) for r in rows]


def job_to_dict(job: CecchinoV4Job) -> dict[str, Any]:
    def iso(dt: datetime | None) -> str | None:
        a = _aware(dt)
        return a.isoformat() if a else None

    return {
        "job_id": job.id,
        "name": job.name,
        "status": job.status,
        "params": job.params_json or {},
        "progress_pct": float(job.progress_pct or 0.0),
        "step": job.step,
        "api_calls": int(job.api_calls or 0),
        "result": job.result_json,
        "error_message": job.error_message,
        "heartbeat_at": iso(job.heartbeat_at),
        "created_at": iso(job.created_at),
        "finished_at": iso(job.finished_at),
    }


def run_job(
    db: Session,
    name: str,
    *,
    client: V4ApiClient,
    params: dict[str, Any] | None = None,
    now: datetime | None = None,
    history_names: dict[str, set[str]] | None = None,
) -> CecchinoV4Job:
    """Esegue il job `name` e ritorna la riga `CecchinoV4Job` aggiornata (status done|failed)."""
    if name not in JOBS:
        raise UnknownJob(f"Job sconosciuto: {name}. Disponibili: {', '.join(JOBS)}")
    clock: Callable[[], datetime] = (lambda: now) if now is not None else _utcnow
    started = clock()
    mark_stale_jobs(db, now=started)
    if running_job(db, name) is not None:
        raise JobAlreadyRunning(f"Job '{name}' gia' in esecuzione.")

    job = CecchinoV4Job(
        id=str(uuid.uuid4()),
        name=name,
        status=JOB_RUNNING,
        params_json=dict(params or {}) or None,
        progress_pct=0.0,
        step="avvio",
        api_calls=0,
        heartbeat_at=started,
        created_at=started,
    )
    db.add(job)
    db.commit()

    ctx = JobContext(db=db, job=job, client=client, now=started, params=dict(params or {}), history_names=history_names, clock=clock)
    client.bind(db, job_id=job.id, scan_date=ctx.today)
    try:
        client.ensure_budget(db)
        result = JOBS[name](ctx)
        job.status = JOB_DONE
        job.result_json = result
        job.progress_pct = 100.0
        job.step = "completato"
    except BudgetGuardStop as exc:
        db.rollback()
        job.status = JOB_FAILED
        job.error_message = f"Arresto budget: {exc.message}"
        job.result_json = {"budget": exc.details}
        logger.warning("V4 job %s fermato dal budget: %s", name, exc.message)
    except ApiFootballQuotaExhausted as exc:
        db.rollback()
        job.status = JOB_FAILED
        job.error_message = f"Quota API-Football esaurita: {exc}"
        logger.warning("V4 job %s: quota esaurita", name)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        job.status = JOB_FAILED
        job.error_message = f"{type(exc).__name__}: {exc}"[:2000]
        logger.exception("V4 job %s fallito", name)
    finally:
        job.api_calls = int(client.calls)
        job.heartbeat_at = clock()
        job.finished_at = clock()
        db.add(job)
        db.commit()
    return job


# --- persistenza fixture e mappa squadre ---------------------------------------------------------------------
def _map_team(ctx: JobContext, league_code: str, api_team_id: int, api_name: str) -> str | None:
    row = ctx.db.scalars(
        select(CecchinoV4TeamMap).where(CecchinoV4TeamMap.league_code == league_code, CecchinoV4TeamMap.api_team_id == int(api_team_id)).limit(1)
    ).first()
    if row is not None:
        if row.verified or row.confidence >= TEAM_MAP_MIN_CONFIDENCE:
            return row.history_team_name
        return None
    detail = map_team_detail(league_code, api_name, ctx.names_for(league_code))
    row = CecchinoV4TeamMap(
        league_code=league_code,
        api_team_id=int(api_team_id),
        api_team_name=str(api_name)[:128],
        history_team_name=detail.history_name,
        confidence=float(detail.confidence),
        verified=False,
    )
    ctx.db.add(row)
    ctx.db.flush()
    return detail.history_name if detail.confidence >= TEAM_MAP_MIN_CONFIDENCE else None


def upsert_fixture(ctx: JobContext, fields: dict[str, Any]) -> tuple[CecchinoV4Fixture, bool]:
    """Inserisce o aggiorna per `api_fixture_id`; non tocca statistiche, eventi e formazioni gia' salvate."""
    fx = ctx.db.scalars(select(CecchinoV4Fixture).where(CecchinoV4Fixture.api_fixture_id == fields["api_fixture_id"]).limit(1)).first()
    created = fx is None
    if created:
        fx = CecchinoV4Fixture(api_fixture_id=fields["api_fixture_id"])
        ctx.db.add(fx)
    for key in FIXTURE_UPDATABLE_FIELDS:
        setattr(fx, key, fields[key])
    for key in ("ft_home", "ft_away", "ht_home", "ht_away"):
        if fields.get(key) is not None:
            setattr(fx, key, fields[key])
    fx.home_team_history = _map_team(ctx, fields["league_code"], fields["home_team_api_id"], fields["home_team"])
    fx.away_team_history = _map_team(ctx, fields["league_code"], fields["away_team_api_id"], fields["away_team"])
    ctx.db.flush()
    return fx, created


def _upsert_fixture_items(ctx: JobContext, items: list[dict[str, Any]]) -> dict[str, int]:
    seen = created = 0
    for item in items:
        fields = normalize_fixture(item)
        if fields is None:
            continue
        seen += 1
        _, was_created = upsert_fixture(ctx, fields)
        created += int(was_created)
    return {"seen": seen, "created": created}


def _unmapped_teams(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(CecchinoV4TeamMap).where(CecchinoV4TeamMap.verified.is_(False), CecchinoV4TeamMap.confidence < TEAM_MAP_MIN_CONFIDENCE)
    ).all()
    return [
        {"league_code": r.league_code, "api_team_id": r.api_team_id, "api_team_name": r.api_team_name, "candidate": r.history_team_name, "confidence": round(float(r.confidence), 3)}
        for r in rows
    ]


# --- job: fixture -----------------------------------------------------------------------------------------------
def job_fixtures(ctx: JobContext) -> dict[str, Any]:
    """Partite dei 16 campionati da oggi a oggi + FIXTURE_HORIZON_DAYS: una chiamata per data."""
    start = _param_date(ctx.params.get("date")) or ctx.today
    horizon = int(ctx.params.get("days", FIXTURE_HORIZON_DAYS))
    days = [start + timedelta(days=i) for i in range(horizon + 1)]
    seen = created = 0
    for i, day in enumerate(days):
        items = ctx.client.fixtures_by_date(day)
        counts = _upsert_fixture_items(ctx, items)
        seen += counts["seen"]
        created += counts["created"]
        ctx.db.commit()
        ctx.heartbeat(f"fixture {day.isoformat()}", (i + 1) / len(days) * 100.0, force=True)
    return {"dates": [d.isoformat() for d in days], "fixtures_seen": seen, "created": created, "updated": seen - created, "unmapped_teams": _unmapped_teams(ctx.db)}


def _param_date(raw: Any) -> date | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, date):
        return raw
    return date.fromisoformat(str(raw))


# --- job: post partita -------------------------------------------------------------------------------------------
def process_post_match(ctx: JobContext, fx: CecchinoV4Fixture, *, with_lineups: bool = False) -> dict[str, bool]:
    """Statistiche, eventi, minuti giocatori (ed eventualmente formazioni) di una partita finita. Commit alla fine."""
    done = {"stats": False, "events": False, "players": False, "lineups": False, "score": False}
    fid = int(fx.api_fixture_id)
    home, away = int(fx.home_team_api_id), int(fx.away_team_api_id)

    if fx.ft_home is None or fx.ft_away is None:
        item = ctx.client.fixture_by_id(fid)
        fields = normalize_fixture(item) if item else None
        if fields:
            for key in ("status", "ft_home", "ft_away", "ht_home", "ht_away"):
                if fields.get(key) is not None:
                    setattr(fx, key, fields[key])
            done["score"] = True

    stats = normalize_statistics(ctx.client.fixture_statistics(fid), home, away)
    if stats is not None:
        fx.stats_json = stats
        fx.stats_fetched_at = ctx.clock()
        done["stats"] = True

    events = normalize_events(ctx.client.fixture_events(fid), home, away)
    if events:
        fx.events_json = events
        done["events"] = True

    players = apply_lineup_starters(fx, normalize_players(ctx.client.fixture_players(fid)))
    if players:
        for old in ctx.db.scalars(select(CecchinoV4PlayerMinutes).where(CecchinoV4PlayerMinutes.fixture_id == fx.id)).all():
            ctx.db.delete(old)
        ctx.db.flush()
        for p in players:
            ctx.db.add(CecchinoV4PlayerMinutes(fixture_id=fx.id, **p))
        fx.player_stats_fetched_at = ctx.clock()
        done["players"] = True

    if with_lineups and fx.lineups_status != LINEUPS_OFFICIAL:
        lineups, status = normalize_lineups(ctx.client.fixture_lineups(fid), home, away, fetched_at=ctx.clock())
        if lineups is not None:
            fx.lineups_json = lineups
            fx.lineups_status = status
            done["lineups"] = status == LINEUPS_OFFICIAL

    ctx.db.commit()
    return done


def _refresh_unfinished(ctx: JobContext) -> int:
    """Partite in tabella non ancora finali ma con calcio d'inizio passato: una chiamata per data per aggiornare stato e risultato."""
    cutoff = ctx.now - POST_MATCH_DELAY
    floor = ctx.now - timedelta(days=POST_MATCH_REFRESH_DAYS)
    rows = ctx.db.scalars(
        select(CecchinoV4Fixture.match_date)
        .where(CecchinoV4Fixture.status.notin_(tuple(FINAL_STATUSES)), CecchinoV4Fixture.kickoff_at < cutoff, CecchinoV4Fixture.kickoff_at >= floor)
        .distinct()
    ).all()
    dates = sorted({d if isinstance(d, date) else date.fromisoformat(str(d)) for d in rows})
    for day in dates:
        _upsert_fixture_items(ctx, ctx.client.fixtures_by_date(day))
        ctx.db.commit()
    return len(dates)


# Le partite storiche caricate da history_players (senza statistiche per scelta) non devono finire nel post partita.
POST_MATCH_MAX_AGE_DAYS = 14


def job_post_match(ctx: JobContext) -> dict[str, Any]:
    refreshed = _refresh_unfinished(ctx)
    cutoff = ctx.now - POST_MATCH_DELAY
    floor = ctx.now - timedelta(days=POST_MATCH_MAX_AGE_DAYS)
    rows = list(
        ctx.db.scalars(
            select(CecchinoV4Fixture)
            .where(
                CecchinoV4Fixture.status.in_(tuple(FINAL_STATUSES)),
                _json_missing(CecchinoV4Fixture.stats_json),
                CecchinoV4Fixture.kickoff_at < cutoff,
                CecchinoV4Fixture.kickoff_at >= floor,
            )
            .order_by(CecchinoV4Fixture.kickoff_at)
        ).all()
    )
    limit = ctx.params.get("limit")
    if limit:
        rows = rows[: int(limit)]
    processed = with_stats = 0
    for i, fx in enumerate(rows):
        done = process_post_match(ctx, fx, with_lineups=bool(ctx.params.get("with_lineups", False)))
        processed += 1
        with_stats += int(done["stats"])
        ctx.heartbeat(f"post partita {fx.home_team} - {fx.away_team}", (i + 1) / len(rows) * 100.0)
    return {"dates_refreshed": refreshed, "fixtures_processed": processed, "with_stats": with_stats, "without_stats": processed - with_stats}


# --- job: formazioni ------------------------------------------------------------------------------------------------
def job_lineups(ctx: JobContext) -> dict[str, Any]:
    rows = list(
        ctx.db.scalars(
            select(CecchinoV4Fixture)
            .where(
                CecchinoV4Fixture.kickoff_at >= ctx.now,
                CecchinoV4Fixture.kickoff_at <= ctx.now + LINEUPS_WINDOW,
                CecchinoV4Fixture.lineups_status != LINEUPS_OFFICIAL,
                CecchinoV4Fixture.status.notin_(tuple(FINAL_STATUSES)),
            )
            .order_by(CecchinoV4Fixture.kickoff_at)
        ).all()
    )
    official = 0
    for i, fx in enumerate(rows):
        items = ctx.client.fixture_lineups(int(fx.api_fixture_id))
        lineups, status = normalize_lineups(items, int(fx.home_team_api_id), int(fx.away_team_api_id), fetched_at=ctx.clock())
        if lineups is not None:
            fx.lineups_json = lineups
            fx.lineups_status = status
            official += int(status == LINEUPS_OFFICIAL)
        ctx.db.commit()
        ctx.heartbeat(f"formazioni {fx.home_team} - {fx.away_team}", (i + 1) / len(rows) * 100.0)
    return {"fixtures_checked": len(rows), "official": official, "pending": len(rows) - official}


def job_probable_lineups(ctx: JobContext) -> dict[str, Any]:
    """Probabili formazioni SportAPI (RapidAPI) per le prossime 36 ore: nessuna chiamata API-Football."""
    from app.services.cecchino_v4.live.probable_lineups import run

    return run(ctx.db, now=ctx.now, heartbeat=ctx.heartbeat)


# --- job: infortuni e classifiche -------------------------------------------------------------------------------------
def _league_day(ctx: JobContext, league_code: str, day: date) -> CecchinoV4LeagueDay:
    row = ctx.db.scalars(select(CecchinoV4LeagueDay).where(CecchinoV4LeagueDay.league_code == league_code, CecchinoV4LeagueDay.day == day).limit(1)).first()
    if row is None:
        row = CecchinoV4LeagueDay(league_code=league_code, day=day)
        ctx.db.add(row)
    return row


def _selected_leagues(ctx: JobContext):
    code = ctx.params.get("league_code")
    if code:
        if code not in LEAGUE_BY_CODE:
            raise UnknownJob(f"Campionato sconosciuto: {code}")
        return (LEAGUE_BY_CODE[code],)
    return LEAGUES


def job_injuries(ctx: JobContext) -> dict[str, Any]:
    season = ctx.season()
    total = 0
    leagues = _selected_leagues(ctx)
    for i, lg in enumerate(leagues):
        items = normalize_injuries(ctx.client.injuries(lg.api_football_league_id, season))
        row = _league_day(ctx, lg.code, ctx.today)
        row.injuries_json = items
        total += len(items)
        ctx.db.commit()
        ctx.heartbeat(f"infortuni {lg.code}", (i + 1) / len(leagues) * 100.0)
    return {"day": ctx.today.isoformat(), "season": season, "leagues": len(leagues), "injuries": total}


def job_standings(ctx: JobContext) -> dict[str, Any]:
    season = ctx.season()
    total = 0
    leagues = _selected_leagues(ctx)
    for i, lg in enumerate(leagues):
        rows = normalize_standings(ctx.client.standings(lg.api_football_league_id, season))
        row = _league_day(ctx, lg.code, ctx.today)
        row.standings_json = rows
        total += len(rows)
        ctx.db.commit()
        ctx.heartbeat(f"classifica {lg.code}", (i + 1) / len(leagues) * 100.0)
    return {"day": ctx.today.isoformat(), "season": season, "leagues": len(leagues), "rows": total}


# --- job: registro quote ----------------------------------------------------------------------------------------------------
def _recent_snapshot_fixture_ids(db: Session, fixture_ids: list[int], bookmaker_id: int, kind: str, since: datetime) -> set[int]:
    if not fixture_ids:
        return set()
    rows = db.scalars(
        select(CecchinoV4OddsSnapshot.fixture_id).where(
            CecchinoV4OddsSnapshot.fixture_id.in_(fixture_ids),
            CecchinoV4OddsSnapshot.bookmaker_id == int(bookmaker_id),
            CecchinoV4OddsSnapshot.kind == kind,
            CecchinoV4OddsSnapshot.taken_at >= since,
        )
    ).all()
    return {int(r) for r in rows}


def _store_snapshot(ctx: JobContext, fixture_id: int, bookmaker_id: int, kind: str, markets: dict[str, float]) -> CecchinoV4OddsSnapshot | None:
    if not markets:
        return None
    row = CecchinoV4OddsSnapshot(fixture_id=int(fixture_id), bookmaker_id=int(bookmaker_id), kind=kind, taken_at=ctx.now, markets_json=dict(markets), created_at=ctx.clock())
    ctx.db.add(row)
    return row


def player_candidates(db: Session, fx: CecchinoV4Fixture) -> list[tuple[int, str, str]]:
    """(id, nome, lato) dei giocatori delle due squadre: formazione della partita se c'e', piu' chi ha giocato in stagione.

    Ogni nome con cui il giocatore compare resta un candidato ("Yuri" e "Yuri Berchiche" sono lo stesso id): i fornitori
    scrivono i nomi in modi diversi e il collegamento resta unico per id."""
    sides = {int(fx.home_team_api_id): "home", int(fx.away_team_api_id): "away"}
    out: dict[tuple[int, str, str], tuple[int, str, str]] = {}
    lu = fx.lineups_json if isinstance(fx.lineups_json, dict) else {}
    for side in ("home", "away"):
        for group in ("starters", "bench"):
            for p in ((lu.get(side) or {}).get(group)) or []:
                try:
                    pid = int(p.get("id"))
                except (TypeError, ValueError, AttributeError):
                    continue
                if p.get("name"):
                    out[(pid, side, str(p["name"]))] = (pid, str(p["name"]), side)
    rows = db.execute(
        select(CecchinoV4PlayerMinutes.player_api_id, CecchinoV4PlayerMinutes.player_name, CecchinoV4PlayerMinutes.team_api_id)
        .join(CecchinoV4Fixture, CecchinoV4Fixture.id == CecchinoV4PlayerMinutes.fixture_id)
        .where(CecchinoV4PlayerMinutes.team_api_id.in_(list(sides)), CecchinoV4Fixture.season_label == fx.season_label)
        .distinct()
    ).all()
    for pid, name, team in rows:
        side = sides.get(int(team))
        if side and name:
            out[(int(pid), side, str(name))] = (int(pid), str(name), side)
    return list(out.values())


def _store_player_odds(ctx: JobContext, fx: CecchinoV4Fixture, bookmaker_id: int, kind: str, player_bets: list[dict[str, Any]], cache: dict[int, Any]) -> bool:
    """Salva i mercati giocatore com'erano piu' la lettura collegata ai giocatori; nessuna chiamata API."""
    if not player_bets:
        return False
    import json

    try:
        if fx.id not in cache:
            cache[fx.id] = player_candidates(ctx.db, fx)
        lines = player_lines_of(player_bets)
        for line in lines:
            hit = link_player_name(line.get("player_name"), cache[fx.id], line.get("side"))
            line["player_api_id"], line["player_side"] = (hit[0], hit[1]) if hit else (None, None)
        bets = json.loads(json.dumps(player_bets, default=str))  # nulla di non salvabile arriva al flush delle quote di squadra
        lines = json.loads(json.dumps(lines, default=str))
    except Exception:  # noqa: BLE001 - le quote di squadra non devono mai saltare per i mercati giocatore
        logger.exception("quote giocatore non lette per la partita %s", fx.id)
        return False
    ctx.db.add(
        CecchinoV4PlayerOdds(fixture_id=int(fx.id), bookmaker_id=int(bookmaker_id), kind=kind, taken_at=ctx.now,
                             bets_json=bets, lines_json=lines, created_at=ctx.clock())
    )
    return True


def job_odds_snapshot(ctx: JobContext) -> dict[str, Any]:
    """Tre istantanee al giorno (mattina, pomeriggio, sera) per campionato, data e bookmaker.

    Solo partite non ancora iniziate: dopo il calcio d'inizio le quote sono live e non servono al registro
    (audit 20/10/2026: 182 istantanee prese a partita iniziata, 39 a partita finita). Se in un campionato e
    data sono tutte iniziate, la chiamata si salta."""
    kind = snapshot_kind_for(ctx.now)
    since = ctx.now - SNAPSHOT_REPEAT_GAP
    days = [ctx.today + timedelta(days=i) for i in range(int(ctx.params.get("days", ODDS_SNAPSHOT_DAYS)))]
    leagues = _leagues_with_stat_markets(ctx)  # campionati senza mercati statistici: nessuna chiamata
    stored = skipped_calls = calls_done = player_stored = 0
    player_cache: dict[int, Any] = {}
    unmapped: dict[str, int] = {}
    total_steps = len(leagues) * len(days) * len(BOOKMAKERS)
    step = 0
    for lg in leagues:
        for day in days:
            fixtures = list(
                ctx.db.scalars(
                    select(CecchinoV4Fixture).where(
                        CecchinoV4Fixture.league_code == lg.code,
                        CecchinoV4Fixture.match_date == day,
                        CecchinoV4Fixture.status.notin_(tuple(FINAL_STATUSES)),
                        CecchinoV4Fixture.kickoff_at > ctx.now,
                    )
                ).all()
            )
            by_api_id = {int(f.api_fixture_id): f for f in fixtures}
            for bookmaker_id in BOOKMAKERS:
                step += 1
                if not fixtures:
                    skipped_calls += 1
                    continue
                # `force`: rilegge tutte le quote anche se un'istantanea dello stesso tipo e' recente (usato dal cron `odds`)
                recent = set() if ctx.params.get("force") else _recent_snapshot_fixture_ids(ctx.db, [f.id for f in fixtures], bookmaker_id, kind, since)
                if len(recent) >= len(fixtures):
                    skipped_calls += 1
                    continue
                items = ctx.client.odds_by_league_date(lg.api_football_league_id, ctx.season(day), day, bookmaker_id)
                calls_done += 1
                for item in items:
                    fx = by_api_id.get(odds_item_fixture_id(item) or -1)
                    if fx is None or fx.id in recent:
                        continue
                    norm = normalize_odds_item(item, bookmaker_ids={bookmaker_id}).get(bookmaker_id)
                    if norm is None:
                        continue
                    for name in norm.unmapped_bets:
                        unmapped[name] = unmapped.get(name, 0) + 1
                    if _store_snapshot(ctx, fx.id, bookmaker_id, kind, norm.markets) is not None:
                        stored += 1
                    player_stored += _store_player_odds(ctx, fx, bookmaker_id, kind, norm.player_bets, player_cache)
                ctx.db.commit()
                ctx.heartbeat(f"quote {lg.code} {day.isoformat()} {BOOKMAKERS[bookmaker_id]}", step / total_steps * 100.0)
    return {"kind": kind, "days": [d.isoformat() for d in days], "snapshots_stored": stored, "league_date_calls": calls_done, "league_date_skipped": skipped_calls, "player_odds_stored": player_stored, "unmapped_bets": unmapped}


def job_odds_closing(ctx: JobContext) -> dict[str, Any]:
    """Quota di chiusura: una chiamata per partita nei CLOSING_MINUTES_BEFORE_KICKOFF (+5) minuti prima del calcio d'inizio."""
    rows = list(
        ctx.db.scalars(
            select(CecchinoV4Fixture)
            .where(CecchinoV4Fixture.kickoff_at >= ctx.now, CecchinoV4Fixture.kickoff_at <= ctx.now + CLOSING_WINDOW, CecchinoV4Fixture.status.notin_(tuple(FINAL_STATUSES)))
            .order_by(CecchinoV4Fixture.kickoff_at)
        ).all()
    )
    already = set(
        ctx.db.scalars(
            select(CecchinoV4OddsSnapshot.fixture_id).where(CecchinoV4OddsSnapshot.fixture_id.in_([f.id for f in rows] or [-1]), CecchinoV4OddsSnapshot.kind == "chiusura")
        ).all()
    )
    todo = [f for f in rows if f.id not in already]
    stored = player_stored = 0
    player_cache: dict[int, Any] = {}
    for i, fx in enumerate(todo):
        items = ctx.client.odds_by_fixture(int(fx.api_fixture_id))
        for item in items:
            for bookmaker_id, norm in normalize_odds_item(item, bookmaker_ids=set(BOOKMAKERS)).items():
                if _store_snapshot(ctx, fx.id, bookmaker_id, "chiusura", norm.markets) is not None:
                    stored += 1
                player_stored += _store_player_odds(ctx, fx, bookmaker_id, "chiusura", norm.player_bets, player_cache)
        ctx.db.commit()
        ctx.heartbeat(f"chiusura {fx.home_team} - {fx.away_team}", (i + 1) / len(todo) * 100.0)
    return {"fixtures_in_window": len(rows), "fixtures_fetched": len(todo), "snapshots_stored": stored, "player_odds_stored": player_stored}


# --- job: matrice copertura ----------------------------------------------------------------------------------------------------
def job_coverage_scan(ctx: JobContext) -> dict[str, Any]:
    """Una chiamata quote per partita dei prossimi 7 giorni: quali famiglie di mercato esistono per divisione e bookmaker."""
    rows = list(
        ctx.db.scalars(
            select(CecchinoV4Fixture)
            .where(
                CecchinoV4Fixture.kickoff_at >= ctx.now,
                CecchinoV4Fixture.kickoff_at <= ctx.now + timedelta(days=int(ctx.params.get("days", COVERAGE_DAYS))),
                CecchinoV4Fixture.status.notin_(tuple(FINAL_STATUSES)),
            )
            .order_by(CecchinoV4Fixture.kickoff_at)
        ).all()
    )
    if ctx.params.get("league_code"):
        rows = [f for f in rows if f.league_code == ctx.params["league_code"]]
    limit = ctx.params.get("limit")
    if limit:
        rows = rows[: int(limit)]

    wanted = {BOOKMAKER_BET365_ID, BOOKMAKER_BETFAIR_ID}
    kind = snapshot_kind_for(ctx.now)
    since = ctx.now - SNAPSHOT_REPEAT_GAP
    matrix: dict[str, dict[str, Any]] = {
        lg.code: {"league_code": lg.code, "competition": lg.competition, "fixtures_checked": 0, "fixtures_with_odds": 0, "markets": {f: False for f in COVERAGE_FAMILIES}, "by_bookmaker": {name: {f: False for f in COVERAGE_FAMILIES} for name in BOOKMAKERS.values()}}
        for lg in LEAGUES
    }
    unmapped: dict[str, dict[str, Any]] = {}
    stored = 0
    player_cache: dict[int, Any] = {}
    for i, fx in enumerate(rows):
        entry = matrix[fx.league_code]
        entry["fixtures_checked"] += 1
        items = ctx.client.odds_by_fixture(int(fx.api_fixture_id))
        had_odds = False
        for item in items:
            for bookmaker_id, norm in normalize_odds_item(item, bookmaker_ids=wanted).items():
                book_name = BOOKMAKERS[bookmaker_id]
                if norm.markets:
                    had_odds = True
                for key in norm.markets:
                    fam = market_family(key)
                    if fam in entry["markets"]:
                        entry["markets"][fam] = True
                        entry["by_bookmaker"][book_name][fam] = True
                for name in norm.unmapped_bets:
                    slot = unmapped.setdefault(name, {"bet_name": name, "count": 0, "bookmakers": [], "leagues": [], "example_fixture_id": int(fx.api_fixture_id)})
                    slot["count"] += 1
                    if book_name not in slot["bookmakers"]:
                        slot["bookmakers"].append(book_name)
                    if fx.league_code not in slot["leagues"]:
                        slot["leagues"].append(fx.league_code)
                # la chiamata non va sprecata: vale anche come istantanea del registro
                if norm.markets and fx.id not in _recent_snapshot_fixture_ids(ctx.db, [fx.id], bookmaker_id, kind, since):
                    if _store_snapshot(ctx, fx.id, bookmaker_id, kind, norm.markets) is not None:
                        stored += 1
                        _store_player_odds(ctx, fx, bookmaker_id, kind, norm.player_bets, player_cache)
        entry["fixtures_with_odds"] += int(had_odds)
        ctx.db.commit()
        ctx.heartbeat(f"copertura {fx.league_code} {fx.home_team} - {fx.away_team}", (i + 1) / len(rows) * 100.0)

    coverage = [matrix[lg.code] for lg in LEAGUES]
    unmapped_list = sorted(unmapped.values(), key=lambda u: (-u["count"], u["bet_name"]))
    return {"computed_at": ctx.now.isoformat(), "fixtures_checked": len(rows), "snapshots_stored": stored, "families": list(COVERAGE_FAMILIES), "coverage": coverage, "unmapped_bets": unmapped_list}


# --- job: backfill ------------------------------------------------------------------------------------------------------------------
def job_backfill(ctx: JobContext) -> dict[str, Any]:
    """Stagione intera di un campionato: una chiamata per le partite, poi post partita per ognuna senza statistiche (ripristinabile)."""
    code = ctx.params.get("league_code")
    season = ctx.params.get("season")
    if not code or code not in LEAGUE_BY_CODE or season is None:
        raise UnknownJob("backfill richiede params league_code (es. I1) e season (es. 2024)")
    lg = LEAGUE_BY_CODE[code]
    items = ctx.client.fixtures_by_league_season(lg.api_football_league_id, int(season))
    finals = [it for it in items if str(((it.get("fixture") or {}).get("status") or {}).get("short") or "") in FINAL_STATUSES]
    counts = _upsert_fixture_items(ctx, finals)
    ctx.db.commit()
    ctx.heartbeat(f"backfill {code} {season}: {counts['seen']} partite", 1.0, force=True)

    season_label = f"{int(season)}/{int(season) + 1}"
    todo = list(
        ctx.db.scalars(
            select(CecchinoV4Fixture)
            .where(CecchinoV4Fixture.league_code == code, CecchinoV4Fixture.season_label == season_label, CecchinoV4Fixture.status.in_(tuple(FINAL_STATUSES)), _json_missing(CecchinoV4Fixture.stats_json))
            .order_by(CecchinoV4Fixture.kickoff_at)
        ).all()
    )
    limit = ctx.params.get("limit")
    if limit:
        todo = todo[: int(limit)]
    with_lineups = bool(ctx.params.get("with_lineups", True))
    processed = 0
    for i, fx in enumerate(todo):
        ctx.client.ensure_budget(ctx.db)
        process_post_match(ctx, fx, with_lineups=with_lineups)
        processed += 1
        ctx.heartbeat(f"backfill {code} {season}: {i + 1}/{len(todo)}", (i + 1) / len(todo) * 100.0)
    remaining = len(todo) - processed
    return {"league_code": code, "season": int(season), "fixtures_final": counts["seen"], "fixtures_created": counts["created"], "processed": processed, "remaining_without_stats": remaining, "with_lineups": with_lineups}


# --- job: history_players -----------------------------------------------------------------------------------------------------------
# Storico per lo strato squadre (dal 24/10/2026): per ogni campionato e stagione passata le partite (1 chiamata), le assenze
# (1 chiamata) e, partita per partita, i giocatori con minuti, titolare e voto (1 chiamata). Riprende da dove si e' fermato.
HISTORY_SEASONS = (2025, 2024, 2023, 2022, 2021)
HISTORY_MAX_CALLS_PER_RUN = 2500
HISTORY_STOP_CALLS_TODAY = 4500  # lascia il resto del budget giornaliero (7.500) a Cecchino Today e alla V4
HISTORY_PAUSE_SECONDS = 0.3  # il piano ha anche un limite al minuto: il 26/10 il job si e' fermato per troppe richieste
HISTORY_RATE_LIMIT_WAIT = 65


def _history_call(fn, *args):
    """Chiamata con una pausa breve; se API-Football risponde 'troppe richieste al minuto' aspetta e riprova una volta."""
    time.sleep(HISTORY_PAUSE_SECONDS)
    try:
        return fn(*args)
    except ApiFootballError as exc:
        if "ratelimit" not in str(exc).lower() and "too many requests" not in str(exc).lower():
            raise
        logger.warning("history_players: limite al minuto, attendo %ss", HISTORY_RATE_LIMIT_WAIT)
        time.sleep(HISTORY_RATE_LIMIT_WAIT)
        return fn(*args)


class _HistoryBudget(Exception):
    pass


# V5 fase 2 (05/12/2026): le righe giocatore scaricate prima non hanno tiri, falli e cartellini. Si richiama
# /fixtures/players (1 chiamata a partita) dalla stagione in corso indietro e si completano le righe esistenti,
# senza cancellarne nessuna.
# 05/12/2026: per ora solo la stagione in corso (decisione dell'utente); le stagioni passate si riprendono dopo.
PLAYER_STATS_SEASONS = ("2026/2027",)
# Il giro sulle stagioni passate (partite, assenze, giocatori) e' fermo finche' non si riattiva (params past_seasons=true).
HISTORY_PAST_SEASONS_ENABLED = False
PLAYER_STAT_FIELDS = ("shots_total", "shots_on", "fouls_committed", "fouls_drawn", "yellow", "red", "passes_key", "dribbles_success")
# 05/12/2026: nelle partite 2026/27 salvate dal post partita quasi tutti risultavano titolari (39,5 a partita: la
# risposta subito dopo la fine segna "substitute": false anche per la panchina). Si riscrivono anche minuti, voto,
# ruolo e titolare, e i titolari si prendono dalla formazione ufficiale salvata quando c'e'.
PLAYER_REFRESH_FIELDS = PLAYER_STAT_FIELDS + ("minutes", "started", "rating", "position")
# Partite della stagione in corso giocate prima dell'avvio della V4 dal vivo (20/09/2026): mai caricate in V4.
SEASON_START_FILL = (2026, datetime(2026, 9, 20, tzinfo=timezone.utc))


def apply_lineup_starters(fx: CecchinoV4Fixture, players: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Titolari dalla formazione ufficiale salvata (lineups_json: home/away -> starters), se completa."""
    lu = fx.lineups_json if isinstance(fx.lineups_json, dict) else {}
    ids: set[int] = set()
    for side in ("home", "away"):
        for st in ((lu.get(side) or {}).get("starters") or []):
            try:
                ids.add(int(st.get("id")))
            except (TypeError, ValueError, AttributeError):
                continue
    if len(ids) < 20:
        return players
    for p in players:
        p["started"] = p["player_api_id"] in ids
    return players


def _fill_season_start(ctx: JobContext, spend: Callable[[], None], counts: dict[str, int]) -> None:
    """Partite finite della stagione in corso prima del 20/09/2026 (1 chiamata per campionato, una volta sola)."""
    season, live_from = SEASON_START_FILL
    label = f"{season}/{season + 1}"
    for lg in LEAGUES:
        early = ctx.db.scalar(
            select(func.count()).select_from(CecchinoV4Fixture).where(
                CecchinoV4Fixture.league_code == lg.code,
                CecchinoV4Fixture.season_label == label,
                CecchinoV4Fixture.kickoff_at < live_from,
            )
        )
        if early:
            continue
        spend()
        items = _history_call(ctx.client.fixtures_by_league_season, lg.api_football_league_id, season)
        done = [it for it in items if str(((it.get("fixture") or {}).get("status") or {}).get("short") or "") in FINAL_STATUSES]
        counts["season_start_fixtures"] += _upsert_fixture_items(ctx, done)["created"]
        ctx.db.commit()
        counts["season_start_lists"] += 1


# 05/12/2026: tutto quello che API-Football ha sulle partite finite della stagione in corso, una chiamata ogni 20
# partite (/fixtures?ids=): arbitro, eventi (gol, sostituzioni, cartellini, espulsioni), formazioni con allenatori,
# moduli e panchine, statistiche di squadra (possesso, xG, ...) e di ogni giocatore (tiri, tiri in porta, falli,
# cartellini, ...). La risposta intera resta in cecchino_v4_fixture_full; statistiche, eventi e formazioni gia'
# salvati non si toccano, si completano solo dove mancano; le righe giocatore si aggiornano (titolari compresi).
FULL_SEASON_LABEL = "2026/2027"
FULL_BATCH = 20
FULL_MIN_AGE = timedelta(hours=6)  # statistiche e giocatori si assestano qualche ora dopo la fine


def apply_full_item(ctx: JobContext, fx: CecchinoV4Fixture, item: dict[str, Any]) -> None:
    """Una partita completa da /fixtures?ids=: salva la risposta e completa i campi normalizzati. Niente commit."""
    fields = normalize_fixture(item)
    if fields is not None:
        upsert_fixture(ctx, fields)  # stato, risultato, arbitro
    home, away = int(fx.home_team_api_id), int(fx.away_team_api_id)
    now = ctx.clock()
    stats = normalize_statistics(item.get("statistics") or [], home, away)
    if stats is not None and not fx.stats_json:
        fx.stats_json = stats
        fx.stats_fetched_at = now
    events = normalize_events(item.get("events") or [], home, away)
    if events and not fx.events_json:
        fx.events_json = events
    if fx.lineups_status != LINEUPS_OFFICIAL:
        lineups, status = normalize_lineups(item.get("lineups") or [], home, away, fetched_at=now)
        if lineups is not None:
            fx.lineups_json = lineups
            fx.lineups_status = status
    # titolari dalla formazione finale della risposta; se non e' completa, da quella salvata prima della partita
    players, final = reconcile_roster(item.get("lineups") or [], normalize_players(item.get("players") or []))
    if not final:
        players = apply_lineup_starters(fx, players)
    if players:
        _merge_player_stats(ctx, fx, players, final=final)
        if fx.players_fetched_at is None:
            fx.players_fetched_at = now
        fx.player_stats_fetched_at = now
    row = ctx.db.get(CecchinoV4FixtureFull, fx.id)
    if row is None:
        ctx.db.add(CecchinoV4FixtureFull(fixture_id=fx.id, api_fixture_id=int(fx.api_fixture_id), payload_json=item, fetched_at=now))
    else:
        row.payload_json = item
        row.fetched_at = now


def _fill_full_season(ctx: JobContext, spend: Callable[[], None], counts: dict[str, int]) -> None:
    done = select(CecchinoV4FixtureFull.fixture_id)
    todo = list(
        ctx.db.scalars(
            select(CecchinoV4Fixture)
            .where(
                CecchinoV4Fixture.season_label == FULL_SEASON_LABEL,
                CecchinoV4Fixture.status.in_(tuple(FINAL_STATUSES)),
                CecchinoV4Fixture.kickoff_at < ctx.now - FULL_MIN_AGE,
                CecchinoV4Fixture.id.notin_(done),
            )
            .order_by(CecchinoV4Fixture.kickoff_at.desc())
        ).all()
    )
    for start in range(0, len(todo), FULL_BATCH):
        chunk = todo[start : start + FULL_BATCH]
        spend()
        items = _history_call(ctx.client.fixtures_by_ids, [int(f.api_fixture_id) for f in chunk])
        counts["full_calls"] += 1
        by_id: dict[int, dict[str, Any]] = {}
        for it in items or []:
            try:
                by_id[int((it.get("fixture") or {}).get("id"))] = it
            except (TypeError, ValueError):
                continue
        for fx in chunk:
            item = by_id.get(int(fx.api_fixture_id))
            if item is None:
                counts["full_missing"] += 1
                continue
            apply_full_item(ctx, fx, item)
            counts["full_fixtures"] += 1
        ctx.db.commit()
        ctx.heartbeat(f"partite complete {FULL_SEASON_LABEL}: {min(start + FULL_BATCH, len(todo))}/{len(todo)}", None)


def _merge_player_stats(
    ctx: JobContext, fx: CecchinoV4Fixture, players: list[dict[str, Any]], fields: tuple[str, ...] | None = None,
    *, final: bool = False,
) -> int:
    """Aggiorna o aggiunge le righe dei giocatori della partita; nessuna riga si cancella.

    - Una riga vecchia senza codice (0 o negativo) con lo stesso nome prende il codice nuovo invece di essere doppiata.
    - Una riga `lineup_only` (titolare che manca dalle statistiche) scrive solo il segno titolare, o si aggiunge.
    - `final`: `players` e' l'elenco definitivo della partita (`reconcile_roster`); le righe rimaste fuori non sono
      titolari (es. il doppione senza codice di un giocatore che poi ha avuto il suo)."""
    existing = {
        r.player_api_id: r
        for r in ctx.db.scalars(select(CecchinoV4PlayerMinutes).where(CecchinoV4PlayerMinutes.fixture_id == fx.id)).all()
    }
    wanted = {p["player_api_id"] for p in players}
    touched: set[int] = set()
    added = 0
    for p in players:
        p = dict(p)
        lineup_only = bool(p.pop("lineup_only", False))
        pid = p["player_api_id"]
        row = existing.get(pid)
        if row is None:
            name = norm_player_name(p.get("player_name"))
            row = next(
                (r for old, r in existing.items()
                 if old <= 0 and old not in wanted and old not in touched and r.team_api_id == p["team_api_id"]
                 and name and norm_player_name(r.player_name) == name),
                None,
            )
            if row is not None:
                existing.pop(row.player_api_id)
                row.player_api_id = pid
                existing[pid] = row
        if row is None:
            ctx.db.add(CecchinoV4PlayerMinutes(fixture_id=fx.id, **p))
            added += 1
            continue
        touched.add(pid)
        for field in (("started",) if lineup_only else (fields or PLAYER_REFRESH_FIELDS)):
            if field in p:
                setattr(row, field, p.get(field))
    if final:
        for pid, row in existing.items():
            if pid not in touched and row.started:
                row.started = False
    return added


# 08/12/2026: riparazione del segno titolare nelle partite 2026/27 gia' salvate (381 con una squadra non a undici).
# Nessuna chiamata API: si rilegge la risposta completa gia' salvata e si riapplica `reconcile_roster`. Tocca solo le
# partite ancora sbagliate, quindi dopo il primo giro non fa quasi niente; non cancella righe.
STARTERS_REPAIR_LIMIT = 600


def repair_starters_item(ctx: JobContext, fx: CecchinoV4Fixture, item: dict[str, Any]) -> bool:
    players, final = reconcile_roster(item.get("lineups") or [], normalize_players(item.get("players") or []))
    if not final or not players:
        return False
    _merge_player_stats(ctx, fx, players, final=True)
    return True


def _repair_starters(ctx: JobContext, counts: dict[str, int]) -> None:
    starters = func.sum(case((CecchinoV4PlayerMinutes.started.is_(True), 1), else_=0))
    season = select(CecchinoV4Fixture.id).where(CecchinoV4Fixture.season_label == FULL_SEASON_LABEL)
    bad = (
        select(CecchinoV4PlayerMinutes.fixture_id)
        .where(CecchinoV4PlayerMinutes.fixture_id.in_(season))
        .group_by(CecchinoV4PlayerMinutes.fixture_id, CecchinoV4PlayerMinutes.team_api_id)
        .having(starters != 11)
    )
    todo = list(
        ctx.db.scalars(
            select(CecchinoV4Fixture)
            .where(
                CecchinoV4Fixture.season_label == FULL_SEASON_LABEL,
                CecchinoV4Fixture.status.in_(tuple(FINAL_STATUSES)),
                CecchinoV4Fixture.id.in_(bad),
                CecchinoV4Fixture.id.in_(select(CecchinoV4FixtureFull.fixture_id)),
            )
            .order_by(CecchinoV4Fixture.kickoff_at.desc())
            .limit(STARTERS_REPAIR_LIMIT)
        ).all()
    )
    for n, fx in enumerate(todo, start=1):
        full = ctx.db.get(CecchinoV4FixtureFull, fx.id)
        item = full.payload_json if full is not None and isinstance(full.payload_json, dict) else None
        ok = False
        if item is not None:
            try:  # una partita che non si lascia riparare non deve fermare il job: si annulla solo lei
                with ctx.db.begin_nested():
                    ok = repair_starters_item(ctx, fx, item)
                    ctx.db.flush()
            except Exception:  # noqa: BLE001
                logger.exception("titolari: riparazione fallita per la partita %s", fx.id)
                ok = False
        counts["starters_repaired" if ok else "starters_unresolved"] += 1
        if n % 50 == 0:
            ctx.db.commit()
            ctx.heartbeat(f"titolari {FULL_SEASON_LABEL}: {n}/{len(todo)}", None)
    ctx.db.commit()


# Stagioni passate (08/12/2026, richiesta dell'utente): tiri, tiri in porta, falli e cartellini di ogni giocatore e la
# risposta completa (formazioni, allenatori, eventi) servono al modello di squadra costruito dalla rosa. Con
# /fixtures?ids= sono 20 partite a chiamata: circa 1.570 chiamate per 31.000 partite, dalla stagione piu' recente indietro.
# Si scrivono SOLO le statistiche dei giocatori e la risposta completa. Risultato, stats_json, eventi, formazione,
# minuti, titolari e voto delle partite passate restano come sono: i motori dal vivo e gli esami gia' fatti non cambiano.
FULL_PAST_SEASONS = ("2025/2026", "2024/2025", "2023/2024", "2022/2023", "2021/2022")
FULL_PAST_ENABLED = True
FULL_PAST_EMPTY_STOP = 3  # risposte vuote di fila dopo cui si lascia la stagione per questo giro


def apply_past_full_item(ctx: JobContext, fx: CecchinoV4Fixture, item: dict[str, Any]) -> int:
    """Partita di una stagione passata: completa le statistiche dei giocatori e salva la risposta. Niente commit."""
    players = normalize_players(item.get("players") or [])
    added = _merge_player_stats(ctx, fx, players, PLAYER_STAT_FIELDS) if players else 0
    now = ctx.clock()
    row = ctx.db.get(CecchinoV4FixtureFull, fx.id)
    if row is None:
        ctx.db.add(CecchinoV4FixtureFull(fixture_id=fx.id, api_fixture_id=int(fx.api_fixture_id), payload_json=item, fetched_at=now))
    else:
        row.payload_json = item
        row.fetched_at = now
    return added


def _fill_past_seasons(ctx: JobContext, spend: Callable[[], None], counts: dict[str, int]) -> None:
    """Statistiche dei giocatori e risposta completa delle stagioni passate, 20 partite a chiamata. Una partita provata
    si segna con `player_stats_fetched_at` anche se il fornitore non la restituisce, cosi' non si richiede a ogni giro;
    una risposta del tutto vuota invece non segna nulla (potrebbe essere un errore passeggero)."""
    for label in FULL_PAST_SEASONS:
        todo = list(
            ctx.db.scalars(
                select(CecchinoV4Fixture)
                .where(
                    CecchinoV4Fixture.season_label == label,
                    CecchinoV4Fixture.status.in_(tuple(FINAL_STATUSES)),
                    CecchinoV4Fixture.player_stats_fetched_at.is_(None),
                )
                .order_by(CecchinoV4Fixture.kickoff_at.desc())
            ).all()
        )
        empty = 0
        for start in range(0, len(todo), FULL_BATCH):
            chunk = todo[start : start + FULL_BATCH]
            spend()
            items = _history_call(ctx.client.fixtures_by_ids, [int(f.api_fixture_id) for f in chunk])
            counts["past_full_calls"] += 1
            by_id: dict[int, dict[str, Any]] = {}
            for it in items or []:
                try:
                    by_id[int((it.get("fixture") or {}).get("id"))] = it
                except (TypeError, ValueError):
                    continue
            if not by_id:
                counts["past_full_empty"] += 1
                empty += 1
                if empty >= FULL_PAST_EMPTY_STOP:
                    break
                continue
            empty = 0
            now = ctx.clock()
            for fx in chunk:
                item = by_id.get(int(fx.api_fixture_id))
                if item is None:
                    counts["past_full_missing"] += 1
                else:
                    counts["past_player_rows_added"] += apply_past_full_item(ctx, fx, item)
                    counts["past_full_fixtures"] += 1
                fx.player_stats_fetched_at = now
            ctx.db.commit()
            ctx.heartbeat(f"stagioni passate {label}: {min(start + FULL_BATCH, len(todo))}/{len(todo)}", None)


def _backfill_player_stats(ctx: JobContext, spend: Callable[[], None], counts: dict[str, int]) -> None:
    for label in PLAYER_STATS_SEASONS:
        todo = list(
            ctx.db.scalars(
                select(CecchinoV4Fixture)
                .where(
                    CecchinoV4Fixture.season_label == label,
                    CecchinoV4Fixture.status.in_(tuple(FINAL_STATUSES)),
                    CecchinoV4Fixture.player_stats_fetched_at.is_(None),
                )
                .order_by(CecchinoV4Fixture.kickoff_at.desc())
            ).all()
        )
        for fx in todo:
            spend()
            players = apply_lineup_starters(fx, normalize_players(_history_call(ctx.client.fixture_players, int(fx.api_fixture_id))))
            if players:
                counts["player_stats_rows_added"] += _merge_player_stats(ctx, fx, players)
                if fx.players_fetched_at is None:
                    fx.players_fetched_at = ctx.clock()
            fx.player_stats_fetched_at = ctx.clock()
            ctx.db.commit()
            counts["player_stats_fixtures"] += 1
        ctx.heartbeat(f"statistiche giocatori {label}", None)


def job_history_players(ctx: JobContext) -> dict[str, Any]:
    max_calls = int(ctx.params.get("max_calls") or HISTORY_MAX_CALLS_PER_RUN)
    stop_today = int(ctx.params.get("stop_today") or HISTORY_STOP_CALLS_TODAY)
    start_calls = ctx.client.calls
    counts = {
        "fixtures_lists": 0, "injury_lists": 0, "injuries": 0, "players_fixtures": 0, "player_rows": 0,
        "player_stats_fixtures": 0, "player_stats_rows_added": 0, "season_start_lists": 0, "season_start_fixtures": 0,
        "full_calls": 0, "full_fixtures": 0, "full_missing": 0,
        "past_full_calls": 0, "past_full_fixtures": 0, "past_full_missing": 0, "past_full_empty": 0, "past_player_rows_added": 0,
        "starters_repaired": 0, "starters_unresolved": 0,
    }

    def spend() -> None:
        if ctx.client.calls - start_calls >= max_calls or api_calls_today(ctx.db) >= stop_today:
            raise _HistoryBudget()

    _repair_starters(ctx, counts)  # nessuna chiamata API: prima di tutto, cosi' non dipende dal tetto del giorno
    try:
        _fill_season_start(ctx, spend, counts)  # partite di agosto e settembre 2026, mai caricate in V4
        _fill_full_season(ctx, spend, counts)  # tutto della stagione in corso, 20 partite a chiamata
        _backfill_player_stats(ctx, spend, counts)  # solo le partite che la chiamata completa non ha restituito
        if bool(ctx.params.get("full_past", FULL_PAST_ENABLED)):
            _fill_past_seasons(ctx, spend, counts)  # statistiche dei giocatori delle cinque stagioni passate
        past = bool(ctx.params.get("past_seasons", HISTORY_PAST_SEASONS_ENABLED))
        for season in (HISTORY_SEASONS if past else ()):
            label = f"{season}/{season + 1}"
            for lg in LEAGUES:
                finals = ctx.db.scalar(
                    select(func.count()).select_from(CecchinoV4Fixture).where(
                        CecchinoV4Fixture.league_code == lg.code,
                        CecchinoV4Fixture.season_label == label,
                        CecchinoV4Fixture.status.in_(tuple(FINAL_STATUSES)),
                    )
                )
                if not finals:
                    spend()
                    items = _history_call(ctx.client.fixtures_by_league_season, lg.api_football_league_id, season)
                    done = [it for it in items if str(((it.get("fixture") or {}).get("status") or {}).get("short") or "") in FINAL_STATUSES]
                    _upsert_fixture_items(ctx, done)
                    ctx.db.commit()
                    counts["fixtures_lists"] += 1
                has_injuries = ctx.db.scalar(
                    select(func.count()).select_from(CecchinoV4Injury).where(CecchinoV4Injury.league_code == lg.code, CecchinoV4Injury.season == season)
                )
                if not has_injuries:
                    spend()
                    seen: set[tuple[int, int]] = set()
                    now = ctx.clock()
                    for it in normalize_injuries(_history_call(ctx.client.injuries, lg.api_football_league_id, season)):
                        key = (it.get("fixture_id"), it.get("player_id"))
                        if None in key or key in seen:
                            continue
                        seen.add(key)
                        ctx.db.add(
                            CecchinoV4Injury(
                                league_code=lg.code, season=season, fixture_api_id=key[0], team_api_id=it.get("team_id"),
                                player_api_id=key[1], player_name=(it.get("player") or "")[:128] or None,
                                kind=(it.get("type") or "")[:32] or None, reason=(it.get("reason") or "")[:128] or None, created_at=now,
                            )
                        )
                    ctx.db.commit()
                    counts["injury_lists"] += 1
                    counts["injuries"] += len(seen)
                todo = list(
                    ctx.db.scalars(
                        select(CecchinoV4Fixture)
                        .where(
                            CecchinoV4Fixture.league_code == lg.code,
                            CecchinoV4Fixture.season_label == label,
                            CecchinoV4Fixture.status.in_(tuple(FINAL_STATUSES)),
                            CecchinoV4Fixture.players_fetched_at.is_(None),
                        )
                        .order_by(CecchinoV4Fixture.kickoff_at)
                    ).all()
                )
                for fx in todo:
                    spend()
                    players = normalize_players(_history_call(ctx.client.fixture_players, int(fx.api_fixture_id)))
                    if players:
                        for old in ctx.db.scalars(select(CecchinoV4PlayerMinutes).where(CecchinoV4PlayerMinutes.fixture_id == fx.id)).all():
                            ctx.db.delete(old)
                        ctx.db.flush()
                        for p in players:
                            ctx.db.add(CecchinoV4PlayerMinutes(fixture_id=fx.id, **p))
                    fx.players_fetched_at = ctx.clock()
                    ctx.db.commit()
                    counts["players_fixtures"] += 1
                    counts["player_rows"] += len(players)
                ctx.heartbeat(f"storico giocatori {lg.code} {label}", None)
        finished = True
    except _HistoryBudget:
        ctx.db.rollback()
        finished = False
    return {**counts, "api_calls": ctx.client.calls - start_calls, "finished": finished}


# --- job: team_map ------------------------------------------------------------------------------------------------------------
# 05/12/2026: neopromosse e retrocesse non collegate allo storico (nome API diverso, es. "Hull City" / "Hull"): 500 partite
# 2026/27 su 2.291, la V5 le trattava come squadre senza passato. Le partite di agosto-ottobre sono sia nel Lab sia in V4:
# stesso campionato, stesso giorno (+-1), stesso risultato e avversaria gia' collegata danno il nome dello storico. Si collega
# solo con almeno TEAM_INFER_MIN partite concordi e TEAM_INFER_SHARE dei casi. Nessuna chiamata API, nessun dato cancellato:
# si riempiono solo i nomi mancanti.
TEAM_INFER_MIN = 5
TEAM_INFER_SHARE = 0.75
TEAM_INFER_CONFIDENCE = 0.99
_TEAM_INFER_SQL = """
WITH v AS (
    SELECT league_code, match_date, home_team_api_id, away_team_api_id, home_team_history AS hh, away_team_history AS ah,
           ft_home, ft_away
    FROM cecchino_v4_fixtures
    WHERE status IN ('FT', 'AET', 'PEN') AND ft_home IS NOT NULL AND (home_team_history IS NULL OR away_team_history IS NULL)
)
SELECT v.league_code, v.home_team_api_id AS team_id, l.home_team AS lab_name
FROM v JOIN cecchino_lab_matches l
  ON l.division_code = v.league_code AND abs(l.match_date - v.match_date) <= 1
 AND l.ft_home_goals = v.ft_home AND l.ft_away_goals = v.ft_away AND (v.ah IS NULL OR l.away_team = v.ah)
WHERE v.hh IS NULL
UNION ALL
SELECT v.league_code, v.away_team_api_id, l.away_team
FROM v JOIN cecchino_lab_matches l
  ON l.division_code = v.league_code AND abs(l.match_date - v.match_date) <= 1
 AND l.ft_home_goals = v.ft_home AND l.ft_away_goals = v.ft_away AND (v.hh IS NULL OR l.home_team = v.hh)
WHERE v.ah IS NULL
"""


def pick_team_names(rows: list[tuple[str, int, str]]) -> dict[tuple[str, int], str]:
    """(campionato, id squadra API, nome Lab) per ogni partita compatibile -> nome Lab scelto, solo se netto."""
    votes: dict[tuple[str, int], dict[str, int]] = {}
    for league, team_id, name in rows:
        if team_id is None or not name:
            continue
        bucket = votes.setdefault((str(league), int(team_id)), {})
        bucket[str(name)] = bucket.get(str(name), 0) + 1
    out: dict[tuple[str, int], str] = {}
    for key, bucket in votes.items():
        name, n = max(bucket.items(), key=lambda kv: kv[1])
        if n >= TEAM_INFER_MIN and n / sum(bucket.values()) >= TEAM_INFER_SHARE:
            out[key] = name
    return out


def job_team_map(ctx: JobContext) -> dict[str, Any]:
    if ctx.db.get_bind().dialect.name != "postgresql":
        return {"linked": 0, "skipped": "solo su PostgreSQL"}
    picks = pick_team_names([(r[0], r[1], r[2]) for r in ctx.db.execute(text(_TEAM_INFER_SQL)).all()])
    linked: list[dict[str, Any]] = []
    fixtures_fixed = 0
    for (league, team_id), name in sorted(picks.items()):
        row = ctx.db.scalars(
            select(CecchinoV4TeamMap).where(CecchinoV4TeamMap.league_code == league, CecchinoV4TeamMap.api_team_id == team_id).limit(1)
        ).first()
        if row is not None and row.verified:
            continue  # una scelta fatta a mano non si tocca
        if row is None:
            continue
        row.history_team_name = name
        row.confidence = TEAM_INFER_CONFIDENCE
        for col_id, col_name in (
            (CecchinoV4Fixture.home_team_api_id, CecchinoV4Fixture.home_team_history),
            (CecchinoV4Fixture.away_team_api_id, CecchinoV4Fixture.away_team_history),
        ):
            res = ctx.db.execute(
                update(CecchinoV4Fixture)
                .where(CecchinoV4Fixture.league_code == league, col_id == team_id, col_name.is_(None))
                .values({col_name.key: name})
            )
            fixtures_fixed += int(res.rowcount or 0)
        linked.append({"league_code": league, "api_team_id": team_id, "api_team_name": row.api_team_name, "history_team_name": name})
    ctx.db.commit()
    return {"linked": len(linked), "fixtures_fixed": fixtures_fixed, "teams": linked}


JOBS: dict[str, Callable[[JobContext], dict[str, Any]]] = {
    "team_map": job_team_map,
    "fixtures": job_fixtures,
    "post_match": job_post_match,
    "lineups": job_lineups,
    "probable_lineups": job_probable_lineups,
    "injuries": job_injuries,
    "standings": job_standings,
    "odds_snapshot": job_odds_snapshot,
    "odds_closing": job_odds_closing,
    "coverage_scan": job_coverage_scan,
    "backfill": job_backfill,
    "history_players": job_history_players,
}


# --- helper per GET /engine/data ----------------------------------------------------------------------------------------------------
def data_quality(db: Session, since_days: int = 14, *, now: datetime | None = None) -> list[dict[str, Any]]:
    """Per campionato: partite finite negli ultimi `since_days` giorni e percentuali di dati mancanti."""
    ref = now or _utcnow()
    since = ref - timedelta(days=int(since_days))
    rows = list(
        db.scalars(
            select(CecchinoV4Fixture).where(CecchinoV4Fixture.status.in_(tuple(FINAL_STATUSES)), CecchinoV4Fixture.kickoff_at >= since, CecchinoV4Fixture.kickoff_at <= ref)
        ).all()
    )
    with_odds = set(db.scalars(select(CecchinoV4OddsSnapshot.fixture_id).where(CecchinoV4OddsSnapshot.fixture_id.in_([f.id for f in rows] or [-1])).distinct()).all())
    out = []
    for lg in LEAGUES:
        mine = [f for f in rows if f.league_code == lg.code]
        n = len(mine)

        def pct(count: int) -> float | None:
            return round(count / n * 100.0, 1) if n else None

        out.append(
            {
                "league_code": lg.code,
                "competition": lg.competition,
                "fixtures": n,
                "missing_stats_pct": pct(sum(1 for f in mine if f.stats_json is None)),
                "missing_lineups_pct": pct(sum(1 for f in mine if f.lineups_status != LINEUPS_OFFICIAL)),
                "missing_odds_pct": pct(sum(1 for f in mine if f.id not in with_odds)),
            }
        )
    return out


def api_budget_today(db: Session, *, now: datetime | None = None) -> dict[str, Any]:
    ref = now or _utcnow()
    day = ref.astimezone(timezone.utc).date()
    return {"date": day.isoformat(), "calls": api_calls_today(db, day=day), "stop_at": int(v4_settings.api_daily_stop())}


def odds_registry_status(db: Session, *, now: datetime | None = None) -> dict[str, Any]:
    ref = now or _utcnow()
    rome_day = ref.astimezone(ROME_TZ).date()
    start = datetime(rome_day.year, rome_day.month, rome_day.day, tzinfo=ROME_TZ).astimezone(timezone.utc)
    end = start + timedelta(days=1)
    today_rows = db.execute(
        select(CecchinoV4OddsSnapshot.kind, func.count()).where(CecchinoV4OddsSnapshot.taken_at >= start, CecchinoV4OddsSnapshot.taken_at < end).group_by(CecchinoV4OddsSnapshot.kind)
    ).all()
    by_kind = {str(k): int(c) for k, c in today_rows}
    last = db.scalar(select(func.max(CecchinoV4OddsSnapshot.taken_at)))
    if isinstance(last, str):
        try:
            last = datetime.fromisoformat(last)
        except ValueError:
            last = None
    last_aware = _aware(last) if isinstance(last, datetime) else None
    return {"snapshots_today": sum(by_kind.values()), "by_kind": by_kind, "last_taken_at": last_aware.isoformat() if last_aware else None}


def latest_coverage(db: Session) -> list[dict[str, Any]]:
    """Matrice dell'ultimo `coverage_scan` riuscito (vuota se non e' mai girato)."""
    job = db.scalars(
        select(CecchinoV4Job).where(CecchinoV4Job.name == "coverage_scan", CecchinoV4Job.status == JOB_DONE).order_by(CecchinoV4Job.created_at.desc()).limit(1)
    ).first()
    if job is None or not job.result_json:
        return []
    return list(job.result_json.get("coverage") or [])


def engine_data(db: Session, *, now: datetime | None = None, since_days: int = 14) -> dict[str, Any]:
    """Payload di GET /engine/data (docs/v4/API.md)."""
    return {
        "coverage": latest_coverage(db),
        "quality": data_quality(db, since_days, now=now),
        "api_budget": api_budget_today(db, now=now),
        "odds_registry": odds_registry_status(db, now=now),
    }


__all__ = [
    "JOBS",
    "JobAlreadyRunning",
    "JobContext",
    "UnknownJob",
    "ApiFootballError",
    "api_budget_today",
    "data_quality",
    "engine_data",
    "job_to_dict",
    "latest_coverage",
    "mark_stale_jobs",
    "odds_registry_status",
    "process_post_match",
    "recent_jobs",
    "run_job",
    "running_job",
    "upsert_fixture",
]
