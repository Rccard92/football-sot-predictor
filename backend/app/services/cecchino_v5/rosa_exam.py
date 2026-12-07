"""Esame V5 dalla rosa, v1 (docs/v5/esami/ROSA_V1_PREREGISTRAZIONE.md). Sola lettura, sul server, una volta sola.

Tre stime dei tiri e dei tiri in porta di ogni squadra, tutte calcolate solo con le partite giocate prima di quel giorno:
- dal vivo: il modello di oggi (`playable.team_breakdown`);
- numeri di stagione: media del campionato x quanto ha fatto la squadra x quanto ha concesso l'avversaria, quest'anno;
- dalla rosa: somma degli undici titolari (resa ogni 90 minuti di questa stagione, recente pesa di piu', freno verso la
  media del ruolo) piu' la panchina, contro quanto concede l'avversaria.
Giudizio sul periodo d'esame: la rosa deve battere tutti e due, e le giocate scelte (dove la rosa si allontana di almeno
8 punti dai numeri di stagione, su linee al 55-65%) devono vincere quanto stima. Le stagioni passate non entrano.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from typing import Any, Callable
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.services.cecchino_v5 import fase2_exam as f2

logger = logging.getLogger(__name__)

EXAM_VERSION = "v5_rosa_exam_20261208"
PREREGISTRATION = "docs/v5/esami/ROSA_V1_PREREGISTRAZIONE.md"
SEASON_LABEL = "2026/2027"
DEV_FROM, DEV_TO = date(2026, 8, 1), date(2026, 10, 31)
EXAM_FROM = date(2026, 11, 1)
STATS = ("sot", "shots")
SIDES = ("total", "home", "away")
MIN_TEAM_MATCHES = 5  # partite di quest'anno che ogni squadra deve gia' avere
LEAGUE_MIN_MATCHES = 30  # sotto, vale la media di tutti i campionati
SEASON_SHRINK = 3.0  # freno dei numeri di stagione, in partite
BENCH_SHRINK = 3.0  # freno della panchina, in partite intere
ROLE_MIN_GAMES = 20.0  # partite intere del ruolo nel campionato sotto cui vale il ruolo di tutti i campionati
DEFAULT_START_MINUTES = 82.0
TEAM_MINUTES = 990.0
H_GRID = (4.0, 8.0)
K_GRID = (2.0, 5.0)
W_GRID = (0.25, 0.5, 0.75, 1.0)
THESIS_BAND = (0.55, 0.65)
THESIS_MIN = 0.08
THESIS_INFO = (0.05, 0.08, 0.12)
PICKS_MIN = 150
PICKS_TOL = 0.03
# gambe da combo (richiesta dell'utente, 08/12/2026): linee piu' probabili e a quota bassa, da sommare sulla stessa partita
LEG_BAND = (0.68, 0.78)
LEG_MIN = 0.05
EXAMPLES = 12
ROME = ZoneInfo("Europe/Rome")
Exp = tuple[float, float] | None


@dataclass
class Fx:
    id: int
    league: str
    day: date
    home_id: int
    away_id: int
    home: str
    away: str
    home_hist: str | None
    away_hist: str | None
    referee: str | None
    values: dict[str, tuple[float, float]]  # statistica -> (casa, ospite)


@dataclass
class PRow:
    fixture_id: int
    team_id: int
    player_id: int
    pos: str
    minutes: float
    started: bool
    values: dict[str, float]  # statistica -> valore del giocatore nella partita


def rescale_shots(rows: list[PRow], team_shots: float | None) -> None:
    """I tiri per giocatore delle partite vecchie arrivano senza i respinti: si riportano al totale della squadra."""
    total = sum(r.values.get("shots", 0.0) for r in rows)
    if team_shots is None or total <= 0:
        return
    factor = team_shots / total
    for r in rows:
        r.values["shots"] = r.values.get("shots", 0.0) * factor


def _acc() -> dict[str, float]:
    return defaultdict(float)


@dataclass
class State:
    """Tutto quello che si sa della stagione prima di un certo giorno."""

    league: dict[str, dict[str, list[float]]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0])))
    world: dict[str, list[float]] = field(default_factory=lambda: defaultdict(lambda: [0.0, 0.0, 0.0]))
    team: dict[int, dict[str, list[float]]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0])))
    team_n: dict[int, int] = field(default_factory=lambda: defaultdict(int))
    player: dict[int, dict[float, dict[str, float]]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(_acc)))
    role: dict[tuple[str, str], dict[str, float]] = field(default_factory=lambda: defaultdict(_acc))
    pos: dict[str, dict[str, float]] = field(default_factory=lambda: defaultdict(_acc))
    bench: dict[int, dict[str, float]] = field(default_factory=lambda: defaultdict(_acc))
    bench_all: dict[str, float] = field(default_factory=_acc)
    starts: list[float] = field(default_factory=lambda: [0.0, 0.0])

    # --- medie del campionato -----------------------------------------------------------------------------------------
    def league_means(self, league: str, stat: str) -> tuple[float, float] | None:
        """(media casa, media ospite) di quest'anno; sotto 30 partite la media di tutti i campionati."""
        for acc in (self.league[league][stat], self.world[stat]):
            if acc[2] >= LEAGUE_MIN_MATCHES and acc[0] > 0 and acc[1] > 0:
                return acc[0] / acc[2], acc[1] / acc[2]
        return None

    # --- numeri di stagione -------------------------------------------------------------------------------------------
    def attack(self, team: int, stat: str) -> float:
        made, _, n = self.team[team][stat]
        return (made + SEASON_SHRINK) / (n + SEASON_SHRINK)

    def defence(self, team: int, stat: str) -> float:
        _, conceded, n = self.team[team][stat]
        return (conceded + SEASON_SHRINK) / (n + SEASON_SHRINK)

    def season_expect(self, f: Fx, stat: str) -> Exp:
        lm = self.league_means(f.league, stat)
        if lm is None:
            return None
        return (
            lm[0] * self.attack(f.home_id, stat) * self.defence(f.away_id, stat),
            lm[1] * self.attack(f.away_id, stat) * self.defence(f.home_id, stat),
        )

    # --- dalla rosa ---------------------------------------------------------------------------------------------------
    def role_rate(self, league: str, pos: str, stat: str) -> float | None:
        for acc in (self.role[(league, pos)], self.pos[pos]):
            games = acc["m"] / 90.0
            if games >= ROLE_MIN_GAMES:
                return acc[stat] / games
        return None

    def player_rate(self, player: int, league: str, pos: str, stat: str, h: float, k: float) -> float | None:
        """Resa ogni 90 minuti: partite recenti pesate, freno verso la media del ruolo che vale k partite intere."""
        base = self.role_rate(league, pos, stat)
        if base is None:
            return None
        acc = self.player[player][h]
        return (acc[stat] + k * base) / (acc["m"] + k)

    def start_minutes(self) -> float:
        return self.starts[0] / self.starts[1] if self.starts[1] >= 100 else DEFAULT_START_MINUTES

    def bench_rate(self, team: int, stat: str) -> float:
        world = self.bench_all[stat] / (self.bench_all["m"] / 90.0) if self.bench_all["m"] > 0 else 0.0
        acc = self.bench[team]
        return (acc[stat] + BENCH_SHRINK * world) / (acc["m"] / 90.0 + BENCH_SHRINK)

    def squad_attack(self, league: str, team: int, lineup: list[tuple[int, str]], stat: str, h: float, k: float) -> float | None:
        """Tiri (o tiri in porta) attesi dalla somma degli undici titolari e della panchina, in campo neutro."""
        if len(lineup) != 11:
            return None
        minutes = self.start_minutes()
        total = 0.0
        for player, pos in lineup:
            rate = self.player_rate(player, league, pos, stat, h, k)
            if rate is None:
                return None
            total += rate * minutes / 90.0
        return total + self.bench_rate(team, stat) * max(0.0, TEAM_MINUTES - 11 * minutes) / 90.0

    def squad_expect(self, f: Fx, lineups: dict[int, list[tuple[int, str]]], stat: str, h: float, k: float) -> Exp:
        lm = self.league_means(f.league, stat)
        if lm is None:
            return None
        mid = (lm[0] + lm[1]) / 2.0
        home = self.squad_attack(f.league, f.home_id, lineups.get(f.home_id) or [], stat, h, k)
        away = self.squad_attack(f.league, f.away_id, lineups.get(f.away_id) or [], stat, h, k)
        if home is None or away is None or mid <= 0:
            return None
        return home * (lm[0] / mid) * self.defence(f.away_id, stat), away * (lm[1] / mid) * self.defence(f.home_id, stat)

    # --- aggiornamento dopo la partita --------------------------------------------------------------------------------
    def update(self, f: Fx, rows: list[PRow]) -> None:
        for stat, (xh, xa) in f.values.items():
            lm = self.league_means(f.league, stat)
            if lm is not None:
                for team, made, conceded, lm_made, lm_conc in ((f.home_id, xh, xa, lm[0], lm[1]), (f.away_id, xa, xh, lm[1], lm[0])):
                    acc = self.team[team][stat]
                    acc[0] += made / lm_made
                    acc[1] += conceded / lm_conc
                    acc[2] += 1
            for acc in (self.league[f.league][stat], self.world[stat]):
                acc[0] += xh
                acc[1] += xa
                acc[2] += 1
        self.team_n[f.home_id] += 1
        self.team_n[f.away_id] += 1
        for r in rows:
            if r.minutes <= 0:
                continue
            games = r.minutes / 90.0
            for h in H_GRID:
                acc = self.player[r.player_id][h]
                decay = 0.5 ** (1.0 / h)
                for key in (*STATS, "m"):
                    acc[key] *= decay
                acc["m"] += games
                for stat in STATS:
                    acc[stat] += r.values.get(stat, 0.0)
            buckets = [self.role[(f.league, r.pos)], self.pos[r.pos]]
            if r.started:
                self.starts[0] += r.minutes
                self.starts[1] += 1
            else:
                buckets += [self.bench[r.team_id], self.bench_all]
            for acc in buckets:
                acc["m"] += r.minutes
                for stat in STATS:
                    acc[stat] += r.values.get(stat, 0.0)


