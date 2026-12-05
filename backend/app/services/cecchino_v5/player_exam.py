"""Esame C2 — probabilita' per giocatore (docs/v5/esami/C2_GIOCATORI_PREREGISTRAZIONE.md).

Per ogni titolare (non portiere) del 2026/27 con almeno MIN_PRIOR_MINUTES minuti prima della partita, solo dal passato:
- ritmo per 90 minuti ristretto verso la media del ruolo nel campionato: (somma + K * media ruolo) / (minuti/90 + K);
- minuti attesi da titolare: (minuti da titolare + 2 * 80) / (partite da titolare + 2);
- lambda = ritmo * minuti attesi / 90, variante B moltiplicata per la difesa dell'avversaria (forza dinamica V5);
- P(almeno k) con Poisson(lambda). Mercati: almeno 1 tiro in porta, almeno 1 tiro, almeno 2 tiri.
Variante scelta sulla prima meta' (01/10-08/11/2026), giudizio sulla seconda (09/11-04/12/2026). Nessuna quota.
"""

from __future__ import annotations

import logging
import math
import random
import threading
import time
from collections import defaultdict
from datetime import date
from typing import Any

from app.services.cecchino_v5.lineup_exam import SEASON_LABEL, TEST_FROM, TEST_TO, TUNE_FROM, _before, _cum_logs, _load

logger = logging.getLogger(__name__)

EXAM_VERSION = "v5_c2_giocatori_20261205"
K = 3.0
MIN_PRIOR_MINUTES = 450.0
EXPECTED_MIN_PRIOR = (80.0, 2.0)  # 80 minuti con il peso di 2 partite
MARKETS = {"sot_1": ("sot", 1), "shots_1": ("shots", 1), "shots_2": ("shots", 2)}
PLAY_FROM = 0.60  # linee "da giocare": probabilita' >= 60%
MAX_GAP = 0.03
MIN_PLAY_N = 300
BOOTSTRAP = 1000
SEED = 20261205
_lock = threading.Lock()
_state: dict[str, Any] = {"status": "idle"}


def poisson_at_least(lam: float, k: int) -> float:
    lam = max(lam, 1e-9)
    below = sum(math.exp(-lam) * lam**i / math.factorial(i) for i in range(k))
    return min(1.0 - 1e-6, max(1e-6, 1.0 - below))


class PlayerModel:
    def __init__(self, rows: list[Any], fixtures: dict[int, Any]) -> None:
        stats: dict[int, list[tuple[date, float, float, float]]] = defaultdict(list)
        starts: dict[int, list[tuple[date, float, float, float]]] = defaultdict(list)  # (giorno, minuti, 1, 0)
        roles: dict[tuple[str, str], list[tuple[date, float, float, float]]] = defaultdict(list)
        self.samples: list[dict[str, Any]] = []
        for r in rows:
            f = fixtures.get(r.fixture_id)
            if f is None:
                continue
            minutes = float(r.minutes or 0)
            pos = (r.position or "M")[:1].upper()
            sh, so = float(r.shots_total or 0), float(r.shots_on or 0)
            if minutes > 0:
                stats[int(r.player_api_id)].append((f.match_date, minutes, sh, so))
                roles[(f.league_code, pos)].append((f.match_date, minutes, sh, so))
            if r.started:
                starts[int(r.player_api_id)].append((f.match_date, minutes, 1.0, 0.0))
                if pos != "G":
                    self.samples.append(
                        {"fid": f.id, "day": f.match_date, "league": f.league_code, "player": int(r.player_api_id), "pos": pos,
                         "team": int(r.team_api_id), "shots": sh, "sot": so, "minutes": minutes}
                    )
        self.stats = _cum_logs(stats)
        self.starts = _cum_logs(starts)
        self.roles = _cum_logs(roles)

    def prior_minutes(self, player: int, day: date) -> float:
        return _before(self.stats.get(player), day)[0]

    def lam(self, player: int, pos: str, league: str, day: date, stat: str, *, role_only: bool = False) -> float:
        rm, rs, ro = _before(self.roles.get((league, pos)), day)
        role_rate = ((rs if stat == "shots" else ro) / (rm / 90.0)) if rm > 0 else 0.0
        m, s, o = _before(self.stats.get(player), day)
        rate = role_rate if role_only else ((s if stat == "shots" else o) + K * role_rate) / (m / 90.0 + K)
        return rate * self.expected_minutes(player, day) / 90.0

    def expected_minutes(self, player: int, day: date) -> float:
        """Minuti attesi da titolare: (minuti da titolare + 2 * 80) / (partite da titolare + 2)."""
        sm, sn, _ = _before(self.starts.get(player), day)
        return (sm + EXPECTED_MIN_PRIOR[0] * EXPECTED_MIN_PRIOR[1]) / (sn + EXPECTED_MIN_PRIOR[1])


