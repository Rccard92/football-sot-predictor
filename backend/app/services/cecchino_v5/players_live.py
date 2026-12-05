"""Giocatori dal vivo: almeno 1 tiro del titolare (esame C2 passato, docs/v5/esami/C2_GIOCATORI_RISULTATO.md).

Con la formazione ufficiale, per ogni titolare (non portiere) con almeno 450 minuti in stagione:
lambda = ritmo tiri per 90 (ristretto verso il ruolo) * minuti attesi da titolare / 90 * difesa dell'avversaria (V5),
probabilita' = 1 - exp(-lambda). Si mostrano e si sigillano quelli con probabilita' >= 60%, al massimo PLAYER_MAX per
partita, con la quota minima 1,05 / probabilita' da cercare sul proprio bookmaker. Nessuna quota entra nel calcolo.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from app.services.cecchino_v5.player_exam import MIN_PRIOR_MINUTES, PlayerModel, poisson_at_least

PLAYER_KEY_PREFIX = "prob_gioc_"  # prob_gioc_1 ... prob_gioc_8: una giocata per giocatore (vincolo giorno-specialista-partita)
PLAYER_GROUP_KEY = "prob_gioc"
PLAYER_MAX = 8
PLAYER_MIN_P = 0.60
PLAYER_EDGE = 1.05
PLAYER_STAT, PLAYER_AT_LEAST = "shots", 1
PLAYER_LABEL = "Giocatori: almeno 1 tiro (senza quota, profitto alla quota minima)"


def player_market_key(player_api_id: int) -> str:
    return f"PLAYER:{PLAYER_STAT}:{PLAYER_AT_LEAST}:{int(player_api_id)}"


def parse_player_key(key: str) -> tuple[str, int, int] | None:
    parts = (key or "").split(":")
    if len(parts) != 4 or parts[0] != "PLAYER":
        return None
    try:
        return parts[1], int(parts[2]), int(parts[3])
    except ValueError:
        return None


def load_player_model(db: Any) -> PlayerModel:
    from app.services.cecchino_v5.lineup_exam import _load

    fixtures, rows = _load(db)
    return PlayerModel(rows, fixtures)


def _def_opp(hist: Any, opp: str | None, day: date) -> float:
    dyn = (getattr(hist, "dynamic", None) or {}).get(PLAYER_STAT)
    if dyn is None or not opp:
        return 1.0
    return float(dyn.strength(opp, day)[1])


def player_lines(model: PlayerModel, hist: Any, f: Any) -> list[dict[str, Any]]:
    """Titolari con probabilita' di almeno 1 tiro >= 60%, dal piu' probabile; vuoto senza formazione ufficiale."""
    lu = f.lineups_json if isinstance(f.lineups_json, dict) else {}
    day = f.match_date
    out: list[dict[str, Any]] = []
    for side, team, opp in (("home", f.home_team, f.away_team_history), ("away", f.away_team, f.home_team_history)):
        starters = ((lu.get(side) or {}).get("starters")) or []
        if len(starters) < 11:
            return []
        d_opp = _def_opp(hist, opp, day)
        for st in starters:
            try:
                pid = int(st.get("id"))
            except (TypeError, ValueError, AttributeError):
                continue
            pos = str(st.get("pos") or "M")[:1].upper()
            if pos == "G" or model.prior_minutes(pid, day) < MIN_PRIOR_MINUTES:
                continue
            p = poisson_at_least(model.lam(pid, pos, f.league_code, day, PLAYER_STAT) * d_opp, PLAYER_AT_LEAST)
            if p < PLAYER_MIN_P:
                continue
            out.append(
                {
                    "player_api_id": pid,
                    "name": str(st.get("name") or pid),
                    "team": team,
                    "side": side,
                    "market_key": player_market_key(pid),
                    "label": f"{st.get('name') or pid} almeno 1 tiro",
                    "probability": round(p, 4),
                    "min_quota": round(PLAYER_EDGE / p, 2),
                }
            )
    out.sort(key=lambda x: x["probability"], reverse=True)
    return out[:PLAYER_MAX]


def settle_player(row: Any | None, stat: str = PLAYER_STAT, k: int = PLAYER_AT_LEAST) -> str | None:
    """Esito dalla riga del giocatore: nulla se non ha giocato (rimborso), vinta con almeno k tiri (o tiri in porta)."""
    from app.services.cecchino_v4.selection.settlement import LOST, VOID, WON

    if row is None or not (row.minutes or 0):
        return VOID
    value = (row.shots_on if stat == "sot" else row.shots_total) or 0
    return WON if value >= k else LOST


# --- motore giocatori M1 (esame passato il 05/12/2026, docs/v5/esami/M1_MOTORE_GIOCATORI_RISULTATO.md) -------------
# Sostituisce C2 dal 05/12 sera. Quota del giocatore sui tiri della squadra x tiri attesi V5 x minuti attesi, meta'
# della parte dei titolari assenti ridistribuita sugli altri (beta 0,5). Poisson per i tiri, binomiale negativa r=4 per
# i tiri in porta. Si sigilla con la quota Bet365 quando c'e' (profitto vero), altrimenti con la quota minima.
M1_BETA = 0.5
M1_MARKETS: dict[str, dict[str, Any]] = {
    "shots": {"prefix": "prob_m1tiri_", "group": "prob_m1tiri", "k": 1, "r": None, "max": 8, "what": "almeno 1 tiro",
              "label": "Giocatori: almeno 1 tiro (motore M1, quota Bet365 quando c'e')"},
    "sot": {"prefix": "prob_m1porta_", "group": "prob_m1porta", "k": 1, "r": 4.0, "max": 4, "what": "almeno 1 tiro in porta",
            "label": "Giocatori: almeno 1 tiro in porta (motore M1, senza quota Bet365)"},
}
PLAYER_PREFIXES = (PLAYER_KEY_PREFIX,) + tuple(m["prefix"] for m in M1_MARKETS.values())
BET365_ID = 8


def m1_market_key(stat: str, player_api_id: int) -> str:
    return f"PLAYER:{stat}:{M1_MARKETS[stat]['k']}:{int(player_api_id)}"


def load_engine(db: Any) -> tuple[PlayerModel, Any]:
    from app.services.cecchino_v5.lineup_exam import _load
    from app.services.cecchino_v5.player_engine import ShareModel

    fixtures, rows = _load(db)
    return PlayerModel(rows, fixtures), ShareModel(rows, fixtures)


def bet365_player_odds(db: Any, fixture_id: int) -> tuple[dict[tuple[str, float, int], float], Any]:
    """Ultime quote giocatore Bet365 della partita: {(mercato, linea, id giocatore): quota} e quando sono state prese."""
    from sqlalchemy import select

    from app.models.cecchino_v4 import CecchinoV4PlayerOdds

    row = db.execute(
        select(CecchinoV4PlayerOdds)
        .where(CecchinoV4PlayerOdds.fixture_id == fixture_id, CecchinoV4PlayerOdds.bookmaker_id == BET365_ID)
        .order_by(CecchinoV4PlayerOdds.taken_at.desc())
        .limit(1)
    ).scalars().first()
    if row is None:
        return {}, None
    out: dict[tuple[str, float, int], float] = {}
    for line in row.lines_json or []:
        pid, ln, odd = line.get("player_api_id"), line.get("line"), line.get("odd")
        if pid is None or ln is None or odd is None or line.get("direction") != "over":
            continue
        out.setdefault((str(line.get("market")), float(ln), int(pid)), float(odd))
    return out, row.taken_at


def engine_lines(model: PlayerModel, share: Any, f: Any, expect: Any) -> list[dict[str, Any]]:
    """Linee M1 dalla formazione ufficiale: per ogni mercato i titolari con probabilita' >= 60%, al massimo `max`.

    `expect(stat, side)` = tiri (o tiri in porta) attesi della squadra dalla V5; vuoto senza formazione completa."""
    from app.services.cecchino_v5.player_engine import prob_at_least

    lu = f.lineups_json if isinstance(f.lineups_json, dict) else {}
    day = f.match_date
    sides = []
    for side, team_id, team in (("home", f.home_team_api_id, f.home_team), ("away", f.away_team_api_id, f.away_team)):
        starters = []
        for st in ((lu.get(side) or {}).get("starters")) or []:
            try:
                starters.append((int(st.get("id")), str(st.get("pos") or "M")[:1].upper(), str(st.get("name") or st.get("id"))))
            except (TypeError, ValueError, AttributeError):
                continue
        if len(starters) < 11:
            return []
        sides.append((side, int(team_id), team, starters))
    out: list[dict[str, Any]] = []
    for stat, spec in M1_MARKETS.items():
        lines = []
        for side, team_id, team, starters in sides:
            e_team = expect(stat, side)
            ratio = share.ratio_for([(p, pos) for p, pos, _ in starters], team_id, f.league_code, day, stat, model)
            if e_team is None or ratio is None:
                continue
            for pid, pos, name in starters:
                if pos == "G" or model.prior_minutes(pid, day) < MIN_PRIOR_MINUTES:
                    continue
                lam = share.share(pid, pos, f.league_code, day, stat) * e_team * model.expected_minutes(pid, day) / 90.0
                p = prob_at_least(lam * ratio**M1_BETA, spec["k"], spec["r"])
                if p < PLAYER_MIN_P:
                    continue
                lines.append({
                    "stat": stat, "player_api_id": pid, "name": name, "team": team, "side": side,
                    "market_key": m1_market_key(stat, pid), "label": f"{name} {spec['what']}",
                    "probability": round(p, 4), "min_quota": round(PLAYER_EDGE / p, 2), "expected": round(lam * ratio**M1_BETA, 3),
                })
        lines.sort(key=lambda x: x["probability"], reverse=True)
        out.extend(lines[: spec["max"]])
    return out
