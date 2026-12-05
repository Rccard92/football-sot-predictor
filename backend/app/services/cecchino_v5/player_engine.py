"""Esame M1 — motore giocatori v1 (docs/v5/esami/M1_MOTORE_GIOCATORI_PREREGISTRAZIONE.md).

Ogni titolare ha una quota dei tiri (e dei tiri in porta) della sua squadra mentre e' in campo, ristretta verso il
ruolo. lambda = quota x tiri attesi della squadra dalla V5 x minuti attesi / 90, corretta per la formazione di oggi:
(S_solito / S_oggi)^beta ridistribuisce sugli altri la parte di chi manca (beta 1) o la toglie alla squadra (beta 0).
Varianti e dispersione si scelgono sulla prima meta' (01/10-08/11/2026), giudizio sulla seconda (09/11-04/12/2026).
Nessuna quota entra nel calcolo.
"""

from __future__ import annotations

import logging
import math
import random
import threading
import time
from bisect import bisect_left
from collections import defaultdict
from datetime import date
from typing import Any

from app.services.cecchino_v5.lineup_exam import SEASON_LABEL, TEST_FROM, TEST_TO, TUNE_FROM, _load, _side_value, nb_logpmf
from app.services.cecchino_v5.player_exam import MIN_PRIOR_MINUTES, PlayerModel, _calibration, poisson_at_least

logger = logging.getLogger(__name__)

EXAM_VERSION = "v5_m1_motore_giocatori_20261205"
STATS = ("shots", "sot")
MARKETS = {"shots_1": ("shots", 1), "shots_2": ("shots", 2), "shots_3": ("shots", 3), "sot_1": ("sot", 1), "sot_2": ("sot", 2)}
K_MATCHES = 3.0
REF_MATCHES = 6
MIN_PREV = 4
RATIO_CLAMP = (0.7, 1.4)
BETAS = (0.0, 0.5, 1.0)
DISPERSIONS: tuple[float | None, ...] = (None, 8.0, 4.0, 2.0)  # None = Poisson
PLAY_FROM = 0.50
MIN_PLAY_N = 300
MAX_GAP = 0.03
HEAVY_ABSENCE = 1.0 / 0.9  # S_solito / S_oggi oltre questo: mancano titolari che tirano molto
BOOTSTRAP = 1000
SEED = 20261205
_lock = threading.Lock()
_state: dict[str, Any] = {"status": "idle"}


class CumLog:
    """Somme cumulate per giorno; `before(day)` = somme delle sole partite precedenti al giorno."""

    def __init__(self, entries: list[tuple[date, tuple[float, ...]]], width: int) -> None:
        entries.sort(key=lambda e: e[0])
        self.days: list[date] = []
        self.cum: list[tuple[float, ...]] = []
        acc = [0.0] * width
        for d, vals in entries:
            acc = [a + v for a, v in zip(acc, vals)]
            if self.days and self.days[-1] == d:
                self.cum[-1] = tuple(acc)
            else:
                self.days.append(d)
                self.cum.append(tuple(acc))
        self.width = width

    def before(self, day: date) -> tuple[float, ...]:
        pos = bisect_left(self.days, day)
        return self.cum[pos - 1] if pos > 0 else (0.0,) * self.width


def _logs(entries: dict[Any, list[tuple[date, tuple[float, ...]]]], width: int) -> dict[Any, CumLog]:
    return {k: CumLog(v, width) for k, v in entries.items()}


def prob_at_least(lam: float, k: int, r: float | None) -> float:
    if r is None:
        return poisson_at_least(lam, k)
    lam = max(lam, 1e-9)
    below = sum(math.exp(nb_logpmf(x, lam, r)) for x in range(k))
    return min(1.0 - 1e-6, max(1e-6, 1.0 - below))