@dataclass
class Pred:
    f: Fx
    ok: bool  # le due squadre hanno gia' abbastanza partite
    live: dict[str, Exp]
    season: dict[str, Exp]
    squad: dict[str, dict[tuple[float, float], Exp]]  # statistica -> (H, K) -> stima grezza


def predict_all(fixtures: list[Fx], rows: dict[int, list[PRow]], live_fn: Callable[[Fx, str], Exp]) -> list[Pred]:
    """Stime di ogni partita con quello che si sapeva prima di quel giorno (le partite dello stesso giorno non si vedono)."""
    state = State()
    out: list[Pred] = []
    by_day: dict[date, list[Fx]] = defaultdict(list)
    for f in fixtures:
        by_day[f.day].append(f)
    for day in sorted(by_day):
        for f in by_day[day]:
            lineups: dict[int, list[tuple[int, str]]] = defaultdict(list)
            for r in rows.get(f.id) or []:
                if r.started:
                    lineups[r.team_id].append((r.player_id, r.pos))
            out.append(Pred(
                f,
                state.team_n[f.home_id] >= MIN_TEAM_MATCHES and state.team_n[f.away_id] >= MIN_TEAM_MATCHES,
                {stat: live_fn(f, stat) for stat in STATS},
                {stat: state.season_expect(f, stat) for stat in STATS},
                {stat: {(h, k): state.squad_expect(f, lineups, stat, h, k) for h in H_GRID for k in K_GRID} for stat in STATS},
            ))
        for f in by_day[day]:
            state.update(f, rows.get(f.id) or [])
    return out


