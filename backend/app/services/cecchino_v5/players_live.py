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


def settle_player(row: Any | None, stat: str = PLAYER_STAT, k: int = PLAYER_AT_LEAST, fixture: Any | None = None) -> str | None:
    """Esito dalla riga del giocatore: nulla se non ha giocato (rimborso), vinta con almeno k tiri, tiri in porta,
    falli commessi o parate (parate = statistica della sua squadra; senza statistiche di squadra resta aperta)."""
    from app.services.cecchino_v4.selection.settlement import LOST, VOID, WON

    if row is None or not (row.minutes or 0):
        return VOID
    if stat == "saves":
        stats = getattr(fixture, "stats_json", None) or {}
        if isinstance(stats, str):
            import json

            stats = json.loads(stats)
        side = "home" if fixture is not None and int(row.team_api_id) == int(fixture.home_team_api_id) else "away"
        try:
            value = float((stats.get(side) or {}).get("saves"))
        except (TypeError, ValueError, AttributeError):
            return None
    elif stat == "fouls":
        value = row.fouls_committed or 0
    else:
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


def load_engine(db: Any) -> Any:
    """Tutto il motore giocatori dal vivo: minuti attesi, quote sui tiri (M1), falli (F1), parate (P1)."""
    from types import SimpleNamespace

    from app.services.cecchino_v5.player_engine import ShareModel
    from app.services.cecchino_v5.player_markets import FoulShare, SaveRatio, TeamStat, load_data

    fixtures, rows = load_data(db)
    return SimpleNamespace(
        model=PlayerModel(rows, fixtures), share=ShareModel(rows, fixtures), fouls_share=FoulShare(rows, fixtures),
        fouls_idx=TeamStat(fixtures, "fouls"), save_ratio=SaveRatio(fixtures),
    )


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
                    "group": spec["group"], "k": spec["k"],
                    "stat": stat, "player_api_id": pid, "name": name, "team": team, "side": side,
                    "market_key": m1_market_key(stat, pid), "label": f"{name} {spec['what']}",
                    "probability": round(p, 4), "min_quota": round(PLAYER_EDGE / p, 2), "expected": round(lam * ratio**M1_BETA, 3),
                })
        lines.sort(key=lambda x: x["probability"], reverse=True)
        out.extend(lines[: spec["max"]])
    return out


# --- M1b scala tiri, F1 falli, P1 parate (esami del 05/12/2026, docs/v5/esami/M1B_F1_P1_RISULTATO.md) ---------------
EXTRA_MARKETS: dict[str, dict[str, Any]] = {
    "prob_m1b": {"prefix": "prob_m1b_", "max": 6, "label": "Giocatori: scala tiri 2+…5+ (M1b, taratura in prova, quota Bet365 quando c'e')"},
    "prob_f1falli": {"prefix": "prob_f1falli_", "max": 4, "label": "Giocatori: almeno 1 fallo commesso (F1, quota Bet365 quando c'e')"},
    "prob_p1parate": {"prefix": "prob_p1parate_", "max": 2, "label": "Portieri: parate (P1, quota Bet365 quando c'e')"},
}
LADDER_SHOW = 0.35  # gradini della scala mostrati
LADDER_SEAL = 0.50  # gradino sigillato: il piu' alto con almeno questa probabilita'
F1_TEAM_K, F1_DELTA, F1_R = 5.0, 1.0, 8.0  # scelti sulla prima meta' (esame F1)
P1_LINES = ((3, 8.0), (2, 8.0))  # parate almeno 3 e almeno 2 (passati), dispersione scelta
WHAT = {"shots": "tiri", "sot": "tiri in porta", "fouls": "falli", "saves": "parate"}
WHAT_ONE = {"shots": "tiro", "sot": "tiro in porta", "fouls": "fallo", "saves": "parata"}
ALL_PREFIXES = PLAYER_PREFIXES + tuple(m["prefix"] for m in EXTRA_MARKETS.values())
ALL_GROUPS: dict[str, dict[str, Any]] = {**{m["group"]: m for m in M1_MARKETS.values()}, **EXTRA_MARKETS}


def _lineup(f: Any) -> list[tuple[str, int, str, list[tuple[int, str, str]]]] | None:
    lu = f.lineups_json if isinstance(f.lineups_json, dict) else {}
    sides = []
    for side, team_id, team in (("home", f.home_team_api_id, f.home_team), ("away", f.away_team_api_id, f.away_team)):
        starters = []
        for st in ((lu.get(side) or {}).get("starters")) or []:
            try:
                starters.append((int(st.get("id")), str(st.get("pos") or "M")[:1].upper(), str(st.get("name") or st.get("id"))))
            except (TypeError, ValueError, AttributeError):
                continue
        if len(starters) < 11:
            return None
        sides.append((side, int(team_id), team, starters))
    return sides