class ShareModel:
    """Quote dei giocatori sui tiri della squadra e formazioni, solo dal passato."""

    # colonne dei log: minuti, tiri, tiri in porta, esposizione tiri, esposizione tiri in porta
    def __init__(self, rows: list[Any], fixtures: dict[int, Any]) -> None:
        self.fixtures = fixtures
        player: dict[int, list[tuple[date, tuple[float, ...]]]] = defaultdict(list)
        role: dict[tuple[str, str], list[tuple[date, tuple[float, ...]]]] = defaultdict(list)
        league: dict[str, list[tuple[date, tuple[float, ...]]]] = defaultdict(list)  # (partite di squadra, tiri, in porta)
        lineups: dict[tuple[int, int], list[tuple[int, str]]] = defaultdict(list)
        self.rows: dict[tuple[int, int], Any] = {}
        for fid, f in fixtures.items():
            for side in ("home", "away"):
                sh, so = _side_value(f.stats_json, side, "shots"), _side_value(f.stats_json, side, "sot")
                if sh is not None and so is not None:
                    league[f.league_code].append((f.match_date, (1.0, sh, so)))
        for r in rows:
            f = fixtures.get(r.fixture_id)
            if f is None:
                continue
            pid, team = int(r.player_api_id), int(r.team_api_id)
            pos = (r.position or "M")[:1].upper()
            self.rows[(f.id, pid)] = r
            if r.started:
                lineups[(f.id, team)].append((pid, pos))
            minutes = float(r.minutes or 0)
            side = "home" if team == int(f.home_team_api_id) else "away"
            t_sh, t_so = _side_value(f.stats_json, side, "shots"), _side_value(f.stats_json, side, "sot")
            if minutes <= 0 or t_sh is None or t_so is None:
                continue
            vals = (minutes, float(r.shots_total or 0), float(r.shots_on or 0), t_sh * minutes / 90.0, t_so * minutes / 90.0)
            player[pid].append((f.match_date, vals))
            role[(f.league_code, pos)].append((f.match_date, vals))
        self.player = _logs(player, 5)
        self.role = _logs(role, 5)
        self.league = _logs(league, 3)
        self.lineups = {k: v for k, v in lineups.items() if len(v) >= 10}
        games: dict[int, list[tuple[date, int]]] = defaultdict(list)
        for fid, team in self.lineups:
            games[team].append((fixtures[fid].match_date, fid))
        self.team_games = {t: sorted(v) for t, v in games.items()}

    def share(self, player: int, pos: str, league: str, day: date, stat: str) -> float:
        si, ei = (1, 3) if stat == "shots" else (2, 4)
        role = self.role.get((league, pos))
        rv = role.before(day) if role else (0.0,) * 5
        role_share = rv[si] / rv[ei] if rv[ei] > 0 else 0.0
        lg = self.league.get(league)
        n, sh, so = lg.before(day) if lg else (0.0, 0.0, 0.0)
        team_mean = ((sh if stat == "shots" else so) / n) if n > 0 else 0.0
        k_exp = K_MATCHES * team_mean
        pl = self.player.get(player)
        pv = pl.before(day) if pl else (0.0,) * 5
        den = pv[ei] + k_exp
        return (pv[si] + k_exp * role_share) / den if den > 0 else 0.0

    def weight_of(self, starters: list[tuple[int, str]], league: str, day: date, stat: str, minutes: PlayerModel) -> float:
        return sum(self.share(p, pos, league, day, stat) * minutes.expected_minutes(p, day) / 90.0 for p, pos in starters if pos != "G")

    def lineup_weight(self, fid: int, team: int, day: date, stat: str, minutes: PlayerModel) -> float | None:
        starters = self.lineups.get((fid, team))
        if not starters:
            return None
        return self.weight_of(starters, self.fixtures[fid].league_code, day, stat, minutes)

    def ratio_for(self, starters: list[tuple[int, str]], team: int, league: str, day: date, stat: str, minutes: PlayerModel) -> float | None:
        """S_solito / S_oggi per una formazione data (dal vivo: quella ufficiale di oggi), limitato."""
        today = self.weight_of(starters, league, day, stat, minutes)
        prev = [g for d, g in (self.team_games.get(team) or []) if d < day][-REF_MATCHES:]
        if not today or len(prev) < MIN_PREV:
            return None
        usual = [self.lineup_weight(g, team, day, stat, minutes) for g in prev]
        usual = [u for u in usual if u]
        if len(usual) < MIN_PREV:
            return None
        return max(RATIO_CLAMP[0], min(RATIO_CLAMP[1], (sum(usual) / len(usual)) / today))

    def lineup_ratio(self, fid: int, team: int, day: date, stat: str, minutes: PlayerModel) -> float | None:
        """S_solito / S_oggi, limitato; None senza abbastanza formazioni precedenti."""
        starters = self.lineups.get((fid, team))
        if not starters:
            return None
        return self.ratio_for(starters, team, self.fixtures[fid].league_code, day, stat, minutes)