def usable(p: Pred, stat: str) -> bool:
    return p.ok and stat in p.f.values and p.live[stat] is not None and p.season[stat] is not None and all(v is not None for v in p.squad[stat].values())


def scale(preds: list[Pred], stat: str, hk: tuple[float, float]) -> float:
    """Costante che porta la somma dei giocatori al livello dei totali di squadra (sullo sviluppo)."""
    actual = sum(sum(p.f.values[stat]) for p in preds)
    raw = sum(sum(p.squad[stat][hk]) for p in preds)  # type: ignore[arg-type]
    return actual / raw if raw > 0 else 1.0


def blend(season: tuple[float, float], squad: tuple[float, float], c: float, w: float) -> tuple[float, float]:
    return tuple((s ** (1.0 - w)) * ((c * q) ** w) for s, q in zip(season, squad))  # type: ignore[return-value]


def logloss(p: Pred, e: Exp, stat: str, r: tuple[float, float]) -> float | None:
    return f2.match_logloss(SimpleNamespace(values=p.f.values), e, stat, r)  # type: ignore[arg-type]


def thesis_picks(
    p: Pred, squad: tuple[float, float], stat: str, r: tuple[float, float], minimum: float, band: tuple[float, float] = THESIS_BAND
) -> list[dict[str, Any]]:
    """Giocate scelte della partita: per lato, la linea nella fascia di probabilita' data (di base 55-65%) dove la rosa
    si allontana di piu' dai numeri di stagione, se la distanza e' almeno `minimum`."""
    season, live = p.season[stat], p.live[stat]
    xh, xa = p.f.values[stat]
    actual = {"total": xh + xa, "home": xh, "away": xa}
    means = lambda e: {"total": e[0] + e[1], "home": e[0], "away": e[1]}  # noqa: E731
    mu_s, mu_b, mu_l = means(squad), means(season), means(live)
    out = []
    for side in SIDES:
        rr = r[1] if side == "total" else r[0]
        lines = f2.all_lines(stat, side)
        ps, pb, pl = (f2.line_probs(mu[side], rr, lines) for mu in (mu_s, mu_b, mu_l))
        best = None
        for key, prob in ps.items():
            if band[0] <= prob <= band[1]:
                gap = prob - pb[key]
                if best is None or gap > best[1]:
                    best = (key, gap)
        if best is None or best[1] < minimum:
            continue
        (line, direction), gap = best
        x = actual[side]
        out.append({
            "fixture_id": p.f.id, "day": p.f.day.isoformat(), "match": f"{p.f.home} - {p.f.away}", "stat": stat, "side": side,
            "line": line, "direction": direction, "p_squad": round(ps[(line, direction)], 4), "p_season": round(pb[(line, direction)], 4),
            "p_live": round(pl[(line, direction)], 4), "thesis": round(gap, 4),
            "expected": {"squad": round(mu_s[side], 2), "season": round(mu_b[side], 2), "live": round(mu_l[side], 2)},
            "actual": x, "won": (x > line) if direction == "over" else (x < line),
        })
    return out


