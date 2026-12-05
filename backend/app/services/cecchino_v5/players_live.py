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


def settle_player(row: Any | None) -> str | None:
    """Esito dalla riga del giocatore: nulla se non ha giocato (rimborso), vinta con almeno 1 tiro."""
    from app.services.cecchino_v4.selection.settlement import LOST, VOID, WON

    if row is None or not (row.minutes or 0):
        return VOID
    return WON if (row.shots_total or 0) >= PLAYER_AT_LEAST else LOST