def _variants() -> list[tuple[str, float | None]]:
    names = ["A"] + [f"SL{b}" for b in BETAS]
    return [(v, r) for v in names for r in DISPERSIONS]


def _lam(sample: dict[str, Any], stat: str, variant: str) -> float:
    if variant == "A":
        return sample[f"lamA_{stat}"]
    beta = float(variant[2:])
    return sample[f"lamS_{stat}"] * sample[f"ratio_{stat}"] ** beta


def _logloss(p: float, y: bool) -> float:
    return -math.log(p if y else 1.0 - p)


def build_samples(model: PlayerModel, share: ShareModel, hist: Any, date_from: date = TUNE_FROM, date_to: date = TEST_TO) -> list[dict[str, Any]]:
    from app.services.cecchino_v5.playable import breakdown

    out: list[dict[str, Any]] = []
    team_cache: dict[tuple[int, str], Any] = {}
    ratio_cache: dict[tuple[int, int, str], float | None] = {}
    for fid, f in share.fixtures.items():
        day = f.match_date
        if day < date_from or day > date_to:
            continue
        exp = {}
        for stat in STATS:
            if (fid, stat) not in team_cache:
                team_cache[(fid, stat)] = breakdown(hist, stat, division=f.league_code, day=day, home=f.home, away=f.away, referee=f.referee)
            exp[stat] = team_cache[(fid, stat)]
        if any(b is None for b in exp.values()):
            continue
        for side, team, opp in (("home", int(f.home_team_api_id), f.away), ("away", int(f.away_team_api_id), f.home)):
            starters = share.lineups.get((fid, team))
            if not starters:
                continue
            ratios = {}
            for stat in STATS:
                key = (fid, team, stat)
                if key not in ratio_cache:
                    ratio_cache[key] = share.lineup_ratio(fid, team, day, stat, model)
                ratios[stat] = ratio_cache[key]
            if any(r is None for r in ratios.values()):
                continue
            for pid, pos in starters:
                if pos == "G" or model.prior_minutes(pid, day) < MIN_PRIOR_MINUTES:
                    continue
                row = share.rows.get((fid, pid))
                s = {"fid": fid, "team": team, "player": pid, "side": side, "part": "tune" if day < TEST_FROM else "test",
                     "y_shots": float(row.shots_total or 0), "y_sot": float(row.shots_on or 0)}
                for stat in STATS:
                    dyn = hist.dynamic.get(stat)
                    d_opp = dyn.strength(opp, day)[1] if dyn is not None else 1.0
                    e_team = getattr(exp[stat], side)
                    s[f"lamA_{stat}"] = model.lam(pid, pos, f.league_code, day, stat) * d_opp
                    s[f"lamS_{stat}"] = share.share(pid, pos, f.league_code, day, stat) * e_team * model.expected_minutes(pid, day) / 90.0
                    s[f"ratio_{stat}"] = ratios[stat]
                    s[f"team_exp_{stat}"] = e_team
                    s[f"team_act_{stat}"] = _side_value(f.stats_json, side, stat)
                out.append(s)
    return out


def _evaluate(rows: list[dict[str, Any]], stat: str, k: int, variant: str, r: float | None) -> dict[str, Any]:
    pairs = [(prob_at_least(_lam(x, stat, variant), k, r), x[f"y_{stat}"] >= k, x["fid"]) for x in rows]
    n = len(pairs) or 1
    play = [(p, y) for p, y, _ in pairs if p >= PLAY_FROM]
    return {
        "variant": variant,
        "dispersion": r,
        "n": len(pairs),
        "logloss": round(sum(_logloss(p, y) for p, y, _ in pairs) / n, 5),
        "calibration": _calibration([(p, y) for p, y, _ in pairs]),
        "play_p50": {"n": len(play), "p": round(sum(p for p, _ in play) / len(play), 4) if play else None,
                     "won": round(sum(1 for _, y in play if y) / len(play), 4) if play else None},
        "_pairs": pairs,
    }


def _gain_ci(chosen: list[tuple[float, bool, int]], base: list[tuple[float, bool, int]]) -> list[float]:
    by_fix: dict[int, float] = defaultdict(float)
    for (p, y, fid), (pb, _, _) in zip(chosen, base):
        by_fix[fid] += _logloss(pb, y) - _logloss(p, y)
    vals = list(by_fix.values())
    if not vals:
        return [0.0, 0.0]
    rng = random.Random(SEED)
    means = sorted(sum(vals[rng.randrange(len(vals))] for _ in vals) / len(vals) for _ in range(BOOTSTRAP))
    return [round(means[int(0.025 * BOOTSTRAP)], 5), round(means[int(0.975 * BOOTSTRAP) - 1], 5)]