def picks_summary(picks: list[dict[str, Any]]) -> dict[str, Any]:
    from app.services.cecchino_v5.scheda import wilson

    n = len(picks)
    if not n:
        return {"n": 0, "won": 0, "hit": None, "p_squad": None, "p_season": None, "p_live": None, "hit_low": None}
    won = sum(1 for x in picks if x["won"])
    avg = lambda key: round(sum(x[key] for x in picks) / n, 4)  # noqa: E731
    return {"n": n, "won": won, "hit": round(won / n, 4), "p_squad": avg("p_squad"), "p_season": avg("p_season"),
            "p_live": avg("p_live"), "hit_low": round(wilson(won, n)[0], 4)}


def picks_checks(s: dict[str, Any]) -> dict[str, bool]:
    enough = s["n"] >= PICKS_MIN
    return {
        "enough": enough,
        "calibrated": bool(enough and s["hit"] >= s["p_squad"] - PICKS_TOL),
        "beats_season": bool(enough and s["hit_low"] > s["p_season"]),
    }


PICKS_OK, PICKS_BAD, PICKS_FEW = "reggono", "non_reggono", "troppo_poche"


def picks_status(s: dict[str, Any]) -> str:
    """Poche giocate non sono un difetto (nessun numero e' obbligatorio): sotto il minimo la regola non si giudica."""
    c = picks_checks(s)
    if not c["enough"]:
        return PICKS_FEW
    return PICKS_OK if c["calibrated"] and c["beats_season"] else PICKS_BAD


