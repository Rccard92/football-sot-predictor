"""Esame C1 — formazioni e attese di tiri e tiri in porta (docs/v5/esami/C1_FORMAZIONI_PREREGISTRAZIONE.md).

Per ogni squadra e partita del 2026/27, con i soli dati precedenti al giorno della partita:
- ogni giocatore ha un ritmo per 90 minuti (tiri, tiri in porta), ristretto verso la media del suo ruolo nel campionato:
  (somma + K * media ruolo) / (minuti / 90 + K);
- indice della formazione = somma dei ritmi degli 11 titolari;
- riferimento = media dell'indice sulle ultime REF_MATCHES formazioni della squadra, con gli stessi ritmi di oggi;
- R = indice / riferimento: sopra 1 la formazione tira piu' del solito (rientra il centravanti), sotto 1 di meno.
L'attesa della V5 dal vivo (forza dinamica, arbitro) per l'attacco della squadra si moltiplica per R^alpha.
alpha si sceglie sulla prima meta' (01/10-08/11/2026), si giudica sulla seconda (09/11-04/12/2026). Nessuna quota.
"""

from __future__ import annotations

import logging
import math
import random
import threading
import time
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import text

logger = logging.getLogger(__name__)

EXAM_VERSION = "v5_c1_formazioni_20261205"
SEASON_LABEL = "2026/2027"
TUNE_FROM = date(2026, 10, 1)
TEST_FROM = date(2026, 11, 9)
TEST_TO = date(2026, 12, 4)
K = 5.0  # 90 minuti di restringimento verso la media del ruolo
REF_MATCHES = 6
MIN_PREV = 4
ALPHAS = (0.0, 0.25, 0.5, 0.75, 1.0)
R_CLAMP = (0.6, 1.6)
BOOTSTRAP = 1000
SEED = 20261205
MAX_CAL_GAP = 0.03  # vinte >= probabilita' tarata media - 3 punti
STATS = ("shots", "sot")
SECONDARY = ("corners",)  # angoli con l'indice dei tiri: riportato, non decide
FIELD = {"shots": "shots_total", "sot": "shots_on"}
_lock = threading.Lock()
_state: dict[str, Any] = {"status": "idle"}


@dataclass
class PlayerLog:
    days: list[date]
    cum: list[tuple[float, float, float]]  # dopo ogni giorno: (minuti, tiri, tiri in porta) cumulati


def _cum_logs(entries: dict[Any, list[tuple[date, float, float, float]]]) -> dict[Any, PlayerLog]:
    out: dict[Any, PlayerLog] = {}
    for key, rows in entries.items():
        rows.sort(key=lambda r: r[0])
        days: list[date] = []
        cum: list[tuple[float, float, float]] = []
        m = s = o = 0.0
        for d, mi, sh, so in rows:
            m, s, o = m + mi, s + sh, o + so
            if days and days[-1] == d:
                cum[-1] = (m, s, o)
            else:
                days.append(d)
                cum.append((m, s, o))
        out[key] = PlayerLog(days, cum)
    return out


def _before(log: PlayerLog | None, day: date) -> tuple[float, float, float]:
    if log is None:
        return 0.0, 0.0, 0.0
    pos = bisect_left(log.days, day)
    return log.cum[pos - 1] if pos > 0 else (0.0, 0.0, 0.0)


def nb_logpmf(x: int, mean: float, r: float) -> float:
    mean = max(mean, 1e-6)
    return (
        math.lgamma(x + r) - math.lgamma(r) - math.lgamma(x + 1)
        + r * math.log(r / (r + mean)) + x * math.log(mean / (r + mean))
    )


