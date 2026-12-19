"""Lettura della partita (19/12/2026, docs/v5/LETTURA_PARTITA_PIANO.md): i fatti che il Cecchino sa di una partita,
detti come li direbbe un analista. Arbitro, squadre, giocatori sotto la lente, precedenti.

Ogni fatto porta un peso:
- «pesa»: un tratto che si ripete nel tempo e che sposta le giocate (misurato, vedi RELIABILITY);
- «racconto»: vero, ma non dice niente sulla partita di oggi piu' di quanto dicano gia' i fatti che pesano.

Il criterio e' misurato, non a sensazione: si divide la storia di un arbitro o di un giocatore in due meta' (partite
pari e dispari); un tratto vero si ripete nelle due meta', il caso no. Misure del 19/12/2026 sul database del Cecchino.

Qui non si tocca nessuna giocata e nessuna probabilita': sono fatti da leggere. Nessuna chiamata API: tutto viene dallo
storico gia' caricato e da due letture del database.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.cecchino_v5.model import referee_key, season_of

logger = logging.getLogger(__name__)

PESA, RACCONTO = "pesa", "racconto"
WEIGHTS = (PESA, RACCONTO)

# ripetibilita' fra partite pari e dispari, misurata il 19/12/2026 (correlazione fra le due meta')
RELIABILITY: dict[str, dict[str, Any]] = {
    "giocatore_ammonito": {"value": 0.57, "sample": "7.224 giocatori con almeno 40 partite", "weight": PESA},
    "arbitro_severita": {"value": 0.54, "sample": "299 arbitri con almeno 40 partite", "weight": PESA},
    "arbitro_casa_trasferta": {"value": 0.08, "sample": "gli stessi 299 arbitri", "weight": RACCONTO},
    "giocatore_contro_arbitro": {"value": 0.00, "sample": "11.864 coppie con almeno 6 partite", "weight": RACCONTO},
}

H2H_LIMIT = 6
FORM_GAMES = 5
TEAM_MIN_GAMES = 3
PLAYER_MIN_APPS = 5
BOOKED_RATE = 0.25  # giocatore «da cartellino»: ammonito in almeno una partita su quattro
SOT_PER_GAME = 0.8  # tiratore: almeno 0,8 tiri in porta a partita
SOT_MIN_MINUTES = 45
GOAL_STREAK = 3  # gol in almeno 3 delle ultime 5
REF_PAIR_MIN_GAMES = 3
REF_PAIR_MIN_YELLOWS = 2
PLAYERS_PER_TEAM = 2  # per tipo di fatto
REF_STRONG = 0.08  # arbitro severo o permissivo: oltre +-8% rispetto alla lega


def _n(x: float, d: int = 1) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def _times(n: int) -> str:
    return "1 volta" if n == 1 else f"{n} volte"


def _point(topic: str, weight: str, text: str) -> dict[str, str]:
    return {"topic": topic, "weight": weight, "text": text}


def _matches_source(hist: Any) -> list[Any]:
    """Lo storico piu' lungo che c'e': quello della V5.3 (dal 2021/22, arbitri di tutti i campionati), altrimenti quello
    dal vivo (arbitri solo inglesi)."""
    v53 = getattr(hist, "v53", None)
    inner = getattr(v53, "hist", None)
    if inner is not None and getattr(inner, "matches", None):
        return inner.matches
    return list(getattr(hist, "matches", None) or [])


# --- arbitro -------------------------------------------------------------------------------------------------------------
def _season_means(matches: list[Any], division: str, before: date, stat: str = "cards") -> dict[int, tuple[float, float, int]]:
    """Per stagione del campionato: (media casa, media ospite, partite) di una statistica, prima del giorno."""
    acc: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0, 0])
    for m in matches:
        if m.division != division or m.day >= before:
            continue
        v = m.values.get(stat)
        if v is None:
            continue
        a = acc[m.season]
        a[0] += v[0]
        a[1] += v[1]
        a[2] += 1
    return {s: (a[0] / a[2], a[1] / a[2], int(a[2])) for s, a in acc.items() if a[2]}


def referee_facts(
    matches: list[Any], *, division: str, referee: str | None, day: date, home: str | None, away: str | None,
    home_label: str, away_label: str, v5_factor: float | None = None,
) -> dict[str, Any] | None:
    """Severita' dell'arbitro nel campionato (punti cartellino, rosso = 2) contro la media della lega negli stessi anni;
    quante volte ha gia' arbitrato le due squadre; casa e trasferta come curiosita'."""
    key = referee_key(referee)
    if not key:
        return None
    means = _season_means(matches, division, day)
    rows = [
        m for m in matches
        if m.division == division and m.day < day and referee_key(m.referee) == key and m.values.get("cards") is not None
        and m.season in means
    ]
    if not rows:
        return {"name": referee, "matches": 0, "points": [_point("arbitro", PESA, f"Arbitro {referee}: nessuna partita nello storico del campionato.")]}
    n = len(rows)
    tot = sum(sum(m.values["cards"]) for m in rows) / n
    exp = sum(means[m.season][0] + means[m.season][1] for m in rows) / n
    away_avg = sum(m.values["cards"][1] for m in rows) / n
    away_exp = sum(means[m.season][1] for m in rows) / n
    home_avg = sum(m.values["cards"][0] for m in rows) / n
    home_exp = sum(means[m.season][0] for m in rows) / n
    season = season_of(day)
    this = [m for m in rows if m.season == season]
    ratio = tot / exp if exp else 1.0
    out: dict[str, Any] = {
        "name": referee, "matches": n, "cards": round(tot, 2), "league_cards": round(exp, 2), "ratio": round(ratio, 3),
        "season_matches": len(this), "season_cards": round(sum(sum(m.values["cards"]) for m in this) / len(this), 2) if this else None,
        "v5_factor": round(v5_factor, 3) if v5_factor is not None else None,
        "home": {"cards": round(home_avg, 2), "league": round(home_exp, 2)},
        "away": {"cards": round(away_avg, 2), "league": round(away_exp, 2)},
    }
    if ratio >= 1 + REF_STRONG:
        tone = "tra i più severi del campionato"
    elif ratio <= 1 - REF_STRONG:
        tone = "tra i più permissivi del campionato"
    else:
        tone = "nella media del campionato"
    text = (
        f"Arbitro {referee}: {tone}, {_n(tot)} punti cartellino a partita (rosso = 2) contro {_n(exp)} della lega "
        f"negli stessi anni, su {n} partite"
    )
    if this:
        text += f"; in questa stagione {_n(out['season_cards'])} in {len(this)}"
    if v5_factor is not None:
        text += f". La V5 ne tiene già conto (fattore {'+' if v5_factor >= 1 else '−'}{abs(v5_factor - 1) * 100:.0f}%)"
    points = [_point("arbitro", PESA, text + ".")]
    with_teams = []
    for team, label in ((home, home_label), (away, away_label)):
        if not team:
            continue
        games = sorted((m for m in rows if team in (m.home, m.away)), key=lambda m: m.day, reverse=True)
        if not games:
            continue
        own = [m.values["cards"][0] if m.home == team else m.values["cards"][1] for m in games]
        last = games[0]
        with_teams.append({"team": label, "games": len(games), "cards_avg": round(sum(own) / len(own), 2),
                           "last": {"d": last.day.isoformat(), "match": f"{last.home} - {last.away}", "cards": own[0]}})
        points.append(_point(
            "arbitro", RACCONTO,
            f"Ha già arbitrato {label} {_times(len(games))}: {_n(sum(own) / len(own))} punti cartellino a partita per "
            f"{label}; l'ultima {last.home} - {last.away} del {last.day.strftime('%d/%m/%Y')}, {own[0]:g}.",
        ))
    out["with_teams"] = with_teams
    rel = RELIABILITY["arbitro_casa_trasferta"]["value"]
    if n >= 10 and away_exp and abs(away_avg / away_exp - home_avg / max(home_exp, 0.01)) >= 0.10:
        harder = "agli ospiti" if away_avg / away_exp > home_avg / max(home_exp, 0.01) else "alla squadra di casa"
        points.append(_point(
            "arbitro", RACCONTO,
            f"Con lui i cartellini vanno più spesso {harder} (ospiti {_n(away_avg)} contro {_n(away_exp)} della lega, casa "
            f"{_n(home_avg)} contro {_n(home_exp)}): non pesa, fra due metà della storia di un arbitro si ripete solo "
            f"{_n(rel, 2)} su 1.",
        ))
    out["points"] = points
    return out


def referee_matches_db(db: Session, league: str, referee: str | None, before: date) -> list[Any]:
    """Partite finite del campionato nelle stagioni in cui l'arbitro ha diretto (dal 2021/22): quelle del Lab con i
    cartellini, con l'arbitro preso dalle partite V4 come fa la V5.3, piu' le partite V4 con le statistiche che il Lab
    non ha ancora. Serve perche' lo storico lungo della V5.3 dal vivo non tiene l'elenco delle partite (memoria).
    Cartellini = gialli + 2 x rossi."""
    from sqlalchemy import text

    from app.models.cecchino_v4 import CecchinoV4Fixture as Fx
    from app.services.cecchino_v4.selection.settlement import cards_points
    from app.services.cecchino_v5.model import HistMatch

    key = referee_key(referee)
    if not key:
        return []
    finished = Fx.status.in_(("FT", "AET", "PEN"))
    v4 = db.execute(
        select(Fx.season_label, Fx.match_date, Fx.home_team, Fx.away_team, Fx.home_team_history, Fx.away_team_history,
               Fx.referee, Fx.stats_json, Fx.ft_home, Fx.ft_away)
        .where(Fx.league_code == league, finished, Fx.match_date < before, Fx.match_date >= date(2021, 7, 1),
               Fx.referee.ilike(f"%{key.split()[-1]}%"))
    ).all()
    mine = [r for r in v4 if referee_key(r.referee) == key]
    if not mine:
        return []
    seasons = sorted({season_of(r.match_date) for r in mine})
    refs = {(r.match_date, r.home_team_history or r.home_team, r.away_team_history or r.away_team): r.referee for r in mine}
    out: list[Any] = []
    seen: set[tuple[date, str, str]] = set()
    for r in db.execute(text(
        """
        SELECT match_date, home_team, away_team, referee, home_yellow_cards, away_yellow_cards, home_red_cards,
               away_red_cards, ft_home_goals, ft_away_goals
        FROM cecchino_lab_matches
        WHERE division_code = :league AND match_date >= :start AND match_date < :before
        """
    ), {"league": league, "start": date(seasons[0], 7, 1), "before": before}).all():
        day = r.match_date if isinstance(r.match_date, date) else date.fromisoformat(str(r.match_date)[:10])
        if season_of(day) not in seasons or r.home_yellow_cards is None or r.away_yellow_cards is None:
            continue
        k = (day, str(r.home_team), str(r.away_team))
        seen.add(k)
        cards = (float(r.home_yellow_cards) + 2 * float(r.home_red_cards or 0), float(r.away_yellow_cards) + 2 * float(r.away_red_cards or 0))
        goals = (float(r.ft_home_goals), float(r.ft_away_goals)) if r.ft_home_goals is not None and r.ft_away_goals is not None else None
        out.append(HistMatch(division=league, season=season_of(day), day=day, home=k[1], away=k[2],
                             referee=r.referee or refs.get(k), values={"cards": cards}, goals=goals))
    # partite che il Lab non ha ancora (si aggiorna a mano): quelle V4 con le statistiche
    for r in db.execute(
        select(Fx.match_date, Fx.home_team, Fx.away_team, Fx.home_team_history, Fx.away_team_history, Fx.referee,
               Fx.stats_json, Fx.ft_home, Fx.ft_away)
        .where(Fx.league_code == league, finished, Fx.match_date < before, Fx.match_date >= date(seasons[0], 7, 1),
               Fx.stats_json.is_not(None))
    ).all():
        k = (r.match_date, r.home_team_history or r.home_team, r.away_team_history or r.away_team)
        if k in seen or season_of(r.match_date) not in seasons:
            continue
        st = r.stats_json if isinstance(r.stats_json, dict) else {}
        h, a = st.get("home"), st.get("away")
        ch = cards_points(h) if isinstance(h, dict) else None
        ca = cards_points(a) if isinstance(a, dict) else None
        if ch is None or ca is None:
            continue
        goals = (float(r.ft_home), float(r.ft_away)) if r.ft_home is not None and r.ft_away is not None else None
        out.append(HistMatch(division=league, season=season_of(r.match_date), day=r.match_date, home=k[1], away=k[2],
                             referee=r.referee, values={"cards": (float(ch), float(ca))}, goals=goals))
    return out


# --- squadre -------------------------------------------------------------------------------------------------------------
@dataclass
class _Team:
    games: int = 0
    stats: dict[str, list[float]] = field(default_factory=lambda: defaultdict(lambda: [0.0, 0.0]))  # stat -> [fatti, subiti]
    points: int = 0
    gf: float = 0.0
    ga: float = 0.0
    played_goals: int = 0
    results: list[tuple[date, str, float, float, str]] = field(default_factory=list)  # (giorno, esito, gf, ga, avversario)


def _season_table(matches: list[Any], division: str, season: int, before: date) -> dict[str, _Team]:
    teams: dict[str, _Team] = defaultdict(_Team)
    for m in matches:
        if m.division != division or m.season != season or m.day >= before:
            continue
        for team, mine, opp in ((m.home, 0, m.away), (m.away, 1, m.home)):
            t = teams[team]
            t.games += 1
            for stat, v in m.values.items():
                t.stats[stat][0] += v[mine]
                t.stats[stat][1] += v[1 - mine]
            if m.goals is not None:
                gf, ga = m.goals[mine], m.goals[1 - mine]
                t.gf += gf
                t.ga += ga
                t.played_goals += 1
                res = "V" if gf > ga else "P" if gf < ga else "N"
                t.points += 3 if res == "V" else 1 if res == "N" else 0
                t.results.append((m.day, res, gf, ga, opp))
    return teams


def _rank(teams: dict[str, _Team]) -> list[str]:
    return sorted(teams, key=lambda t: (-teams[t].points, -(teams[t].gf - teams[t].ga), -teams[t].gf, t))


def team_facts(matches: list[Any], *, division: str, day: date, team: str | None, label: str) -> dict[str, Any] | None:
    """Stagione della squadra nel campionato: disciplina (con il posto fra le piu' corrette), tiri, tiri in porta,
    angoli a partita, classifica e ultime cinque."""
    if not team:
        return None
    season = season_of(day)
    table = _season_table(matches, division, season, day)
    t = table.get(team)
    if t is None or t.games < TEAM_MIN_GAMES:
        return None
    per = {s: (v[0] / t.games, v[1] / t.games) for s, v in t.stats.items()}
    league = {
        s: sum(x.stats[s][0] for x in table.values()) / max(1, sum(x.games for x in table.values() if s in x.stats))
        for s in ("cards", "sot", "corners", "shots") if any(s in x.stats for x in table.values())
    }
    points: list[dict[str, str]] = []
    out: dict[str, Any] = {"team": label, "games": t.games, "per_game": {s: [round(a, 2), round(b, 2)] for s, (a, b) in per.items()}}
    if "cards" in per:
        eligible = [x for x in table if table[x].games >= TEAM_MIN_GAMES and "cards" in table[x].stats]
        order = sorted(eligible, key=lambda x: table[x].stats["cards"][0] / table[x].games)
        pos = order.index(team) + 1 if team in order else None
        total_cards = t.stats["cards"][0]
        often = sum(1 for m in matches if m.division == division and m.season == season and m.day < day and team in (m.home, m.away)
                    and m.values.get("cards") is not None and (m.values["cards"][0] if m.home == team else m.values["cards"][1]) >= 3)
        rank_txt = ""
        if pos is not None and len(order) >= 6:
            if pos <= len(order) // 3:
                rank_txt = f", {pos}ª più corretta su {len(order)}"
            elif pos > len(order) - len(order) // 3:
                rank_txt = f", {len(order) - pos + 1}ª più fallosa su {len(order)}"
        points.append(_point(
            "squadra", PESA,
            f"{label}: {_n(per['cards'][0])} punti cartellino a partita in stagione (lega {_n(league.get('cards', 0))}{rank_txt}); "
            f"3 o più in {often} partite su {t.games}.",
        ))
        out["cards_rank"] = {"pos": pos, "of": len(order), "three_plus": often, "total": total_cards}
    bits = []
    for stat, name in (("shots", "tiri"), ("sot", "tiri in porta"), ("corners", "angoli")):
        if stat in per:
            bits.append(f"{_n(per[stat][0])} {name} fatti e {_n(per[stat][1])} concessi")
    if bits:
        points.append(_point("squadra", PESA, f"{label}, a partita in stagione: " + "; ".join(bits) + "."))
    if t.played_goals:
        ranked = _rank({k: v for k, v in table.items() if v.played_goals})
        pos = ranked.index(team) + 1
        last = sorted(t.results, key=lambda r: r[0], reverse=True)[:FORM_GAMES]
        w, d, l_ = (sum(1 for r in last if r[1] == x) for x in ("V", "N", "P"))
        gf, ga = sum(r[2] for r in last), sum(r[3] for r in last)
        seq = " ".join(r[1] for r in reversed(last))
        out["table"] = {"pos": pos, "of": len(ranked), "points": t.points, "form": seq, "goals_last": [gf, ga]}
        points.append(_point(
            "squadra", RACCONTO,
            f"{label}: {pos}ª in classifica con {t.points} punti; ultime {len(last)}: {seq} ({w} vittorie, {d} pari, "
            f"{l_} sconfitte, gol {gf:g}-{ga:g}). La forma di cinque partite si legge già nei numeri della V5.",
        ))
    out["points"] = points
    return out


# --- precedenti ----------------------------------------------------------------------------------------------------------
def h2h_facts(matches: list[Any], *, day: date, home: str | None, away: str | None, home_label: str, away_label: str) -> dict[str, Any] | None:
    if not home or not away:
        return None
    games = sorted(
        (m for m in matches if m.day < day and {m.home, m.away} == {home, away}), key=lambda m: m.day, reverse=True
    )[:H2H_LIMIT]
    if not games:
        return None
    rows = []
    for m in games:
        row: dict[str, Any] = {"d": m.day.isoformat(), "match": f"{m.home} - {m.away}"}
        if m.goals is not None:
            row["goals"] = f"{m.goals[0]:g}-{m.goals[1]:g}"
        for stat in ("sot", "corners", "cards"):
            v = m.values.get(stat)
            if v is not None:
                row[stat] = f"{v[0]:g}-{v[1]:g}"
        rows.append(row)
    points = []
    for team, label in ((home, home_label), (away, away_label)):
        own = [(m.values["cards"][0] if m.home == team else m.values["cards"][1]) for m in games if m.values.get("cards") is not None]
        if len(own) >= 3:
            points.append(_point(
                "precedenti", RACCONTO,
                f"Negli ultimi {len(own)} {home_label}-{away_label}, {label} ha preso al massimo {max(own):g} punti cartellino "
                f"(media {_n(sum(own) / len(own))}).",
            ))
    goals = [m.goals for m in games if m.goals is not None]
    if len(goals) >= 3:
        over = sum(1 for g in goals if g[0] + g[1] > 2.5)
        points.append(_point("precedenti", RACCONTO, f"Gol: più di 2,5 in {over} degli ultimi {len(goals)} precedenti."))
    if points:
        points.append(_point("precedenti", RACCONTO, "I precedenti raccontano, ma non spostano la stima: contano le squadre di quest'anno."))
    return {"games": rows, "points": points}


# --- giocatori -----------------------------------------------------------------------------------------------------------
@dataclass
class _Player:
    pid: int
    name: str
    team: str
    apps: list[tuple[date, int, bool, int, int, int, int]] = field(default_factory=list)  # (giorno, min, tit, gialli, rossi, tiri porta, fixture)
    goals: dict[int, int] = field(default_factory=dict)  # fixture -> gol

    @property
    def n(self) -> int:
        return len(self.apps)


def lineup_with_ids(db: Session, f: Any) -> dict[str, Any] | None:
    """Titolari con l'id API: ufficiali se ci sono (come la scheda), altrimenti l'ultima probabile SportAPI."""
    from app.services.cecchino_v4.live.normalize import LINEUPS_OFFICIAL
    from app.services.cecchino_v4.live.probable_lineups import latest_probable

    if getattr(f, "lineups_status", None) == LINEUPS_OFFICIAL and isinstance(f.lineups_json, dict):
        return {"source": "ufficiale", **{s: {"starters": (f.lineups_json.get(s) or {}).get("starters") or []} for s in ("home", "away")}}
    prob = latest_probable(db, int(f.id))
    plu = (prob.lineups_json if prob is not None else None) or {}
    if not plu:
        return None
    return {"source": "probabile", **{s: {"starters": (plu.get(s) or {}).get("starters") or []} for s in ("home", "away")}}


def starters_of(lineup: dict[str, Any] | None, home_label: str, away_label: str) -> list[tuple[int, str, str]]:
    """(id API, nome, squadra) dei titolari: ufficiali se ci sono, altrimenti la probabile."""
    if not isinstance(lineup, dict):
        return []
    out = []
    for side, label in (("home", home_label), ("away", away_label)):
        for p in (lineup.get(side) or {}).get("starters") or []:
            if isinstance(p, dict) and p.get("id") is not None:
                out.append((int(p["id"]), str(p.get("name") or p["id"]), label))
    return out


def _load_players(db: Session, starters: list[tuple[int, str, str]], season_start: date, before: date) -> dict[int, _Player]:
    from app.models.cecchino_v4 import CecchinoV4Fixture as Fx, CecchinoV4PlayerMinutes as PM

    players = {pid: _Player(pid, name, team) for pid, name, team in starters}
    if not players:
        return players
    rows = db.execute(
        select(PM.player_api_id, Fx.id, Fx.match_date, PM.minutes, PM.started, PM.yellow, PM.red, PM.shots_on)
        .join(Fx, Fx.id == PM.fixture_id)
        .where(PM.player_api_id.in_(list(players)), PM.minutes > 0, Fx.match_date >= season_start, Fx.match_date < before)
        .order_by(Fx.match_date.desc())
    ).all()
    fixture_ids: set[int] = set()
    for pid, fid, day, minutes, started, yellow, red, sot in rows:
        players[int(pid)].apps.append((day, int(minutes or 0), bool(started), int(yellow or 0), int(red or 0), int(sot or 0), int(fid)))
        fixture_ids.add(int(fid))
    if fixture_ids:
        for fid, events in db.execute(select(Fx.id, Fx.events_json).where(Fx.id.in_(sorted(fixture_ids)))).all():
            for e in events or []:
                if not isinstance(e, dict) or e.get("type") != "goal" or "own" in str(e.get("detail") or "").lower():
                    continue
                pid = e.get("player_id")
                if pid is not None and int(pid) in players:
                    players[int(pid)].goals[int(fid)] = players[int(pid)].goals.get(int(fid), 0) + 1
    return players


def _ref_pairs(db: Session, ids: list[int], referee: str | None, before: date) -> dict[int, tuple[int, int]]:
    """Giocatore -> (partite con questo arbitro, gialli presi da lui), tutte le stagioni."""
    from app.models.cecchino_v4 import CecchinoV4Fixture as Fx, CecchinoV4PlayerMinutes as PM

    key = referee_key(referee)
    if not key or not ids:
        return {}
    surname = key.split()[-1]
    out: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    for pid, ref, yellow in db.execute(
        select(PM.player_api_id, Fx.referee, PM.yellow)
        .join(Fx, Fx.id == PM.fixture_id)
        .where(PM.player_api_id.in_(ids), PM.minutes > 0, Fx.match_date < before, Fx.referee.ilike(f"%{surname}%"))
    ).all():
        if referee_key(ref) != key:
            continue
        out[int(pid)][0] += 1
        out[int(pid)][1] += 1 if (yellow or 0) > 0 else 0
    return {pid: (v[0], v[1]) for pid, v in out.items()}


def player_points(players: dict[int, _Player], pairs: dict[int, tuple[int, int]], referee: str | None) -> list[dict[str, Any]]:
    """I giocatori da guardare: chi viene ammonito spesso, chi tira in porta con regolarita', chi segna di fila; e, come
    curiosita', chi questo arbitro ha gia' ammonito piu' volte."""
    out: list[dict[str, Any]] = []
    by_team: dict[str, list[_Player]] = defaultdict(list)
    for p in players.values():
        by_team[p.team].append(p)
    for team, plist in by_team.items():
        booked = []
        for p in plist:
            if p.n < PLAYER_MIN_APPS:
                continue
            games_booked = sum(1 for a in p.apps if a[3] > 0 or a[4] > 0)
            rate = games_booked / p.n
            if rate >= BOOKED_RATE:
                booked.append((rate, p, games_booked))
        for rate, p, games_booked in sorted(booked, key=lambda x: -x[0])[:PLAYERS_PER_TEAM]:
            out.append({**_point("giocatore", PESA, f"{p.name} ({team}): ammonito in {games_booked} partite su {p.n} in stagione ({_pct(rate)})."),
                        "player": p.name, "kind": "ammonizioni", "rate": round(rate, 3)})
        shooters = []
        for p in plist:
            long_games = [a for a in p.apps if a[1] >= SOT_MIN_MINUTES]
            if len(long_games) < PLAYER_MIN_APPS:
                continue
            per = sum(a[5] for a in long_games) / len(long_games)
            last = long_games[:FORM_GAMES]
            streak = sum(1 for a in last if a[5] >= 1)
            if per >= SOT_PER_GAME or streak == len(last) == FORM_GAMES:
                shooters.append((per, p, streak, len(last)))
        for per, p, streak, k in sorted(shooters, key=lambda x: -x[0])[:PLAYERS_PER_TEAM]:
            out.append({**_point("giocatore", PESA, f"{p.name} ({team}): {_n(per)} tiri in porta a partita in stagione; almeno uno in {streak} delle ultime {k}."),
                        "player": p.name, "kind": "tiri_porta", "per_game": round(per, 2)})
        for p in plist:
            last = p.apps[:FORM_GAMES]
            scored = sum(1 for a in last if p.goals.get(a[6]))
            if len(last) >= GOAL_STREAK and scored >= GOAL_STREAK:
                out.append({**_point("giocatore", RACCONTO, f"{p.name} ({team}) ha segnato in {scored} delle ultime {len(last)} partite."),
                            "player": p.name, "kind": "gol"})
    rel = RELIABILITY["giocatore_contro_arbitro"]["value"]
    for pid, (games, yellows) in sorted(pairs.items(), key=lambda kv: -kv[1][1]):
        p = players.get(pid)
        if p is None or games < REF_PAIR_MIN_GAMES or yellows < REF_PAIR_MIN_YELLOWS:
            continue
        usual = sum(1 for a in p.apps if a[3] > 0) / p.n if p.n else None
        usual_txt = f" (in stagione {_pct(usual)})" if usual is not None and p.n >= PLAYER_MIN_APPS else ""
        out.append({**_point(
            "giocatore", RACCONTO,
            f"{referee} ha ammonito {p.name} {_times(yellows)} in {games} partite{usual_txt}: non pesa, fra due metà della "
            f"storia della stessa coppia giocatore-arbitro si ripete {_n(rel, 2)} su 1.",
        ), "player": p.name, "kind": "contro_arbitro"})
    return out


# --- tutto insieme -------------------------------------------------------------------------------------------------------
def build_facts(db: Session, hist: Any, f: Any, lineup: dict[str, Any] | None = None) -> dict[str, Any]:
    """I fatti della partita, con il peso di ognuno. `lineup`: il blocco formazioni con gli id dei titolari (probabile o
    ufficiale); senza, niente giocatori."""
    from app.services.cecchino_v5.playable import team_breakdown

    matches = _matches_source(hist)
    home, away = f.home_team_history, f.away_team_history
    home_label, away_label = f.home_team, f.away_team
    factor = None
    if hist is not None and home and away and f.referee:
        try:
            b = team_breakdown(hist, "cards", division=f.league_code, day=f.match_date, home=home, away=away, referee=f.referee)
            factor = b.referee_factor if b is not None else None
        except Exception:  # noqa: BLE001 - il fattore e' solo informazione in piu'
            logger.warning("lettura: fattore arbitro non calcolato per %s", f.id, exc_info=True)
    ref_source = matches
    if f.referee:
        try:
            with db.begin_nested():
                from_db = referee_matches_db(db, f.league_code, f.referee, f.match_date)
            if any(referee_key(m.referee) == referee_key(f.referee) for m in from_db):
                ref_source = from_db
        except Exception:  # noqa: BLE001 - resta lo storico dal vivo
            logger.warning("lettura: arbitro dal database non letto per %s", f.id, exc_info=True)
    ref = referee_facts(ref_source, division=f.league_code, referee=f.referee, day=f.match_date, home=home, away=away,
                        home_label=home_label, away_label=away_label, v5_factor=factor) if f.referee else None
    teams = {
        "home": team_facts(matches, division=f.league_code, day=f.match_date, team=home, label=home_label),
        "away": team_facts(matches, division=f.league_code, day=f.match_date, team=away, label=away_label),
    }
    h2h = h2h_facts(matches, day=f.match_date, home=home, away=away, home_label=home_label, away_label=away_label)
    if lineup is None:
        lineup = lineup_with_ids(db, f)
    starters = starters_of(lineup, home_label, away_label)
    players: list[dict[str, Any]] = []
    if starters:
        season_start = date(season_of(f.match_date), 7, 1)
        loaded = _load_players(db, starters, season_start, f.match_date)
        pairs = _ref_pairs(db, [pid for pid, _, _ in starters], f.referee, f.match_date)
        players = player_points(loaded, pairs, f.referee)
    points: list[dict[str, Any]] = []
    if ref:
        points += ref["points"]
    for side in ("home", "away"):
        if teams[side]:
            points += teams[side]["points"]
    points += players
    if h2h:
        points += h2h["points"]
    if not f.referee:
        points.insert(0, _point("arbitro", PESA, "Arbitro non ancora noto: per i cartellini manca un pezzo."))
    order = {PESA: 0, RACCONTO: 1}
    points.sort(key=lambda p: order.get(p["weight"], 2))  # prima quello che pesa, l'ordine per tema resta
    return {
        "referee": {k: v for k, v in (ref or {}).items() if k != "points"} or None,
        "teams": {s: ({k: v for k, v in t.items() if k != "points"} if t else None) for s, t in teams.items()},
        "h2h": (h2h or {}).get("games") or [],
        "lineup_source": (lineup or {}).get("source") if isinstance(lineup, dict) else None,
        "points": points,
        "reliability": RELIABILITY,
    }


def safe_facts(db: Session, hist: Any, f: Any, lineup: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Come build_facts, ma un errore non rompe la scheda: niente fatti e una riga nel log."""
    try:
        with db.begin_nested():
            return build_facts(db, hist, f, lineup)
    except Exception:  # noqa: BLE001
        logger.exception("lettura: fatti non calcolati per la partita %s", getattr(f, "id", None))
        return None
