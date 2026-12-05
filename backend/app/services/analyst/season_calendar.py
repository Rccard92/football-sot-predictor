"""Calendario ufficiale della stagione (correttivi di Giovanni del 04/12/2026, prompt 10 e 2).

Le giornate totali stimate dal nostro archivio sbagliavano (Serie A 37 invece di 38, Slovenia 34 invece di 36,
Giappone J1 14 con 20 squadre) e da li' partivano "ultime giornate", P27 e motivazione. Il fornitore da' in una
chiamata (fixtures?league=&season=) tutte le gare della stagione, anche quelle senza data: si legge una volta a
settimana per campionato del Diario di oggi e domani e si tiene in analyst_season_calendars.

Dal calendario, per una squadra e una gara:
- gare di campionato della squadra nella stagione (per torneo: Apertura e Clausura separati) = giornate totali;
- gare prima di questa = giocate; giornata in corso = giocate + 1; rimaste = totali - giocate (compresa questa);
- girone: le squadre che si incontrano nella stagione regolare (Turchia 2. Lig: due gironi separati);
- "esatto" solo se il calendario copre tutto il girone (almeno (squadre - 1) x 2 gare, squadre - 1 per Apertura e
  Clausura), altrimenti e' una stima;
- pausa invernale: la prossima gara di campionato dopo questa e' oltre 21 giorni (decisione di Giovanni del
  05/12/2026, contata sulle gare di campionato e non di coppa).
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_capitolato import AnalystSeasonCalendar
from app.models.league import League
from app.models.season import Season
from app.services.analyst.form import _TOURNAMENTS, is_knockout, tournament_of
from app.services.analyst.lineups import _admitted_upcoming

logger = logging.getLogger(__name__)

REFRESH = timedelta(days=7)  # una chiamata per campionato a settimana (Giovanni, 05/12/2026)
RETRY = timedelta(days=1)
WINTER_BREAK_DAYS = 21  # prossima gara di campionato oltre 21 giorni: pausa invernale, mai "fine"
SAME_GAME = timedelta(hours=12)  # la gara del calendario e' "questa" se l'orario e' entro 12 ore
_CANCELLED = {"CANC"}


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def parse_calendar(response: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Gare della risposta di fixtures?league&season in forma compatta (id squadre del fornitore)."""
    out: list[dict[str, Any]] = []
    for item in response or []:
        fx, lg, teams = item.get("fixture") or {}, item.get("league") or {}, item.get("teams") or {}
        home, away = (teams.get("home") or {}).get("id"), (teams.get("away") or {}).get("id")
        if home is None or away is None:
            continue
        out.append(
            {
                "d": fx.get("date"),
                "r": lg.get("round"),
                "h": int(home),
                "a": int(away),
                "s": ((fx.get("status") or {}).get("short")) or None,
            }
        )
    return out


def refresh_season_calendar(db: Session, client: Any, now: datetime | None = None, *, max_calls: int = 4) -> dict[str, int]:
    """Legge il calendario dei campionati del Diario di oggi e domani (al massimo max_calls a giro, ogni 5 minuti)."""
    now = now or datetime.now(timezone.utc)
    pairs = {(int(f.league_id), int(f.season_id)) for _, f in _admitted_upcoming(db, now)}
    if not pairs:
        return {"leagues": 0, "calls": 0}
    have = {
        (int(c.league_id), int(c.season_id)): c
        for c in db.execute(select(AnalystSeasonCalendar).where(AnalystSeasonCalendar.league_id.in_({p[0] for p in pairs}))).scalars()
    }
    todo = []
    for pair in sorted(pairs):
        c = have.get(pair)
        if c is None:
            todo.append(pair)
            continue
        fetched = c.fetched_at if c.fetched_at.tzinfo else c.fetched_at.replace(tzinfo=timezone.utc)
        if now - fetched > (REFRESH if c.status == "ok" else RETRY):
            todo.append(pair)
    out = {"leagues": len(pairs), "calls": 0}
    for league_id, season_id in todo[:max_calls]:
        league, season = db.get(League, league_id), db.get(Season, season_id)
        if league is None or season is None:
            continue
        try:
            response = client.get_fixtures(int(league.api_league_id), int(season.year))
        except Exception:  # noqa: BLE001 - un campionato senza calendario non ferma gli altri
            logger.warning("diario: calendario di %s non letto", league.name, exc_info=True)
            response = []
        out["calls"] += 1
        games = parse_calendar(response)
        status = "ok" if games else "nd"
        row = have.get((league_id, season_id))
        if row is None:
            db.add(AnalystSeasonCalendar(league_id=league_id, season_id=season_id, status=status, games=len(games), games_json=games, fetched_at=now))
        else:
            row.status, row.games, row.games_json, row.fetched_at = status, len(games), games, now
    db.commit()
    return out