def _team_effect(samples: list[dict[str, Any]], stat: str) -> dict[str, Any]:
    """Seconda meta': tiri della squadra attesi dalla V5 contro veri, con e senza assenze pesanti."""
    seen: dict[tuple[int, int], tuple[float, float, float]] = {}
    for s in samples:
        if s["part"] == "test" and s[f"team_act_{stat}"] is not None:
            seen[(s["fid"], s["team"])] = (s[f"ratio_{stat}"], s[f"team_exp_{stat}"], s[f"team_act_{stat}"])
    out = {}
    for name, cond in (("assenze_pesanti", lambda r: r >= HEAVY_ABSENCE), ("formazione_solita", lambda r: r < HEAVY_ABSENCE)):
        group = [v for v in seen.values() if cond(v[0])]
        if group:
            exp_m = sum(g[1] for g in group) / len(group)
            act_m = sum(g[2] for g in group) / len(group)
            out[name] = {"team_matches": len(group), "expected": round(exp_m, 3), "actual": round(act_m, 3),
                         "actual_over_expected": round(act_m / exp_m, 4) if exp_m else None}
    return out


def run_exam() -> dict[str, Any]:
    from app.services.audit.readonly import readonly_session
    from app.services.cecchino_v5.model import load_history

    t0 = time.time()
    gen = readonly_session()
    db = next(gen)
    try:
        hist = load_history(db, since=date(2021, 7, 1), with_v4=True, dynamic=True)
        fixtures, rows = _load(db)
    finally:
        gen.close()
    model = PlayerModel(rows, fixtures)
    share = ShareModel(rows, fixtures)
    samples = build_samples(model, share, hist)
    tune = [s for s in samples if s["part"] == "tune"]
    test = [s for s in samples if s["part"] == "test"]

    markets: dict[str, Any] = {}
    for market, (stat, k) in MARKETS.items():
        tuning = [_evaluate(tune, stat, k, v, r) for v, r in _variants()]
        best = min(tuning, key=lambda e: e["logloss"])
        chosen = _evaluate(test, stat, k, best["variant"], best["dispersion"])
        base = _evaluate(test, stat, k, "A", None)
        play = chosen["play_p50"]
        checks = {
            "ece_within_3pt": chosen["calibration"]["ece"] <= MAX_GAP,
            "play_hits_within_3pt": play["n"] >= MIN_PLAY_N and play["won"] is not None and play["won"] >= play["p"] - MAX_GAP,
        }
        markets[market] = {
            "tuning": sorted(({kk: vv for kk, vv in e.items() if kk not in ("_pairs", "calibration")} for e in tuning), key=lambda e: e["logloss"])[:6],
            "chosen": {"variant": best["variant"], "dispersion": best["dispersion"]},
            "test": {kk: vv for kk, vv in chosen.items() if kk != "_pairs"},
            "test_baseline_A": {kk: vv for kk, vv in base.items() if kk not in ("_pairs", "calibration")},
            "gain_vs_A_ci95": _gain_ci(chosen["_pairs"], base["_pairs"]),
            "checks": checks,
            "passed": all(checks.values()),
        }
    return {
        "exam": EXAM_VERSION,
        "season": SEASON_LABEL,
        "windows": {"tune": [str(TUNE_FROM), str(TEST_FROM)], "test": [str(TEST_FROM), str(TEST_TO)]},
        "params": {"k_matches": K_MATCHES, "ref_matches": REF_MATCHES, "ratio_clamp": RATIO_CLAMP, "betas": BETAS,
                   "dispersions": DISPERSIONS, "play_from": PLAY_FROM, "min_play_n": MIN_PLAY_N, "max_gap": MAX_GAP},
        "samples": {"tune": len(tune), "test": len(test)},
        "markets": markets,
        "team_effect_test": {stat: _team_effect(samples, stat) for stat in STATS},
        "seconds": round(time.time() - t0, 1),
    }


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
                    logger.exception("esame M1 motore giocatori fallito")
                    with _lock:
                        _state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name="v5-m1-engine", daemon=True).start()
        return dict(_state)