def _logloss(p: float, y: bool) -> float:
    return -math.log(p if y else 1.0 - p)


def _calibration(pairs: list[tuple[float, bool]]) -> dict[str, Any]:
    bins: dict[int, list[tuple[float, bool]]] = defaultdict(list)
    for p, y in pairs:
        bins[min(9, int(p * 10))].append((p, y))
    table = {}
    gap_w = 0.0
    for b, v in sorted(bins.items()):
        pm = sum(p for p, _ in v) / len(v)
        om = sum(1 for _, y in v if y) / len(v)
        gap_w += abs(om - pm) * len(v)
        table[f"{b / 10:.1f}"] = {"n": len(v), "p": round(pm, 4), "won": round(om, 4)}
    return {"bins": table, "ece": round(gap_w / max(1, len(pairs)), 4)}


def evaluate(rows: list[dict[str, Any]], variant: str) -> dict[str, Any]:
    pairs = [(r[variant], r["y"]) for r in rows]
    n = len(pairs) or 1
    ll = sum(_logloss(p, y) for p, y in pairs) / n
    ll_base = sum(_logloss(r["base"], r["y"]) for r in rows) / n
    play = [(p, y) for p, y in pairs if p >= PLAY_FROM]
    by_fix: dict[int, float] = defaultdict(float)
    for r in rows:
        by_fix[r["fid"]] += _logloss(r["base"], r["y"]) - _logloss(r[variant], r["y"])
    vals = list(by_fix.values())
    rng = random.Random(SEED)
    means = sorted(sum(vals[rng.randrange(len(vals))] for _ in vals) / len(vals) for _ in range(BOOTSTRAP)) if vals else [0.0]
    return {
        "variant": variant,
        "n": len(pairs),
        "logloss": round(ll, 5),
        "logloss_role_baseline": round(ll_base, 5),
        "gain_vs_role_ci95": [round(means[int(0.025 * len(means))], 5), round(means[int(0.975 * len(means)) - 1], 5)],
        "calibration": _calibration(pairs),
        "play_p60": {
            "n": len(play),
            "p": round(sum(p for p, _ in play) / len(play), 4) if play else None,
            "won": round(sum(1 for _, y in play if y) / len(play), 4) if play else None,
        },
    }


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

    data: dict[str, dict[str, list[dict[str, Any]]]] = {m: {"tune": [], "test": []} for m in MARKETS}
    for s in model.samples:
        day = s["day"]
        if day < TUNE_FROM or day > TEST_TO or model.prior_minutes(s["player"], day) < MIN_PRIOR_MINUTES:
            continue
        f = fixtures[s["fid"]]
        is_home = s["team"] == int(f.home_team_api_id)
        opp = f.away if is_home else f.home
        part = "tune" if day < TEST_FROM else "test"
        for market, (stat, k) in MARKETS.items():
            lam_a = model.lam(s["player"], s["pos"], s["league"], day, stat)
            lam_base = model.lam(s["player"], s["pos"], s["league"], day, stat, role_only=True)
            dyn = hist.dynamic.get(stat)
            def_opp = dyn.strength(opp, day)[1] if dyn is not None else 1.0
            data[market][part].append(
                {
                    "fid": s["fid"],
                    "y": s[stat] >= k,
                    "A": poisson_at_least(lam_a, k),
                    "B": poisson_at_least(lam_a * def_opp, k),
                    "base": poisson_at_least(lam_base, k),
                }
            )

    out: dict[str, Any] = {}
    for market in MARKETS:
        tune = {v: evaluate(data[market]["tune"], v) for v in ("A", "B")}
        chosen = min(("A", "B"), key=lambda v: tune[v]["logloss"])
        test = evaluate(data[market]["test"], chosen)
        play = test["play_p60"]
        checks = {
            "ece_within_3pt": test["calibration"]["ece"] <= MAX_GAP,
            "play_hits_within_3pt": play["n"] >= MIN_PLAY_N and play["won"] is not None and play["won"] >= play["p"] - MAX_GAP,
            "beats_role_baseline": test["gain_vs_role_ci95"][0] > 0,
        }
        out[market] = {"tuning": tune, "variant_chosen": chosen, "test": test, "checks": checks, "passed": all(checks.values())}
    return {
        "exam": EXAM_VERSION,
        "season": SEASON_LABEL,
        "windows": {"tune": [str(TUNE_FROM), str(TEST_FROM)], "test": [str(TEST_FROM), str(TEST_TO)]},
        "params": {"K": K, "min_prior_minutes": MIN_PRIOR_MINUTES, "play_from": PLAY_FROM, "max_gap": MAX_GAP, "min_play_n": MIN_PLAY_N},
        "markets": out,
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
                    logger.exception("esame C2 giocatori fallito")
                    with _lock:
                        _state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name="v5-c2-players", daemon=True).start()
        return dict(_state)