class LineupIndex:
    """Ritmi dei giocatori e indice delle formazioni, solo con partite precedenti al giorno richiesto."""

    def __init__(self, rows: list[Any], fixtures: dict[int, Any]) -> None:
        player_rows: dict[int, list[tuple[date, float, float, float]]] = defaultdict(list)
        role_rows: dict[tuple[str, str], list[tuple[date, float, float, float]]] = defaultdict(list)
        self.lineups: dict[tuple[int, int], list[tuple[int, str]]] = defaultdict(list)  # (partita, squadra) -> titolari
        self.position: dict[int, str] = {}
        for r in rows:
            f = fixtures.get(r.fixture_id)
            if f is None:
                continue
            pos = (r.position or "M")[:1].upper()
            if r.started:
                self.lineups[(r.fixture_id, int(r.team_api_id))].append((int(r.player_api_id), pos))
            minutes = float(r.minutes or 0)
            if minutes <= 0:
                continue
            sh = float(r.shots_total or 0)  # API-Football: vuoto = nessun tiro
            so = float(r.shots_on or 0)
            player_rows[int(r.player_api_id)].append((f.match_date, minutes, sh, so))
            role_rows[(f.league_code, pos)].append((f.match_date, minutes, sh, so))
        self.players = _cum_logs(player_rows)
        self.roles = _cum_logs(role_rows)
        # squadra -> partite ordinate (giorno, id partita) con formazione completa
        team_games: dict[int, list[tuple[date, int]]] = defaultdict(list)
        for (fid, team), starters in self.lineups.items():
            if len(starters) >= 10:
                team_games[team].append((fixtures[fid].match_date, fid))
        self.team_games = {t: sorted(v) for t, v in team_games.items()}

    def rate(self, player: int, pos: str, league: str, day: date, stat: str) -> float:
        rm, rs, ro = _before(self.roles.get((league, pos)), day)
        role_mean = ((rs if stat == "shots" else ro) / (rm / 90.0)) if rm > 0 else 0.0
        m, s, o = _before(self.players.get(player), day)
        return ((s if stat == "shots" else o) + K * role_mean) / (m / 90.0 + K)

    def index(self, fid: int, team: int, league: str, day: date, stat: str) -> float | None:
        starters = self.lineups.get((fid, team)) or []
        if len(starters) < 10:
            return None
        return sum(self.rate(p, pos, league, day, stat) for p, pos in starters)

    def ratio(self, fid: int, team: int, league: str, day: date, stat: str) -> float | None:
        now = self.index(fid, team, league, day, stat)
        games = self.team_games.get(team) or []
        prev = [g for g in games if g[0] < day][-REF_MATCHES:]
        if now is None or len(prev) < MIN_PREV:
            return None
        refs = [self.index(pf, team, league, day, stat) for _, pf in prev]
        refs = [x for x in refs if x]
        if len(refs) < MIN_PREV:
            return None
        ref = sum(refs) / len(refs)
        if ref <= 0:
            return None
        return max(R_CLAMP[0], min(R_CLAMP[1], now / ref))


def _load(db: Any) -> tuple[dict[int, Any], list[Any]]:
    fixtures = db.execute(
        text(
            """
            SELECT id, league_code, match_date, referee, stats_json, home_team_api_id, away_team_api_id,
                   COALESCE(home_team_history, home_team) AS home, COALESCE(away_team_history, away_team) AS away
            FROM cecchino_v4_fixtures
            WHERE season_label = :season AND status IN ('FT', 'AET', 'PEN') AND stats_json IS NOT NULL
            ORDER BY match_date, id
            """
        ),
        {"season": SEASON_LABEL},
    ).all()
    rows = db.execute(
        text(
            """
            SELECT pm.fixture_id, pm.team_api_id, pm.player_api_id, pm.position, pm.minutes, pm.started,
                   pm.shots_total, pm.shots_on
            FROM cecchino_v4_player_minutes pm JOIN cecchino_v4_fixtures f ON f.id = pm.fixture_id
            WHERE f.season_label = :season AND f.status IN ('FT', 'AET', 'PEN')
            """
        ),
        {"season": SEASON_LABEL},
    ).all()
    return {f.id: f for f in fixtures}, rows


