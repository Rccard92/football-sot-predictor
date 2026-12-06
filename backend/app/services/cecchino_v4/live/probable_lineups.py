"""Probabili formazioni SportAPI (RapidAPI) per le partite V4 — dal 06/12/2026 la base dell'analisi giocatori.

Ogni partita V4 nelle prossime 36 ore viene collegata all'evento SportAPI (calendario del giorno, nomi delle squadre e
orario). Poi si scarica la formazione (probabile finche' `confirmed` e' falso) e si ricontrolla: ogni 3 ore oltre le 6
ore dal calcio d'inizio, ogni ora entro 6 ore, ogni 20 minuti nell'ultima ora e mezza. Si smette con la formazione
ufficiale (API-Football o SportAPI confermata). Una riga nuova solo quando i titolari cambiano.

I titolari si collegano agli id API-Football per nome (`link_player_name`): cosi' i motori giocatori V5 (M1, M1b, F1,
P1) lavorano sulla probabile come sulla ufficiale. `best_lineup` sceglie la formazione da usare: ufficiale se c'e',
altrimenti l'ultima probabile con 11 titolari collegati per parte.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.cecchino_v4 import CecchinoV4Fixture, CecchinoV4ProbableLineup, CecchinoV4SportApiEvent

logger = logging.getLogger(__name__)

HORIZON = timedelta(hours=36)
REMATCH_AFTER = timedelta(hours=3)  # evento non trovato: si riprova dopo
MATCH_MAX_GAP_S = 3 * 3600  # orario SportAPI vs V4 con entrambi i nomi uguali
MATCH_ONE_NAME_GAP_S = 5 * 60  # con un solo nome uguale l'orario deve coincidere
MIN_QUOTA_LEFT = 300  # sotto questa quota residua RapidAPI ci si ferma
MAX_CALLS_PER_RUN = 150
PAUSE_S = 0.25
FINAL = ("FT", "AET", "PEN", "PST", "CANC", "ABD", "AWD", "WO")
SOURCE_OFFICIAL = "ufficiale"
SOURCE_PROBABLE = "probabile"
# id SportAPI (uniqueTournament) dei 16 campionati: dal 06/12/2026 il calendario si chiede per campionato
UNIQUE_TOURNAMENTS = {
    "E0": 17, "E1": 18, "E2": 24, "E3": 25, "SP1": 8, "SP2": 54, "I1": 23, "I2": 53,
    "D1": 35, "D2": 44, "F1": 34, "F2": 182, "N1": 37, "P1": 238, "T1": 52, "B1": 38,
}


def refresh_every(minutes_to_kickoff: float) -> timedelta:
    if minutes_to_kickoff > 360:
        return timedelta(hours=3)
    if minutes_to_kickoff > 90:
        return timedelta(hours=1)
    return timedelta(minutes=20)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# --- lettura della risposta SportAPI ----------------------------------------------------------------------------------
def _player(row: dict[str, Any]) -> dict[str, Any]:
    from app.services.sportapi.sportapi_payload import player_display_name, player_id_from_row

    pl = row.get("player") if isinstance(row.get("player"), dict) else {}
    pos = str(row.get("position") or pl.get("position") or "")[:1].upper() or None
    return {"sportapi_id": player_id_from_row(row), "name": player_display_name(row), "short": pl.get("shortName"), "pos": pos}


def parse_lineups(body: Any) -> dict[str, Any] | None:
    """{"confirmed", "home": {"formation", "starters", "bench", "missing"}, "away": {...}}; None senza titolari."""
    from app.services.sportapi.sportapi_payload import lineups_block, missing_from_side, players_from_side, side_block

    lu = lineups_block(body)
    if not lu:
        return None
    out: dict[str, Any] = {"confirmed": bool(lu.get("confirmed", False))}
    for side in ("home", "away"):
        sb = side_block(lu, side)
        players = players_from_side(sb)
        missing = []
        for m in missing_from_side(sb):
            missing.append({**_player(m), "type": m.get("type"), "reason": m.get("description") or m.get("reason")})
        out[side] = {
            "formation": sb.get("formation"),
            "starters": [_player(p) for p in players if not (p.get("substitute") or p.get("isSubstitute"))],
            "bench": [_player(p) for p in players if p.get("substitute") or p.get("isSubstitute")],
            "missing": missing,
        }
    if not out["home"]["starters"] and not out["away"]["starters"]:
        return None
    return out


def link_players(parsed: dict[str, Any], candidates: list[tuple[int, str, str]]) -> dict[str, int]:
    """Aggiunge "id" API-Football a titolari, panchina e assenti; ritorna i titolari collegati per parte."""
    from app.services.cecchino_v4.live.normalize import link_player_name

    linked = {}
    for side in ("home", "away"):
        block = parsed.get(side) or {}
        for group in ("starters", "bench", "missing"):
            for p in block.get(group) or []:
                hit = link_player_name(p.get("name"), candidates, side)
                if hit is None and p.get("short"):
                    hit = link_player_name(p.get("short"), candidates, side)
                p["id"] = hit[0] if hit else None
        linked[side] = sum(1 for p in block.get("starters") or [] if p.get("id") is not None)
    return linked


def _strip(obj: Any) -> Any:
    """Payload senza le traduzioni dei nomi (meta' del peso)."""
    if isinstance(obj, dict):
        return {k: _strip(v) for k, v in obj.items() if k != "fieldTranslations"}
    if isinstance(obj, list):
        return [_strip(v) for v in obj]
    return obj


def _starters_key(parsed: dict[str, Any]) -> tuple:
    return tuple(tuple(sorted(f"{p.get('sportapi_id')}|{p.get('name')}" for p in (parsed.get(s) or {}).get("starters") or [])) for s in ("home", "away"))


# --- collegamento partita V4 -> evento SportAPI ------------------------------------------------------------------------
def match_event(fx: Any, events: list[dict[str, Any]]) -> tuple[int, dict[str, Any]] | None:
    """Evento SportAPI della partita: entrambi i nomi uguali entro 3 ore, oppure uno solo con orario identico; unico."""
    from app.services.sportapi.sportapi_normalize import team_names_match_fuzzy
    from app.services.sportapi.sportapi_payload import event_home_away_names, event_id, event_start_timestamp

    kickoff = _aware(fx.kickoff_at).timestamp()
    homes = [n for n in (fx.home_team, getattr(fx, "home_team_history", None)) if n]
    aways = [n for n in (fx.away_team, getattr(fx, "away_team_history", None)) if n]
    both, one = [], []
    for ev in events:
        ts, eid = event_start_timestamp(ev), event_id(ev)
        if ts is None or eid is None:
            continue
        gap = abs(ts - kickoff)
        if gap > MATCH_MAX_GAP_S:
            continue
        hn, an = event_home_away_names(ev)
        h = any(team_names_match_fuzzy(hn, n) for n in homes)
        a = any(team_names_match_fuzzy(an, n) for n in aways)
        info = {"event_id": eid, "home": hn, "away": an, "gap_s": int(gap), "both": h and a}
        if h and a:
            both.append((eid, info))
        elif (h or a) and gap <= MATCH_ONE_NAME_GAP_S:
            one.append((eid, info))
    if len(both) == 1:
        return both[0]
    if not both and len(one) == 1:
        return one[0]
    return None


# --- job ---------------------------------------------------------------------------------------------------------------
class _QuotaLow(Exception):
    pass


def run(db: Session, *, now: datetime, client: Any | None = None, max_calls: int = MAX_CALLS_PER_RUN, heartbeat: Any = None) -> dict[str, Any]:
    from app.core.config import sportapi_configured
    from app.services.cecchino_v4.live.jobs import player_candidates
    from app.services.cecchino_v4.live.normalize import LINEUPS_OFFICIAL
    from app.services.sportapi.sportapi_client import SportApiClient, SportApiError
    from app.services.sportapi.sportapi_payload import extract_events_list, is_football_event

    if client is None:
        if not sportapi_configured():
            return {"skipped": "SportAPI non configurata (SPORTAPI_ENABLED / SPORTAPI_RAPIDAPI_KEY)"}
        client = SportApiClient()
    fixtures = list(
        db.scalars(
            select(CecchinoV4Fixture)
            .where(CecchinoV4Fixture.kickoff_at > now, CecchinoV4Fixture.kickoff_at <= now + HORIZON,
                   CecchinoV4Fixture.status.notin_(FINAL), CecchinoV4Fixture.lineups_status != LINEUPS_OFFICIAL)
            .order_by(CecchinoV4Fixture.kickoff_at)
        ).all()
    )
    out: dict[str, Any] = {"fixtures": len(fixtures), "matched_new": 0, "not_found": 0, "fetched": 0, "new_snapshots": 0,
                           "unchanged": 0, "relinked": 0, "no_lineup_yet": 0, "errors": 0, "stopped": None}
    if not fixtures:
        return {**out, "calls": 0}
    maps = {m.fixture_id: m for m in db.scalars(select(CecchinoV4SportApiEvent).where(CecchinoV4SportApiEvent.fixture_id.in_([f.id for f in fixtures]))).all()}
    events_by_day: dict[str, list[dict[str, Any]] | None] = {}

    def spend() -> None:
        if client.calls >= max_calls:
            raise _QuotaLow(f"tetto di {max_calls} chiamate per giro")
        left = client.quota.get("x-ratelimit-requests-remaining")
        if left is not None and str(left).isdigit() and int(left) < MIN_QUOTA_LEFT:
            raise _QuotaLow(f"quota RapidAPI residua {left}")
        if client.calls:
            time.sleep(PAUSE_S)

    try:
        for i, fx in enumerate(fixtures):
            if heartbeat:
                heartbeat(f"probabili {fx.home_team} - {fx.away_team}", (i + 1) / len(fixtures) * 100.0)
            m = maps.get(fx.id)
            # evento non trovato: si riprova dopo 3 ore; subito se il calendario era vuoto o in errore
            retry = m is not None and m.event_id is None and (
                now - _aware(m.matched_at) >= REMATCH_AFTER or not (m.match_json or {}).get("events")
            )
            if m is None or retry:
                day = _aware(fx.kickoff_at).astimezone(timezone.utc).date().isoformat()
                ut = UNIQUE_TOURNAMENTS.get(fx.league_code)
                if ut is None:
                    continue
                key = f"{ut}/{day}"
                if key not in events_by_day:
                    spend()
                    try:
                        events_by_day[key] = [e for e in extract_events_list(client.get_unique_tournament_events(ut, day)) if is_football_event(e)]
                    except SportApiError as exc:
                        if "404" in str(exc):  # SportAPI risponde 404 quando il campionato quel giorno non ha partite
                            events_by_day[key] = []
                        else:
                            logger.warning("calendario SportAPI %s: %s", key, exc)
                            events_by_day[key] = None
                            out["errors"] += 1
                if events_by_day[key] is None:  # chiamata fallita: non si segna nulla, si riprova al prossimo giro
                    continue
                hit = match_event(fx, events_by_day[key])
                if m is None:
                    m = CecchinoV4SportApiEvent(fixture_id=fx.id, matched_at=now)
                    db.add(m)
                    maps[fx.id] = m
                m.matched_at = now
                m.event_id = hit[0] if hit else None
                m.match_json = hit[1] if hit else {"searched": key, "events": len(events_by_day[key])}
                out["matched_new" if hit else "not_found"] += 1
                db.commit()
            if m.event_id is None:
                continue
            last = db.scalars(
                select(CecchinoV4ProbableLineup).where(CecchinoV4ProbableLineup.fixture_id == fx.id)
                .order_by(CecchinoV4ProbableLineup.taken_at.desc()).limit(1)
            ).first()
            if last is not None and last.confirmed:
                continue
            minutes = (_aware(fx.kickoff_at) - now).total_seconds() / 60.0
            tried = (m.match_json or {}).get("lineup_tried_at")
            last_check = _aware(last.checked_at) if last is not None else (_aware(datetime.fromisoformat(tried)) if tried else None)
            if last_check is not None and now - last_check < refresh_every(minutes):
                continue
            spend()
            m.match_json = {**(m.match_json or {}), "lineup_tried_at": now.isoformat()}
            db.commit()
            try:
                body = client.get_lineups(int(m.event_id))
            except SportApiError as exc:
                if "404" in str(exc):
                    out["no_lineup_yet"] += 1
                else:
                    out["errors"] += 1
                    logger.warning("formazione SportAPI %s: %s", m.event_id, exc)
                continue
            out["fetched"] += 1
            parsed = parse_lineups(body)
            if parsed is None:
                out["no_lineup_yet"] += 1
                continue
            if last is not None and _starters_key(last.lineups_json) == _starters_key(parsed) and bool(last.confirmed) == parsed["confirmed"]:
                last.checked_at = now
                out["unchanged"] += 1
                before = sum(((last.lineups_json or {}).get("linked") or {}).values())
                if before < 22:  # stessi titolari: si riprova solo a collegare chi mancava
                    parsed["linked"] = link_players(parsed, player_candidates(db, fx))
                    if sum(parsed["linked"].values()) > before:
                        last.lineups_json = parsed
                        out["relinked"] += 1
                db.commit()
                continue
            parsed["linked"] = link_players(parsed, player_candidates(db, fx))
            db.add(CecchinoV4ProbableLineup(fixture_id=fx.id, event_id=int(m.event_id), confirmed=parsed["confirmed"],
                                            taken_at=now, checked_at=now, lineups_json=parsed, payload_json=_strip(body)))
            out["new_snapshots"] += 1
            db.commit()
    except _QuotaLow as exc:
        out["stopped"] = str(exc)
    return {**out, "calls": client.calls, "quota": dict(client.quota)}


# --- formazione da usare -----------------------------------------------------------------------------------------------
def latest_probable(db: Session, fixture_id: int, before: datetime | None = None) -> CecchinoV4ProbableLineup | None:
    q = select(CecchinoV4ProbableLineup).where(CecchinoV4ProbableLineup.fixture_id == fixture_id)
    if before is not None:
        q = q.where(CecchinoV4ProbableLineup.taken_at <= before)
    return db.scalars(q.order_by(CecchinoV4ProbableLineup.taken_at.desc()).limit(1)).first()


def as_v4_lineups(row: CecchinoV4ProbableLineup) -> dict[str, Any] | None:
    """Probabile nel formato di `lineups_json` V4 (solo titolari collegati); None se una parte non ha 11 collegati."""
    lu = row.lineups_json or {}
    out: dict[str, Any] = {}
    for side in ("home", "away"):
        block = lu.get(side) or {}
        starters = [{"id": p["id"], "name": p.get("name"), "pos": p.get("pos") or "M"} for p in block.get("starters") or [] if p.get("id") is not None]
        if len(starters) < 11:
            return None
        bench = [{"id": p["id"], "name": p.get("name"), "pos": p.get("pos")} for p in block.get("bench") or [] if p.get("id") is not None]
        out[side] = {"formation": block.get("formation"), "starters": starters[:11], "bench": bench}
    return out


def best_lineup(db: Session, f: Any) -> tuple[dict[str, Any] | None, str | None, Any]:
    """(lineups_json, fonte, riga probabile): ufficiale se c'e', altrimenti l'ultima probabile completa."""
    from app.services.cecchino_v4.live.normalize import LINEUPS_OFFICIAL

    if f.lineups_status == LINEUPS_OFFICIAL and isinstance(f.lineups_json, dict):
        return f.lineups_json, SOURCE_OFFICIAL, None
    row = latest_probable(db, int(f.id))
    if row is None:
        return None, None, None
    lu = as_v4_lineups(row)
    return (lu, SOURCE_PROBABLE, row) if lu is not None else (None, None, row)


class WithLineup:
    """La partita con una formazione diversa da `lineups_json` (la probabile), il resto invariato."""

    def __init__(self, f: Any, lineups_json: dict[str, Any]) -> None:
        self._f = f
        self.lineups_json = lineups_json

    def __getattr__(self, name: str) -> Any:
        return getattr(self._f, name)


# --- quanto ci prende la probabile -------------------------------------------------------------------------------------
def accuracy(db: Session, fixtures: list[Any]) -> dict[str, Any]:
    """Per ogni partita con ufficiale: ultima probabile presa prima dell'ufficiale, titolari indovinati su 11 per parte."""
    from app.services.cecchino_v4.live.normalize import LINEUPS_OFFICIAL, fold_name

    rows, hits, total = [], 0, 0
    for f in fixtures:
        if f.lineups_status != LINEUPS_OFFICIAL or not isinstance(f.lineups_json, dict):
            continue
        fetched = f.lineups_json.get("fetched_at")
        try:
            cut = _aware(datetime.fromisoformat(str(fetched).replace("Z", "+00:00"))) if fetched else None
        except ValueError:
            cut = None
        prob = latest_probable(db, int(f.id), before=cut)
        if prob is None:
            continue
        sides = {}
        for side in ("home", "away"):
            off = (f.lineups_json.get(side) or {}).get("starters") or []
            off_ids = {int(p["id"]) for p in off if p.get("id") is not None}
            off_names = {fold_name(p.get("name")).split()[-1] for p in off if p.get("name")}
            guessed = 0
            for p in ((prob.lineups_json or {}).get(side) or {}).get("starters") or []:
                if p.get("id") is not None and int(p["id"]) in off_ids:
                    guessed += 1
                elif p.get("id") is None and fold_name(p.get("name")).split()[-1:] and fold_name(p.get("name")).split()[-1] in off_names:
                    guessed += 1
            sides[side] = guessed
            hits += guessed
            total += 11
        rows.append({"fixture_id": f.id, "match": f"{f.home_team} - {f.away_team}", "competition": f.competition,
                     "probable_taken_at": _aware(prob.taken_at).isoformat(), "confirmed": prob.confirmed, **sides})
    return {"fixtures": len(rows), "starters_guessed_pct": round(100.0 * hits / total, 1) if total else None,
            "avg_per_11": round(11.0 * hits / total, 2) if total else None, "rows": rows}