def _line(group: str, stat: str, k: int, pid: int, name: str, team: str, side: str, p: float, lam: float, **extra: Any) -> dict[str, Any]:
    return {"group": group, "k": k, "stat": stat, "player_api_id": pid, "name": name, "team": team, "side": side,
            "market_key": f"PLAYER:{stat}:{k}:{pid}", "label": f"{name} almeno {k} {(WHAT_ONE if k == 1 else WHAT)[stat]}", "what": f"almeno {k} {(WHAT_ONE if k == 1 else WHAT)[stat]}",
            "probability": round(p, 4), "min_quota": round(PLAYER_EDGE / p, 2), "expected": round(lam, 3), **extra}


def extra_lines(engine: Any, f: Any, expect: Any) -> list[dict[str, Any]]:
    """Scala tiri M1b (con i parametri congelati), falli F1 e parate P1 dalla formazione ufficiale."""
    from types import SimpleNamespace

    from app.services.cecchino_v5.player_engine import prob_at_least
    from app.services.cecchino_v5.player_markets import M1B_MARKETS, M1B_PARAMS, recalibrate

    sides = _lineup(f)
    if sides is None:
        return []
    day, model, share = f.match_date, engine.model, engine.share
    fx = SimpleNamespace(league_code=f.league_code, match_date=day, referee=f.referee,
                         home=f.home_team_history or f.home_team, away=f.away_team_history or f.away_team)
    ladder, fouls, saves = [], [], []
    for side, team_id, team, starters in sides:
        opp = "away" if side == "home" else "home"
        ratios = {stat: share.ratio_for([(p, pos) for p, pos, _ in starters], team_id, f.league_code, day, stat, model) for stat in ("shots", "sot")}
        e_team = {stat: expect(stat, side) for stat in ("shots", "sot")}
        e_fouls = engine.fouls_idx.expect(fx, side, F1_TEAM_K, F1_DELTA)
        for pid, pos, name in starters:
            if pos == "G":
                e_sot, rr = expect("sot", opp), engine.save_ratio.ratio(f.league_code, day)
                if e_sot is None or rr is None:
                    continue
                lam = e_sot * rr
                for k, r in P1_LINES:
                    p = prob_at_least(lam, k, r)
                    if p >= PLAYER_MIN_P:
                        saves.append(_line("prob_p1parate", "saves", k, pid, name, team, side, p, lam))
                        break
                continue
            if model.prior_minutes(pid, day) < MIN_PRIOR_MINUTES:
                continue
            em = model.expected_minutes(pid, day) / 90.0
            if e_fouls is not None:
                lam = engine.fouls_share.share(pid, pos, f.league_code, day) * e_fouls * em
                p = prob_at_least(lam, 1, F1_R)
                if p >= PLAYER_MIN_P:
                    fouls.append(_line("prob_f1falli", "fouls", 1, pid, name, team, side, p, lam))
            if not M1B_PARAMS:
                continue
            steps = []
            for market, (stat, k, r) in M1B_MARKETS.items():
                if e_team[stat] is None or ratios[stat] is None:
                    continue
                lam = share.share(pid, pos, f.league_code, day, stat) * e_team[stat] * em * ratios[stat] ** M1_BETA
                p = recalibrate(prob_at_least(lam, k, r), M1B_PARAMS[market])
                if p >= LADDER_SHOW:
                    steps.append({"stat": stat, "k": k, "probability": round(p, 4), "min_quota": round(PLAYER_EDGE / p, 2), "expected": round(lam, 3)})
            sealable = [s for s in steps if s["stat"] == "shots" and s["probability"] >= LADDER_SEAL]
            if sealable:
                top = max(sealable, key=lambda s: s["k"])
                ladder.append(_line("prob_m1b", "shots", top["k"], pid, name, team, side, top["probability"], top["expected"], ladder=steps))
    out: list[dict[str, Any]] = []
    for group, lines in (("prob_m1b", ladder), ("prob_f1falli", fouls), ("prob_p1parate", saves)):
        lines.sort(key=lambda x: (x["k"], x["probability"]), reverse=True)
        out.extend(lines[: EXTRA_MARKETS[group]["max"]])
    return out