def _side_value(stats: Any, side: str, stat: str) -> float | None:
    try:
        return float(((stats or {}).get(side) or {}).get(stat))
    except (TypeError, ValueError):
        return None


def _bootstrap_ci(per_fixture: list[float]) -> tuple[float, float]:
    rng = random.Random(SEED)
    n = len(per_fixture)
    if n == 0:
        return 0.0, 0.0
    means = sorted(sum(per_fixture[rng.randrange(n)] for _ in range(n)) / n for _ in range(BOOTSTRAP))
    return means[int(0.025 * BOOTSTRAP)], means[int(0.975 * BOOTSTRAP) - 1]


def evaluate(records: list[dict[str, Any]], stat: str, alpha: float) -> dict[str, Any]:
    """records: {fid, side, mu, R, actual, r}; log-verosimiglianza media, scarto quadratico, linee (regola della diagnosi)."""
    from app.services.cecchino_v5.playable import best_line

    by_fixture: dict[int, float] = defaultdict(float)
    ll_base = ll_adj = se_base = se_adj = 0.0
    lines_base: list[tuple[float, bool]] = []
    lines_adj: list[tuple[float, bool]] = []
    for rec in records:
        mu, adj, x, r = rec["mu"], rec["mu"] * rec["R"] ** alpha, rec["actual"], rec["r"]
        lb, la = nb_logpmf(int(round(x)), mu, r), nb_logpmf(int(round(x)), adj, r)
        ll_base += lb
        ll_adj += la
        se_base += (x - mu) ** 2
        se_adj += (x - adj) ** 2
        by_fixture[rec["fid"]] += la - lb
        for mean, bucket in ((mu, lines_base), (adj, lines_adj)):
            bl = best_line(stat, rec["side"], mean)
            if bl is None:
                continue
            direction, line, _p, p_cal = bl
            bucket.append((p_cal, x > line if direction == "over" else x < line))
    n = len(records) or 1
    lo, hi = _bootstrap_ci(list(by_fixture.values()))

    def lines(b: list[tuple[float, bool]]) -> dict[str, Any]:
        if not b:
            return {"n": 0}
        return {"n": len(b), "won": round(sum(w for _, w in b) / len(b), 4), "p_cal": round(sum(p for p, _ in b) / len(b), 4)}

    return {
        "alpha": alpha,
        "team_sides": len(records),
        "fixtures": len(by_fixture),
        "loglik_per_side": {"base": round(ll_base / n, 5), "adjusted": round(ll_adj / n, 5), "gain": round((ll_adj - ll_base) / n, 5)},
        "gain_per_fixture_ci95": [round(lo, 5), round(hi, 5)],
        "rmse": {"base": round(math.sqrt(se_base / n), 4), "adjusted": round(math.sqrt(se_adj / n), 4)},
        "lines_base": lines(lines_base),
        "lines_adjusted": lines(lines_adj),
    }