class SeasonCalendar:
    """Il calendario di un campionato in una stagione (id squadre del fornitore)."""

    def __init__(self, games: list[dict[str, Any]] | None):
        self.games: list[dict[str, Any]] = []
        for g in games or []:
            if g.get("s") in _CANCELLED or g.get("h") is None or g.get("a") is None:
                continue
            self.games.append({**g, "dt": _parse_dt(g.get("d")), "h": int(g["h"]), "a": int(g["a"])})
        self._groups: dict[str, dict[int, frozenset[int]]] = {}

    def __bool__(self) -> bool:
        return bool(self.games)

    def _regular(self, tour: str) -> list[dict[str, Any]]:
        return [g for g in self.games if not is_knockout(g.get("r")) and tournament_of(g.get("r")) == tour]

    def groups(self, tour: str = "") -> dict[int, frozenset[int]]:
        """Squadra -> squadre del suo girone (chi si incontra nella stagione regolare)."""
        if tour in self._groups:
            return self._groups[tour]
        parent: dict[int, int] = {}

        def find(x: int) -> int:
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for g in self._regular(tour):
            ra, rb = find(g["h"]), find(g["a"])
            if ra != rb:
                parent[ra] = rb
        members: dict[int, set[int]] = defaultdict(set)
        for team in list(parent):
            members[find(team)].add(team)
        out = {team: frozenset(members[find(team)]) for team in parent}
        self._groups[tour] = out
        return out

    def team_view(self, api_team: int, kickoff: datetime | None, round_name: str | None) -> dict[str, Any] | None:
        """Giornate della squadra alla data della gara: totali, giocate, rimaste (compresa questa), esatto, pausa."""
        if kickoff is None or is_knockout(round_name):
            return None
        tour = tournament_of(round_name)
        mine = sorted(
            (g for g in self._regular(tour) if int(api_team) in (g["h"], g["a"])),
            key=lambda g: g["dt"] or datetime.max.replace(tzinfo=timezone.utc),
        )
        if not mine:
            return None
        group = self.groups(tour).get(int(api_team), frozenset())
        # gara gia' passata ma rinviata: resta da giocare
        played = sum(1 for g in mine if g["dt"] is not None and g["dt"] < kickoff - SAME_GAME and g.get("s") != "PST")
        total = len(mine)
        after = [g for g in mine if g["dt"] is not None and g["dt"] > kickoff + SAME_GAME]
        full = (len(group) - 1) * (1 if tour in _TOURNAMENTS else 2)
        out: dict[str, Any] = {
            "games": max(total - played, 0),
            "season_games": total,
            "round": played + 1,
            "exact": len(group) >= 4 and total >= full,
            "group_teams": len(group),
            "source": "calendario",
        }
        if after and (after[0]["dt"] - kickoff).days > WINTER_BREAK_DAYS:
            out["break_until"] = after[0]["dt"].date().isoformat()
        return out


def calendars_for(db: Session, pairs: set[tuple[int, int]]) -> dict[tuple[int, int], SeasonCalendar]:
    if not pairs:
        return {}
    out: dict[tuple[int, int], SeasonCalendar] = {}
    for c in db.execute(select(AnalystSeasonCalendar).where(AnalystSeasonCalendar.league_id.in_({p[0] for p in pairs}))).scalars():
        pair = (int(c.league_id), int(c.season_id))
        if pair in pairs and c.status == "ok":
            out[pair] = SeasonCalendar(c.games_json)
    return out


__all__ = ["SeasonCalendar", "calendars_for", "parse_calendar", "refresh_season_calendar"]