def examine_stat(preds: list[Pred], stat: str, r: tuple[float, float], exam_to: date) -> dict[str, Any]:
    ok = [p for p in preds if usable(p, stat)]
    dev = [p for p in ok if DEV_FROM <= p.f.day <= DEV_TO]
    exam = [p for p in ok if EXAM_FROM <= p.f.day <= exam_to]
    base = {"dev_matches": len(dev), "exam_matches": len(exam), "r": list(r)}
    if len(dev) < 100 or len(exam) < 100:
        return {**base, "passed": False, "reason": "Troppo poche partite valutabili."}
    grid = []
    best: tuple[float, tuple[float, float], float, float] | None = None
    for hk in [(h, k) for h in H_GRID for k in K_GRID]:
        c = scale(dev, stat, hk)
        for w in W_GRID:
            lls = [logloss(p, blend(p.season[stat], p.squad[stat][hk], c, w), stat, r) for p in dev]  # type: ignore[arg-type]
            ll = sum(x for x in lls if x is not None) / len(lls)
            grid.append({"h": hk[0], "k": hk[1], "w": w, "scale": round(c, 4), "dev_logloss": round(ll, 6)})
            if best is None or ll < best[0]:
                best = (ll, hk, c, w)
    assert best is not None
    _, hk, c, w = best
    final = {id(p): blend(p.season[stat], p.squad[stat][hk], c, w) for p in exam}  # type: ignore[arg-type]
    ll_live = [logloss(p, p.live[stat], stat, r) for p in exam]
    ll_season = [logloss(p, p.season[stat], stat, r) for p in exam]
    ll_squad = [logloss(p, final[id(p)], stat, r) for p in exam]
    vs_live, vs_season, info = f2.paired(ll_live, ll_squad), f2.paired(ll_season, ll_squad), f2.paired(ll_live, ll_season)
    picks = {m: [x for p in exam for x in thesis_picks(p, final[id(p)], stat, r, m)] for m in THESIS_INFO}
    summary = picks_summary(picks[THESIS_MIN])
    legs = [x for p in exam for x in thesis_picks(p, final[id(p)], stat, r, LEG_MIN, LEG_BAND)]
    legs_summary = picks_summary(legs)
    per_match: dict[int, int] = defaultdict(int)
    for x in legs:
        per_match[x["fixture_id"]] += 1
    checks = {
        "beats_live": bool(vs_live.get("lo90") is not None and vs_live["lo90"] > 0),
        "beats_season": bool(vs_season.get("lo90") is not None and vs_season["lo90"] > 0),
        **{f"picks_{k}": v for k, v in picks_checks(summary).items()},
    }
    examples = sorted(picks[THESIS_MIN], key=lambda x: (x["day"], x["thesis"]), reverse=True)[:EXAMPLES]
    return {
        **base,
        "chosen": {"h": hk[0], "k": hk[1], "w": w, "scale": round(c, 4)},
        "dev_grid": grid,
        "exam": {"live_minus_squad": vs_live, "season_minus_squad": vs_season, "live_minus_season_info": info,
                 "logloss": {"live": _mean(ll_live), "season": _mean(ll_season), "squad": _mean(ll_squad)}},
        "picks": summary,
        "picks_info": {str(m): picks_summary(v) for m, v in picks.items()},
        # giudicate a parte: non cambiano il giudizio sulla statistica
        "combo_legs": {**legs_summary, "checks": picks_checks(legs_summary), "status": picks_status(legs_summary), "matches": len(per_match),
                       "matches_with_2_or_more": sum(1 for n in per_match.values() if n >= 2)},
        "picks_per_day": round(summary["n"] / max(1, (exam_to - EXAM_FROM).days + 1), 2),
        "checks": checks,
        "picks_status": picks_status(summary),
        # passa se la rosa batte tutte e due le stime e le giocate scelte, quando sono abbastanza da giudicarle, reggono
        "passed": checks["beats_live"] and checks["beats_season"] and picks_status(summary) != PICKS_BAD,
        "season_alone_beats_live": bool(info.get("lo90") is not None and info["lo90"] > 0),
        "examples": examples,
    }


def _mean(xs: list[float | None]) -> float | None:
    ys = [x for x in xs if x is not None]
    return round(sum(ys) / len(ys), 6) if ys else None