def run_exam() -> dict[str, Any]:
    from app.services.audit.readonly import readonly_session
    from app.services.cecchino_v5.model import load_history
    from app.services.cecchino_v5.playable import breakdown, playable_spec

    t0 = time.time()
    gen = readonly_session()
    db = next(gen)
    try:
        hist = load_history(db, since=date(2021, 7, 1), with_v4=True, dynamic=True)
        fixtures, rows = _load(db)
    finally:
        gen.close()
    idx = LineupIndex(rows, fixtures)

    recs: dict[str, dict[str, list[dict[str, Any]]]] = {s: {"tune": [], "test": []} for s in STATS + SECONDARY}
    corr: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for f in fixtures.values():
        if f.match_date < TUNE_FROM or f.match_date > TEST_TO:
            continue
        part = "tune" if f.match_date < TEST_FROM else "test"
        for stat in STATS + SECONDARY:
            b = breakdown(hist, stat, division=f.league_code, day=f.match_date, home=f.home, away=f.away, referee=f.referee)
            if b is None:
                continue
            r_disp = playable_spec(stat).r_team
            for side, team, mu in (("home", f.home_team_api_id, b.home), ("away", f.away_team_api_id, b.away)):
                actual = _side_value(f.stats_json, side, stat)
                ratio = idx.ratio(f.id, int(team), f.league_code, f.match_date, "shots" if stat in SECONDARY else stat)
                if actual is None or ratio is None or mu <= 0:
                    continue
                recs[stat][part].append({"fid": f.id, "side": side, "mu": mu, "R": ratio, "actual": actual, "r": r_disp})
                if part == "tune" and actual > 0:
                    corr[stat].append((math.log(ratio), math.log(actual / mu)))

    def pearson(pairs: list[tuple[float, float]]) -> float | None:
        n = len(pairs)
        if n < 3:
            return None
        mx = sum(a for a, _ in pairs) / n
        my = sum(b for _, b in pairs) / n
        sxy = sum((a - mx) * (b - my) for a, b in pairs)
        sxx = sum((a - mx) ** 2 for a, _ in pairs)
        syy = sum((b - my) ** 2 for _, b in pairs)
        return round(sxy / math.sqrt(sxx * syy), 4) if sxx > 0 and syy > 0 else None

    out: dict[str, Any] = {}
    for stat in STATS + SECONDARY:
        tune = {a: evaluate(recs[stat]["tune"], stat, a) for a in ALPHAS}
        best = max(ALPHAS, key=lambda a: tune[a]["loglik_per_side"]["adjusted"])
        test = evaluate(recs[stat]["test"], stat, best)
        lb = test["gain_per_fixture_ci95"][0]
        la = test["lines_adjusted"]
        cal_ok = la.get("n", 0) > 0 and la["won"] >= la["p_cal"] - MAX_CAL_GAP
        passed = best > 0 and lb > 0 and cal_ok
        out[stat] = {
            "role": "decide" if stat in STATS else "solo riportato (indice dei tiri)",
            "tuning": {str(a): v for a, v in tune.items()},
            "alpha_chosen": best,
            "corr_logR_logresidual_tuning": pearson(corr[stat]),
            "R_spread_tuning": _spread([r["R"] for r in recs[stat]["tune"]]),
            "test": test,
            "checks": {"alpha_above_zero": best > 0, "ci_lower_above_zero": lb > 0, "calibration_within_3pt": cal_ok},
            "passed": passed if stat in STATS else None,
        }
    return {
        "exam": EXAM_VERSION,
        "windows": {"tune": [str(TUNE_FROM), str(TEST_FROM)], "test": [str(TEST_FROM), str(TEST_TO)]},
        "params": {"K": K, "ref_matches": REF_MATCHES, "min_prev": MIN_PREV, "alphas": list(ALPHAS), "R_clamp": list(R_CLAMP)},
        "players_rows": len(rows),
        "fixtures": len(fixtures),
        "stats": out,
        "seconds": round(time.time() - t0, 1),
    }


def _spread(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0}
    v = sorted(values)
    q = lambda p: round(v[min(len(v) - 1, int(p * len(v)))], 3)  # noqa: E731
    return {"n": len(v), "p10": q(0.10), "p50": q(0.50), "p90": q(0.90)}


def exam_state(start: bool = False) -> dict[str, Any]:
    with _lock:
        if start and _state.get("status") in ("idle", "failed", "done"):
            _state.clear()
            _state.update({"status": "running", "started_at": time.time()})

            def target() -> None:
                try:
                    result = run_exam()
                    with _lock:
                        _state.update({"status": "done", "result": result, "finished_at": time.time()})
                except Exception as exc:  # noqa: BLE001
                    logger.exception("esame C1 formazioni fallito")
                    with _lock:
                        _state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name="v5-c1-lineups", daemon=True).start()
        return dict(_state)
