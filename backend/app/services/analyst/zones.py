"""Descrizione delle posizioni della classifica (capitolato del 24/11/2026, modifica 17).

API-Football da' nel campo description di standings la zona di ogni posizione ("Promotion", "Relegation",
"Champions League"...). Si legge una volta a settimana per campionato del Diario di oggi e domani: una chiamata per
campionato. Con piu' gironi (conference, Apertura e Clausura nella stessa risposta) la classifica del fornitore non
coincide con la nostra: si salva "groups" e la motivazione resta n.d.

Dal 03/12/2026 (Giovanni, prompt 4) si legge una volta al giorno e si salvano anche i punti UFFICIALI di ogni
squadra: penalita' = punti ufficiali - (3 x vinte + pareggi) del fornitore. La nostra classifica e' ricostruita dai
risultati e una penalita' non si vedrebbe mai. Penalita' solo con un girone unico (con piu' gironi i punti di una
fase possono partire da quelli dimezzati di un'altra: non si indovina).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_capitolato import AnalystLeagueZones
from app.models.league import League
from app.models.season import Season
from app.services.analyst.lineups import _admitted_upcoming

logger = logging.getLogger(__name__)

REFRESH = timedelta(days=1)  # dal 03/12/2026 una volta al giorno (prima a settimana)
RETRY = timedelta(days=1)


def parse_standings(response: list[dict[str, Any]]) -> tuple[str, int | None, dict[str, Any] | None]:
    """(status, squadre, {posizione: descrizione}) dalla risposta di standings."""
    groups: list[list[dict[str, Any]]] = []
    for item in response or []:
        for group in ((item.get("league") or {}).get("standings") or []):
            if isinstance(group, list) and group:
                groups.append(group)
    if not groups:
        return "nd", None, None
    if len(groups) > 1:
        # 05/12/2026 (correttivi, prompt 10): zone di ogni girone con le sue squadre (Turchia 2. Lig a due gironi)
        return "groups", None, {
            "groups": [
                {
                    "teams": [int((e.get("team") or {}).get("id")) for e in g if (e.get("team") or {}).get("id") is not None],
                    "zones": {str(int(e["rank"])): (e.get("description") or None) for e in g if e.get("rank") is not None},
                }
                for g in groups
            ]
        }
    zones = {str(int(e["rank"])): (e.get("description") or None) for e in groups[0] if e.get("rank") is not None}
    return "ok", len(groups[0]), zones


def parse_points(response: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Punti ufficiali per squadra del fornitore: {id squadra: {points, win, draw, played, penalty}} (girone unico)."""
    groups = [g for item in response or [] for g in ((item.get("league") or {}).get("standings") or []) if isinstance(g, list) and g]
    if len(groups) != 1:
        return None
    out: dict[str, Any] = {}
    for e in groups[0]:
        team = (e.get("team") or {}).get("id")
        record = e.get("all") or {}
        if team is None or e.get("points") is None:
            continue
        win, draw = int(record.get("win") or 0), int(record.get("draw") or 0)
        points = int(e["points"])
        out[str(int(team))] = {"points": points, "win": win, "draw": draw, "played": record.get("played"), "penalty": points - (3 * win + draw)}
    return out or None


def refresh_zones(db: Session, client: Any, now: datetime | None = None, *, max_calls: int = 6) -> dict[str, int]:
    now = now or datetime.now(timezone.utc)
    pairs = {(int(f.league_id), int(f.season_id)) for _, f in _admitted_upcoming(db, now)}
    if not pairs:
        return {"leagues": 0, "calls": 0}
    have = {
        (int(z.league_id), int(z.season_id)): z
        for z in db.execute(select(AnalystLeagueZones).where(AnalystLeagueZones.league_id.in_({p[0] for p in pairs}))).scalars()
    }
    todo = []
    for pair in sorted(pairs):
        z = have.get(pair)
        if z is None:
            todo.append(pair)
            continue
        fetched = z.fetched_at if z.fetched_at.tzinfo else z.fetched_at.replace(tzinfo=timezone.utc)
        if now - fetched > (REFRESH if z.status == "ok" else RETRY):
            todo.append(pair)
    out = {"leagues": len(pairs), "calls": 0}
    for league_id, season_id in todo[:max_calls]:
        league, season = db.get(League, league_id), db.get(Season, season_id)
        if league is None or season is None:
            continue
        try:
            response = client.get_standings(int(league.api_league_id), int(season.year))
        except Exception:  # noqa: BLE001 - un campionato senza classifica non ferma gli altri
            logger.warning("diario: classifica di %s non letta", league.name, exc_info=True)
            response = []
        out["calls"] += 1
        status, teams, zones = parse_standings(response)
        points = parse_points(response)
        row = have.get((league_id, season_id))
        if row is None:
            row = AnalystLeagueZones(league_id=league_id, season_id=season_id, status=status, teams=teams, zones_json=zones, points_json=points, fetched_at=now)
            db.add(row)
        else:
            row.status, row.teams, row.zones_json, row.points_json, row.fetched_at = status, teams, zones, points, now
    db.commit()
    return out


def zones_for(db: Session, pairs: set[tuple[int, int]]) -> dict[tuple[int, int], dict[str, Any]]:
    if not pairs:
        return {}
    out = {}
    for z in db.execute(select(AnalystLeagueZones).where(AnalystLeagueZones.league_id.in_({p[0] for p in pairs}))).scalars():
        pair = (int(z.league_id), int(z.season_id))
        if pair in pairs:
            out[pair] = {
                "status": z.status,
                "teams": z.teams,
                "zones": z.zones_json or {},
                "points": getattr(z, "points_json", None) or {},
                "fetched_at": z.fetched_at.isoformat() if z.fetched_at else None,
            }
    return out


def zone_of_group(db: Session, zones_row: dict[str, Any] | None, local_team_id: int) -> dict[str, Any] | None:
    """Con piu' gironi: le zone del girone della squadra, se uno solo la contiene (05/12/2026). Altrimenti la riga com'e'."""
    if not zones_row or zones_row.get("status") != "groups":
        return zones_row
    groups = (zones_row.get("zones") or {}).get("groups") or []
    if not groups:
        return zones_row
    from app.services.analyst.lineups import api_team_ids

    api = api_team_ids(db, {int(local_team_id)}).get(int(local_team_id))
    mine = [g for g in groups if api is not None and int(api) in {int(t) for t in g.get("teams") or []}]
    if len(mine) != 1:
        return zones_row
    return {**zones_row, "status": "ok", "teams": len(mine[0].get("teams") or []), "zones": mine[0].get("zones") or {}}


def penalties_for(db: Session, zones_row: dict[str, Any] | None, team_ids: set[int]) -> dict[int, int]:
    """Penalita' (punti tolti, numero negativo) delle nostre squadre, dai punti ufficiali del fornitore."""
    points = (zones_row or {}).get("points") or {}
    if not points or not team_ids:
        return {}
    from app.services.analyst.lineups import api_team_ids

    out: dict[int, int] = {}
    for local, api in api_team_ids(db, set(team_ids)).items():
        entry = points.get(str(int(api)))
        if entry and int(entry.get("penalty") or 0) != 0:
            out[int(local)] = int(entry["penalty"])
    return out
