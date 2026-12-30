"""«Cerca notizie» del Diario (Parte B del prompt unico del 16/12/2026): tre riquadri e la quota Bet365 al clic.

Per ogni clic, al massimo 3 chiamate ad API-Football (cache di 5 minuti per partita, tetto giornaliero a parte):
- una sola chiamata fixtures?ids= porta la formazione della gara e, se mancano nel database, le formazioni delle
  ultime 10 gare di campionato delle due squadre (servono per i titolari abituali);
- injuries?fixture= per il riquadro A, solo se il campionato ha le assenze nella copertura del fornitore;
- odds?fixture= per la quota Bet365 del segno in quel momento (se non arriva: la quota del mattino, scritta come tale).
Il riquadro C legge Google News RSS (gratis, non ufficiale): se non risponde scrive «errore della fonte».
Nessuna fonte esterna blocca il salvataggio della giocata.

Dal 20/12/2026 (Giovanni): la ricerca parte da sola all'apertura della finestra di salvataggio e se ne fa una sola per
gara e per giorno (ora italiana), condivisa da tutti gli analisti: chi apre dopo riceve una copia, senza chiamate.
Si rifa' solo se quella del giorno non e' riuscita (un riquadro con «errore della fonte»). La quota che conta e' quella
riletta al salvataggio, per il segno scelto (quota_now): la quota della ricerca resta solo come informazione.

Risposte di Giovanni del 20/12/2026 (formazioni): nessun controllo a intervalli. Il riquadro B ha senso solo nell'ultima
ora prima del via: prima la formazione della gara non si chiede («non ancora uscite»). La ricerca si rifa' da sola una
sola volta, alla prima apertura della finestra di salvataggio dentro i 60 minuti, se quella del giorno e' di prima:
nuova lettura delle formazioni (e la proposta), assenze (A) e notizie (C) prese dalla ricerca del giorno. Se le
formazioni non ci sono ancora: «non ancora uscite alle HH:MM» e non si rifa' piu'. Chi ha gia' salvato tiene la sua.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.constants import FINISHED_STATUSES
from app.models.analyst_extra import AnalystLineup
from app.models.analyst_news import AnalystNewsSearch
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.models.fixture import Fixture
from app.services.analyst import news as N
from app.services.analyst.lineups import BATCH, api_team_ids, parse_fixture_item, store_items

logger = logging.getLogger(__name__)

JOB_ID = "analyst_news"
DAILY_CALL_CAP = 300
CALL_TIMEOUT_S = 8.0
RSS_TIMEOUT_S = 5.0
API_TTL_S = 300.0
RSS_TTL_S = 600.0
BET365 = (8, "Bet365", "bet365")
LINEUP_WINDOW_MIN = 60  # la formazione della gara si chiede solo nell'ultima ora prima del via (20/12/2026)

_cache: dict[tuple[str, Any], tuple[float, Any]] = {}


def _cached(kind: str, key: Any, ttl: float, fetch: Callable[[], Any]) -> Any:
    now = time.monotonic()
    hit = _cache.get((kind, key))
    if hit is not None and now - hit[0] < ttl:
        return hit[1]
    value = fetch()
    _cache[(kind, key)] = (now, value)
    return value


def clear_cache() -> None:
    _cache.clear()


def calls_today(db: Session, now: datetime) -> int:
    from app.models.api_usage_event import ApiUsageEvent
    from app.services.analyst.live_entries import ROME

    start = now.astimezone(ROME).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    return int(
        db.execute(select(func.count()).select_from(ApiUsageEvent).where(ApiUsageEvent.job_id == JOB_ID, ApiUsageEvent.created_at >= start)).scalar()
        or 0
    )


def default_client() -> Any:
    from app.services.api_football_client import ApiFootballClient
    from app.services.api_usage_context import ApiUsageContext

    return ApiFootballClient(timeout_s=CALL_TIMEOUT_S, usage_context=ApiUsageContext(job_id=JOB_ID), single_attempt=True)


def coverage(db: Session, fx: CecchinoTodayFixture) -> dict[str, bool | None]:
    """Formazioni e assenze nella copertura del fornitore per campionato e stagione; None = non si sa (si prova)."""
    try:
        from app.models.api_football_data import ApiFootballLeagueCoverage

        row = db.execute(
            select(ApiFootballLeagueCoverage.lineups, ApiFootballLeagueCoverage.injuries).where(
                ApiFootballLeagueCoverage.provider_league_id == int(fx.provider_league_id or 0),
                ApiFootballLeagueCoverage.season == int(fx.provider_season or 0),
            )
        ).first()
    except Exception:  # noqa: BLE001 - tabella assente (database di prova): si prova comunque
        return {"lineups": None, "injuries": None}
    if row is None:
        return {"lineups": None, "injuries": None}
    return {"lineups": bool(row.lineups), "injuries": bool(row.injuries)}


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def past_league_games(db: Session, match: Fixture, team_id: int) -> list[int]:
    """Le ultime 10 gare di campionato giocate dalla squadra prima di questa (stesso campionato, niente coppe)."""
    rows = db.execute(
        select(Fixture.api_fixture_id)
        .where(
            Fixture.league_id == match.league_id,
            Fixture.status.in_(FINISHED_STATUSES),
            Fixture.kickoff_at < match.kickoff_at,
            or_(Fixture.home_team_id == team_id, Fixture.away_team_id == team_id),
        )
        .order_by(Fixture.kickoff_at.desc())
        .limit(N.HABITUAL_OF)
    ).all()
    return [int(r[0]) for r in rows]


def match_sides(db: Session, fx: CecchinoTodayFixture) -> dict[str, dict[str, Any]]:
    """Casa e Ospiti: nome, id della squadra presso il fornitore, ultime 10 gare di campionato (dalla piu' recente)."""
    match = db.get(Fixture, int(fx.local_fixture_id)) if fx.local_fixture_id else None
    sides: dict[str, dict[str, Any]] = {}
    if match is None:
        return sides
    api_ids = api_team_ids(db, {int(match.home_team_id), int(match.away_team_id)})
    for side, local_id, name in (("Casa", int(match.home_team_id), fx.home_team_name), ("Ospiti", int(match.away_team_id), fx.away_team_name)):
        sides[side] = {"name": name, "api_team": api_ids.get(local_id), "past": past_league_games(db, match, local_id)}
    return sides


def _stored_xis(db: Session, fixture_ids: list[int], api_team: int) -> tuple[dict[int, list[dict[str, Any]]], set[int]]:
    """Titolari salvati per gara (della squadra) e gare gia' chieste al fornitore (anche se non restituite)."""
    if not fixture_ids:
        return {}, set()
    xis: dict[int, list[dict[str, Any]]] = {}
    asked: set[int] = set()
    for lu in db.execute(select(AnalystLineup).where(AnalystLineup.provider_fixture_id.in_(fixture_ids))).scalars():
        fid = int(lu.provider_fixture_id)
        asked.add(fid)
        if int(lu.provider_team_id) == api_team and lu.starters_json:
            xis[fid] = list(lu.starters_json)
    return xis, asked


def _player_pos(xis: list[list[dict[str, Any]]]) -> dict[int, str]:
    pos: dict[int, str] = {}
    for xi in xis:
        for p in xi:
            if p.get("id") and p.get("pos") and p["id"] not in pos:
                pos[int(p["id"])] = str(p["pos"])
    return pos


def search(
    db: Session,
    user_id: int,
    fx: CecchinoTodayFixture,
    market_key: str | None,
    now: datetime,
    *,
    client: Any = None,
    fetch_rss: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    shared = shared_search(db, fx, now)
    reuse: dict[str, Any] | None = None
    if shared is not None:
        if not needs_refresh(db, fx, shared, now):
            return _copy_for(db, shared, user_id, market_key, now)
        # una sola rilettura dentro l'ultima ora: A e C dalla ricerca del giorno (le assenze si rileggono solo se le
        # ricerche di prima non le hanno salvate)
        src = (shared.summary_json or {}).get("full") or {}
        reuse = {k: v for k, v in src.items() if k == "C" or (k in ("A", "_absences") and "_absences" in src)}
    in_window = lineup_window(fx, now)
    pfid = int(fx.provider_fixture_id)
    cov = coverage(db, fx)
    budget_left = DAILY_CALL_CAP - calls_today(db, now)
    over_cap = budget_left <= 0
    api = client
    if api is None and not over_cap:
        api = default_client()

    sides = match_sides(db, fx)

    # --- formazioni: la gara e lo storico che manca, in una chiamata --------------------------------------------
    lineups_note = None
    want_lineup = cov["lineups"] is not False and in_window
    missing_hist: list[int] = []
    for s in sides.values():
        xis, asked = _stored_xis(db, s["past"], int(s["api_team"] or 0))
        s["xis"] = xis
        missing_hist.extend(fid for fid in s["past"] if fid not in asked)
    # campionato senza formazioni presso il fornitore: lo storico non arriverebbe, non si spende la chiamata
    missing_hist = [] if cov["lineups"] is False else sorted(set(missing_hist))[: BATCH - 1]
    starters: dict[int, list[dict[str, Any]]] = {}
    lineup_error = False
    ids = ([pfid] if want_lineup else []) + missing_hist
    if ids and not over_cap and api is not None:
        try:
            items = _cached("fixtures", tuple(ids), API_TTL_S, lambda: list((api.get("fixtures", {"ids": "-".join(str(i) for i in ids)}) or {}).get("response") or []))
            hist_items = [it for it in items if int((it.get("fixture") or {}).get("id") or 0) != pfid]
            if missing_hist:
                store_items(db, hist_items, missing_hist)
            for it in items:
                if int((it.get("fixture") or {}).get("id") or 0) == pfid:
                    for row in parse_fixture_item(it):
                        if row["status"] == "ok":
                            starters[row["provider_team_id"]] = row["starters_json"] or []
        except Exception:  # noqa: BLE001
            logger.warning("cerca notizie: formazioni non lette per %s", pfid, exc_info=True)
            lineup_error = True
        if missing_hist:
            for s in sides.values():
                s["xis"], _ = _stored_xis(db, s["past"], int(s["api_team"] or 0))
    elif ids and over_cap:
        lineup_error = True
        lineups_note = "tetto giornaliero di chiamate raggiunto"

    for s in sides.values():
        ordered = [s["xis"][fid] for fid in s["past"] if fid in s["xis"]]
        s["habitual"] = N.habitual(ordered)
        s["pos"] = _player_pos(ordered)

    lineups_out = bool(sides) and all(starters.get(int(s["api_team"] or 0)) for s in sides.values())
    compared = {side: N.compare(starters.get(int(s["api_team"] or 0)), s["habitual"]) for side, s in sides.items()} if lineups_out else {}
    if cov["lineups"] is False:
        b_status = N.ST_NOT_COVERED
    elif lineup_error:
        b_status = N.ST_ERROR
    elif not lineups_out:
        b_status = N.ST_EMPTY
        if in_window:
            lineups_note = f"non ancora uscite alle {_rome_hhmm(now)}"
        else:
            lineups_note = "non ancora uscite: si rileggono una volta nell'ultima ora prima del via"
    else:
        b_status = N.ST_OK
    panel_b = {
        "status": b_status,
        "status_label": N.ST_LABELS[b_status],
        "note": lineups_note,
        "lineups_out": lineups_out,
        "teams": {
            side: {
                "name": s["name"],
                "games": s["habitual"]["games"],
                "short_history": s["habitual"]["short_history"],
                "keeper": (s["habitual"]["keeper"] or {}).get("name"),
                "keepers_alternate": s["habitual"]["keepers_alternate"],
                **({k: compared[side][k] for k in ("missing", "missing_count", "by_role", "keeper_missing")} if side in compared else {}),
            }
            for side, s in sides.items()
        },
    }

    # --- riquadro A: assenze ------------------------------------------------------------------------------------
    absences: dict[str, dict[str, Any]] = {}
    a_teams: dict[str, list[dict[str, Any]]] = {side: [] for side in sides}
    a_note = None
    if reuse is not None and "A" in reuse:
        panel_a_reused = reuse["A"]
        a_status = panel_a_reused.get("status") or N.ST_EMPTY
        a_teams = panel_a_reused.get("teams") or a_teams
        absences = reuse.get("_absences") or {}
    elif cov["injuries"] is False:
        a_status = N.ST_NOT_COVERED
    elif over_cap or api is None:
        a_status, a_note = N.ST_ERROR, "tetto giornaliero di chiamate raggiunto"
    else:
        try:
            items = _cached("injuries", pfid, API_TTL_S, lambda: api.get_injuries_by_fixture(pfid))
            by_team: dict[int, list[dict[str, Any]]] = {}
            for it in items or []:
                tid = int((it.get("team") or {}).get("id") or 0)
                pl = it.get("player") or {}
                if tid and pl.get("id"):
                    by_team.setdefault(tid, []).append({"player_id": int(pl["id"]), "player_name": pl.get("name"), "kind": pl.get("type"), "reason": pl.get("reason")})
            for side, s in sides.items():
                hab = s["habitual"]
                hab_ids = {p["id"] for p in hab["players"]} | ({hab["keeper"]["id"]} if hab["keeper"] else set())
                rows = by_team.get(int(s["api_team"] or 0), [])
                a_teams[side] = [
                    {
                        "name": r["player_name"] or "",
                        "role": N.ROLES.get(s["pos"].get(r["player_id"], ""), None),
                        "kind": r["kind"],
                        "reason": r["reason"],
                        "habitual": r["player_id"] in hab_ids,
                    }
                    for r in rows
                ]
                absences[side] = N.injured_habituals(rows, hab)
            a_status = N.ST_OK if any(a_teams.values()) else N.ST_EMPTY
        except Exception:  # noqa: BLE001
            logger.warning("cerca notizie: assenze non lette per %s", pfid, exc_info=True)
            a_status = N.ST_ERROR
    if reuse is not None and "A" in reuse:
        panel_a = reuse["A"]
    else:
        panel_a = {"status": a_status, "status_label": N.ST_LABELS[a_status], "note": a_note, "read_at": now.isoformat(), "teams": a_teams}

    # --- riquadro C: notizie dal web --------------------------------------------------------------------------------
    rss = fetch_rss or _fetch_rss
    per_team: dict[str, dict[str, Any] | None] = {}
    for side, name in (() if reuse is not None and "C" in reuse else (("Casa", fx.home_team_name), ("Ospiti", fx.away_team_name))):
        url = N.feed_url(name or "", fx.country_name)
        try:
            text = _cached("rss", url, RSS_TTL_S, lambda u=url: rss(u))
            per_team[side] = {**N.parse_feed(text, now), "team": name}
        except Exception:  # noqa: BLE001
            logger.info("cerca notizie: Google News non ha risposto per %s", name)
            per_team[side] = None
    panel_c = reuse["C"] if reuse is not None and "C" in reuse else N.news_panel(per_team)

    # --- quota Bet365 del segno in questo momento -------------------------------------------------------------------
    quota, quota_source = None, None
    if market_key and not over_cap and api is not None:
        try:
            from app.services.analyst.closing import book_quotes

            odds = _cached("odds", pfid, API_TTL_S, lambda: api.get_fixture_odds_by_fixture(pfid))
            q = book_quotes(odds, *BET365).get(market_key)
            if q:
                quota, quota_source = round(float(q), 2), "bet365"
        except Exception:  # noqa: BLE001
            logger.warning("cerca notizie: quota non letta per %s", pfid, exc_info=True)
    if quota is None and market_key:
        from app.services.analyst.journal import kpi_row

        q = (kpi_row(fx, market_key) or {}).get("quota_book")
        if q:
            quota, quota_source = round(float(q), 2), "mattino"

    proposal = N.propose(lineups_out, compared, absences)
    summary = {
        "version": N.VERSION,
        "at": now.isoformat(),
        "market_key": market_key,
        "quota": quota,
        "quota_source": quota_source,
        "bookmaker": "Bet365" if quota is not None else None,
        "lineups_out": lineups_out,
        "panels": {"A": a_status, "B": b_status, "C": panel_c["status"]},
        "missing": {side: {k: c[k] for k in ("missing_count", "by_role", "keeper_missing")} for side, c in compared.items()},
        "absences": {side: {"missing_count": c["missing_count"], "keeper_missing": c["keeper_missing"]} for side, c in absences.items()},
        "keepers_alternate": {side: s["habitual"]["keepers_alternate"] for side, s in sides.items()},
        "proposal": proposal,
        "failed": N.ST_ERROR in (a_status, b_status, panel_c["status"]),
        "shared_from": None,
        "refreshed_from": shared.id if reuse is not None and shared is not None else None,
        "lineup_window": in_window,
    }
    full = {"A": panel_a, "B": panel_b, "C": panel_c}
    stored = {**full, "_absences": absences}  # per la rilettura dell'ultima ora senza rifare la chiamata delle assenze
    row = AnalystNewsSearch(user_id=user_id, today_fixture_id=int(fx.id), market_key=market_key, at=now, summary_json={**summary, "full": stored})
    db.add(row)
    db.commit()
    return {"search_id": row.id, **summary, **full, "proposal_label": N.ANSWER_LABELS[proposal["answer"]]}


def _rome_day_start(now: datetime) -> datetime:
    from app.services.analyst.live_entries import ROME

    return now.astimezone(ROME).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def _rome_hhmm(now: datetime) -> str:
    from app.services.analyst.live_entries import ROME

    return now.astimezone(ROME).strftime("%H:%M")


def lineup_window(fx: CecchinoTodayFixture, now: datetime) -> bool:
    """Dentro l'ultima ora prima del via (o dopo): la formazione della gara si chiede."""
    ko = _aware(fx.kickoff)
    return ko is not None and now >= ko - timedelta(minutes=LINEUP_WINDOW_MIN)


def _day_rows(db: Session, fx: CecchinoTodayFixture, now: datetime) -> list[AnalystNewsSearch]:
    start = _rome_day_start(now)
    rows = db.execute(select(AnalystNewsSearch).where(AnalystNewsSearch.today_fixture_id == int(fx.id)).order_by(AnalystNewsSearch.id)).scalars().all()
    return [r for r in rows if (_aware(r.at) or start) >= start and _aware(r.at) is not None]


def needs_refresh(db: Session, fx: CecchinoTodayFixture, shared: AnalystNewsSearch, now: datetime) -> bool:
    """La rilettura dell'ultima ora (20/12/2026): siamo dentro i 60 minuti, la ricerca del giorno e' di prima e nessuno
    ha ancora fatto una ricerca vera (non una copia) dentro i 60 minuti, riuscita o no. Una sola volta per gara."""
    if not lineup_window(fx, now):
        return False
    start = _aware(fx.kickoff) - timedelta(minutes=LINEUP_WINDOW_MIN)
    if (_aware(shared.at) or now) >= start:
        return False
    return not any(not (r.summary_json or {}).get("shared_from") and _aware(r.at) >= start for r in _day_rows(db, fx, now))


def shared_search(db: Session, fx: CecchinoTodayFixture, now: datetime) -> AnalystNewsSearch | None:
    """La ricerca del giorno per questa gara (dal 20/12/2026 l'ultima riuscita, di qualsiasi analista: dopo la rilettura
    dell'ultima ora vale quella); None se non c'e' o non e' riuscita. Le ricerche di prima del 20/12 (senza i riquadri
    salvati) non si riusano."""
    start = _rome_day_start(now)
    rows = db.execute(select(AnalystNewsSearch).where(AnalystNewsSearch.today_fixture_id == int(fx.id)).order_by(AnalystNewsSearch.id.desc())).scalars().all()
    for row in rows:
        at = _aware(row.at)
        if at is None or at < start:
            continue
        summary = row.summary_json or {}
        if summary.get("full") and not summary.get("failed"):
            return row
    return None


def _copy_for(db: Session, src: AnalystNewsSearch, user_id: int, market_key: str | None, now: datetime) -> dict[str, Any]:
    """Copia della ricerca del giorno per un altro analista (o lo stesso): nessuna chiamata, stessa ora della ricerca."""
    summary = {k: v for k, v in (src.summary_json or {}).items() if k != "full"}
    full = {k: v for k, v in ((src.summary_json or {}).get("full") or {}).items() if not k.startswith("_")}
    summary["shared_from"] = src.id
    row = AnalystNewsSearch(user_id=user_id, today_fixture_id=int(src.today_fixture_id), market_key=market_key, at=now, summary_json=summary)
    db.add(row)
    db.commit()
    answer = (summary.get("proposal") or {}).get("answer") or "no"
    return {"search_id": row.id, **summary, **full, "proposal_label": N.ANSWER_LABELS[answer]}


def quota_now(db: Session, fx: CecchinoTodayFixture, market_key: str, now: datetime, *, client: Any = None) -> dict[str, Any]:
    """Quota Bet365 del segno riletta al salvataggio (20/12/2026): una chiamata (cache di 5 minuti per gara), dentro il
    tetto giornaliero. Se non arriva: la quota del mattino, scritta come tale. Mai un blocco."""
    quota, source = None, None
    try:
        over_cap = DAILY_CALL_CAP - calls_today(db, now) <= 0
        api = client if client is not None else (None if over_cap else default_client())
        if api is not None and not over_cap and fx.provider_fixture_id:
            from app.services.analyst.closing import book_quotes

            pfid = int(fx.provider_fixture_id)
            odds = _cached("odds", pfid, API_TTL_S, lambda: api.get_fixture_odds_by_fixture(pfid))
            q = book_quotes(odds, *BET365).get(market_key)
            if q:
                quota, source = round(float(q), 2), "bet365"
    except Exception:  # noqa: BLE001
        logger.warning("quota al salvataggio non letta per %s", getattr(fx, "provider_fixture_id", None), exc_info=True)
    if quota is None:
        from app.services.analyst.journal import kpi_row

        q = (kpi_row(fx, market_key) or {}).get("quota_book")
        if q:
            quota, source = round(float(q), 2), "mattino"
    return {"quota": quota, "source": source, "bookmaker": "Bet365" if source else None, "at": now.isoformat()}


def _fetch_rss(url: str) -> str:
    import httpx

    r = httpx.get(url, timeout=RSS_TIMEOUT_S, headers={"User-Agent": "Mozilla/5.0 (compatible; reader)"}, follow_redirects=True)
    r.raise_for_status()
    return r.text


def news_for_save(
    db: Session, raw: Any, user_id: int, today_fixture_id: int, market_key: str, now: datetime, quota_save: dict[str, Any] | None = None
) -> dict[str, Any]:
    """news_json della giocata. raw = {answer, text, search_id}; la ricerca vale solo se e' dello stesso analista e
    della stessa partita. Dal 30/12/2026 la risposta e' facoltativa (answer None = non risposta)."""
    err = N.answer_error(raw)
    if err:
        raise ValueError(err)
    clean = N.clean_answer(raw) or {"answer": None, "text": ""}
    search_row = None
    sid = raw.get("search_id") if isinstance(raw, dict) else None
    if sid:
        try:
            search_row = db.get(AnalystNewsSearch, int(sid))
        except (TypeError, ValueError):
            search_row = None
        if search_row is not None and (int(search_row.user_id) != int(user_id) or int(search_row.today_fixture_id) != int(today_fixture_id)):
            search_row = None
    summary = {k: v for k, v in (search_row.summary_json or {}).items() if k != "full"} if search_row is not None else None
    if summary is not None and summary.get("market_key") != market_key:
        # quota al clic letta per un altro segno: non vale per questa giocata
        summary = {**summary, "quota": None, "quota_source": None, "quota_note": "ricerca fatta su un altro segno"}
    proposal = (summary or {}).get("proposal")
    return {
        "version": N.VERSION,
        "answer": clean["answer"],
        "label": N.ANSWER_LABELS.get(clean["answer"], "Non risposta"),
        "text": clean["text"],
        "proposal": proposal,
        "changed": bool(proposal) and clean["answer"] is not None and proposal.get("answer") != clean["answer"],
        "search_id": search_row.id if search_row is not None else None,
        "search": summary,
        # 20/12/2026: la quota che conta e' quella riletta al salvataggio per il segno scelto (None in live)
        "quota_save": (quota_save or {}).get("quota"),
        "quota_save_source": (quota_save or {}).get("source"),
        "quota_save_at": (quota_save or {}).get("at"),
        "answered_at": now.isoformat(),
    }