# --- lettura dei dati ------------------------------------------------------------------------------------------------------
def _num(x: Any) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def load(db: Any, before: date) -> tuple[list[Fx], dict[int, list[PRow]]]:
    fixtures: list[Fx] = []
    for r in db.execute(
        text(
            """
            SELECT id, league_code, match_date, home_team_api_id, away_team_api_id, home_team, away_team,
                   home_team_history, away_team_history, referee, stats_json
            FROM cecchino_v4_fixtures
            WHERE season_label = :season AND status IN ('FT', 'AET', 'PEN') AND stats_json IS NOT NULL
              AND match_date >= :start AND match_date < :before
            ORDER BY match_date, id
            """
        ),
        {"season": SEASON_LABEL, "start": DEV_FROM, "before": before},
    ).all():
        stats = r.stats_json if isinstance(r.stats_json, dict) else {}
        values = {}
        for stat in STATS:
            h, a = _num((stats.get("home") or {}).get(stat)), _num((stats.get("away") or {}).get(stat))
            if h is not None and a is not None:
                values[stat] = (h, a)
        if len(values) == len(STATS):
            fixtures.append(Fx(int(r.id), str(r.league_code), r.match_date, int(r.home_team_api_id), int(r.away_team_api_id),
                               str(r.home_team), str(r.away_team), r.home_team_history, r.away_team_history, r.referee, values))
    by_id = {f.id: f for f in fixtures}
    rows: dict[int, list[PRow]] = defaultdict(list)
    for r in db.execute(
        text(
            """
            SELECT pm.fixture_id, pm.team_api_id, pm.player_api_id, pm.position, pm.minutes, pm.started, pm.shots_total, pm.shots_on
            FROM cecchino_v4_player_minutes pm JOIN cecchino_v4_fixtures f ON f.id = pm.fixture_id
            WHERE f.season_label = :season AND f.status IN ('FT', 'AET', 'PEN') AND f.match_date >= :start AND f.match_date < :before
            """
        ),
        {"season": SEASON_LABEL, "start": DEV_FROM, "before": before},
    ).all():
        if int(r.fixture_id) in by_id:
            rows[int(r.fixture_id)].append(PRow(
                int(r.fixture_id), int(r.team_api_id), int(r.player_api_id), (r.position or "M")[:1].upper(), float(r.minutes or 0),
                bool(r.started), {"shots": float(r.shots_total or 0), "sot": float(r.shots_on or 0)},
            ))
    for f in fixtures:
        for team, shots in ((f.home_id, f.values["shots"][0]), (f.away_id, f.values["shots"][1])):
            rescale_shots([x for x in rows[f.id] if x.team_id == team], shots)
    return fixtures, rows


def dispersions() -> dict[str, tuple[float, float]]:
    """Dispersione del modello dal vivo per statistica: uguale per le tre stime."""
    from app.services.cecchino_v5.constants import PLAYABLE_R, V53_R

    return {stat: tuple(V53_R[stat] if stat in V53_R else PLAYABLE_R[stat]) for stat in STATS}  # type: ignore[misc]


def run_exam(today: date | None = None) -> dict[str, Any]:
    from app.services.audit.readonly import readonly_session
    from app.services.cecchino_v5.playable import team_breakdown
    from app.services.cecchino_v5.v53_live import load_live_history

    t0 = time.time()
    today = today or datetime.now(ROME).date()
    gen = readonly_session()
    db = next(gen)
    try:
        fixtures, rows = load(db, today)
        hist = load_live_history(db)
    finally:
        gen.close()

    def live_fn(f: Fx, stat: str) -> Exp:
        if not f.home_hist or not f.away_hist:
            return None
        b = team_breakdown(hist, stat, division=f.league, day=f.day, home=f.home_hist, away=f.away_hist, referee=f.referee)
        return (b.home, b.away) if b is not None else None

    preds = predict_all(fixtures, rows, live_fn)
    exam_to = today - timedelta(days=1)
    r = dispersions()
    stats = {stat: examine_stat(preds, stat, r[stat], exam_to) for stat in STATS}
    return {
        "exam": EXAM_VERSION,
        "preregistration": PREREGISTRATION,
        "period": {"dev": [DEV_FROM.isoformat(), DEV_TO.isoformat()], "exam": [EXAM_FROM.isoformat(), exam_to.isoformat()]},
        "matches": len(fixtures),
        "matches_with_players": sum(1 for f in fixtures if rows.get(f.id)),
        "v53_error": getattr(hist, "v53_error", None),
        "stats": stats,
        "passed": {stat: res["passed"] for stat, res in stats.items()},
        "seconds": round(time.time() - t0, 1),
    }


_state: dict[str, Any] = {"status": "idle"}
_lock = threading.Lock()


def exam_state(start: bool = False) -> dict[str, Any]:
    with _lock:
        if start and _state.get("status") in ("idle", "failed"):
            _state.clear()
            _state.update({"status": "running", "started_at": time.time()})

            def target() -> None:
                try:
                    result = run_exam()
                    with _lock:
                        _state.update({"status": "done", "result": result, "finished_at": time.time()})
                except Exception as exc:  # noqa: BLE001
                    logger.exception("esame V5 dalla rosa fallito")
                    with _lock:
                        _state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name="v5-rosa-exam", daemon=True).start()
        return dict(_state)
