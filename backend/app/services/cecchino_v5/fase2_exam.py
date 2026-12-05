"""Esame V5 fase 2 (docs/v5/esami/FASE2_FORZA_DINAMICA_PREREGISTRAZIONE.md). Sola lettura, sul server.

Parte A: forza dinamica delle squadre contro la Base (media delle ultime 30 partite) su tiri, tiri in porta, angoli
e cartellini; sviluppo 2023/24-2024/25, esame 2025/26.
Parte B: linee giocabili (probabilita' tarata >= 70%, la piu' alta in quota) e loro taratura nel 2025/26; profitto
sulle quote del mattino V4 registrate (20/09-04/12/2026) come misura.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import defaultdict
from dataclasses import replace
from datetime import date
from typing import Any

from app.services.cecchino_v4.selection.settlement import LOST, WON, settle
from app.services.cecchino_v5.constants import STAT_SPECIALIST_BY_KEY, VALID_LINES, StatSpecialist
from app.services.cecchino_v5.dynamic import DynParams, build_dynamic, nb_cdf
from app.services.cecchino_v5.model import History, HistMatch, expected_counts, load_history

logger = logging.getLogger(__name__)

EXAM_VERSION = "v5_fase2_exam_20261205"
PREREGISTRATION = "docs/v5/esami/FASE2_FORZA_DINAMICA_PREREGISTRAZIONE.md"
STAT_KEYS = {"shots": "tiri", "sot": "tiri_porta", "corners": "angoli", "cards": "cartellini"}
LINES: dict[str, dict[str, tuple[float, ...]]] = {
    "shots": {"total": (22.5, 24.5, 26.5), "home": (11.5, 13.5), "away": (9.5, 11.5)},
    "sot": {"total": (7.5, 8.5, 9.5), "home": (3.5, 4.5), "away": (2.5, 3.5)},
    "corners": {"total": (8.5, 9.5, 10.5, 11.5), "home": (4.5, 5.5), "away": (3.5, 4.5)},
    "cards": {"total": (3.5, 4.5, 5.5), "home": (1.5, 2.5), "away": (1.5, 2.5)},
}
GRID = tuple(DynParams(h, k, a) for h in (6.0, 12.0, 24.0) for k in (5.0, 10.0, 20.0) for a in (False, True))
DEV = (2023, 2024)
EXAM = 2025
MIN_PRIOR = 5
R_MIN, R_MAX = 5.0, 500.0
THRESHOLD = 0.70
INFO_THRESHOLDS = (0.65, 0.70, 0.75, 0.80)
MIN_QUOTA = 1.20
CAL_SMOOTH = 20.0
MIN_SELECTED = 200
MAX_GAP_PTS = 3.0
BAND_MIN = 100
BAND_MAX_GAP_PTS = 5.0
SIDES = ("total", "home", "away")
Exp = tuple[float, float] | None


def stat_spec(stat: str) -> StatSpecialist:
    """Specialista dal vivo senza gol attesi (gamma = 0): l'esame confronta solo i modi di misurare la forza."""
    if stat == "shots":
        base = STAT_SPECIALIST_BY_KEY.get("tiri") or StatSpecialist("tiri", "Tiri totali", "shots", "osservazione", 20.0, 0.0, 0.0, 17.5, 76.54)
    else:
        base = STAT_SPECIALIST_BY_KEY[STAT_KEYS[stat]]
    return replace(base, gamma=0.0)


def eligible(matches: list[HistMatch], seasons: tuple[int, ...]) -> list[HistMatch]:
    """Partite delle stagioni con entrambe le squadre ad almeno 5 partite precedenti nella stagione e nel campionato."""
    played: dict[tuple[str, int, str], int] = defaultdict(int)
    out = []
    for m in sorted(matches, key=lambda x: x.day):
        if m.season in seasons and played[(m.division, m.season, m.home)] >= MIN_PRIOR and played[(m.division, m.season, m.away)] >= MIN_PRIOR:
            out.append(m)
        played[(m.division, m.season, m.home)] += 1
        played[(m.division, m.season, m.away)] += 1
    return out


def expectations(hist: History, spec: StatSpecialist, matches: list[HistMatch]) -> list[Exp]:
    out: list[Exp] = []
    for m in matches:
        e = expected_counts(
            hist, spec, division=m.division, day=m.day, home=m.home, away=m.away,
            lambda_home=None, lambda_away=None, referee=m.referee,
        )
        out.append((e.home, e.away) if e is not None else None)
    return out


def dispersion(matches: list[HistMatch], exps: list[Exp], stat: str) -> tuple[float, float]:
    """(r squadra, r totale) con r = somma mu^2 / somma((x - mu)^2 - mu)."""
    acc = {"team": [0.0, 0.0], "total": [0.0, 0.0]}
    for m, e in zip(matches, exps):
        if e is None or stat not in m.values:
            continue
        xh, xa = m.values[stat]
        for mu, x, kind in ((e[0], xh, "team"), (e[1], xa, "team"), (e[0] + e[1], xh + xa, "total")):
            acc[kind][0] += mu * mu
            acc[kind][1] += (x - mu) ** 2 - mu
    out = []
    for kind in ("team", "total"):
        num, den = acc[kind]
        out.append(min(R_MAX, max(R_MIN, num / den)) if den > 0 else R_MAX)
    return out[0], out[1]


def _side_values(m: HistMatch, e: tuple[float, float], stat: str) -> dict[str, tuple[float, float]]:
    xh, xa = m.values[stat]
    return {"total": (e[0] + e[1], xh + xa), "home": (e[0], xh), "away": (e[1], xa)}


def match_logloss(m: HistMatch, e: Exp, stat: str, r: tuple[float, float]) -> float | None:
    """Log-loss media della partita sulle linee dichiarate (over), None se manca l'attesa."""
    if e is None or stat not in m.values:
        return None
    total, n = 0.0, 0
    for side, (mu, x) in _side_values(m, e, stat).items():
        lines = LINES[stat][side]
        cdf = nb_cdf(mu, r[1] if side == "total" else r[0], int(max(lines)))
        for line in lines:
            p = min(0.99, max(0.01, 1.0 - cdf[int(line)]))
            total -= math.log(p if x > line else 1.0 - p)
            n += 1
    return total / n if n else None


def _mean(xs: list[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def paired(base: list[float | None], other: list[float | None]) -> dict[str, Any]:
    """Differenza per partita base - altro (positivo = l'altro sbaglia meno), media e forbice al 90%."""
    d = [b - o for b, o in zip(base, other) if b is not None and o is not None]
    if len(d) < 2:
        return {"n": len(d)}
    mean = sum(d) / len(d)
    sd = math.sqrt(sum((x - mean) ** 2 for x in d) / (len(d) - 1))
    half = 1.645 * sd / math.sqrt(len(d))
    return {"n": len(d), "mean": round(mean, 6), "lo90": round(mean - half, 6), "hi90": round(mean + half, 6)}


# --- parte B: taratura e linee giocabili ------------------------------------------------------------------------------
def all_lines(stat: str, side: str) -> list[float]:
    lo, hi = VALID_LINES[(stat, side)]
    return [lo + i for i in range(int(round(hi - lo)) + 1)]


def line_probs(mu: float, r: float, lines: list[float]) -> dict[tuple[float, str], float]:
    cdf = nb_cdf(mu, r, int(max(lines)))
    out: dict[tuple[float, str], float] = {}
    for line in lines:
        p_over = max(0.0, min(1.0, 1.0 - cdf[int(line)]))
        out[(line, "over")] = p_over
        out[(line, "under")] = 1.0 - p_over
    return out


def calibrate(bins: dict[int, list[int]], p: float) -> float:
    b = min(19, max(0, int(p / 0.05)))
    n, w = bins.get(b, [0, 0])
    return (w + CAL_SMOOTH * (0.05 * b + 0.025)) / (n + CAL_SMOOTH)


def build_bins(matches: list[HistMatch], exps: list[Exp], stat: str, r: tuple[float, float]) -> dict[str, dict[int, list[int]]]:
    """Per lato: fascia di probabilita' grezza -> [linee, vinte] su tutte le linee ammesse, over e under."""
    bins: dict[str, dict[int, list[int]]] = {s: defaultdict(lambda: [0, 0]) for s in SIDES}
    for m, e in zip(matches, exps):
        if e is None or stat not in m.values:
            continue
        for side, (mu, x) in _side_values(m, e, stat).items():
            lines = all_lines(stat, side)
            for (line, direction), p in line_probs(mu, r[1] if side == "total" else r[0], lines).items():
                hit = x > line if direction == "over" else x < line
                cell = bins[side][min(19, max(0, int(p / 0.05)))]
                cell[0] += 1
                cell[1] += int(hit)
    return {s: dict(v) for s, v in bins.items()}


def pick_playable(cal: dict[tuple[float, str], float], threshold: float = THRESHOLD) -> tuple[float, str, float] | None:
    """La linea con la probabilita' tarata piu' bassa fra quelle >= soglia (la piu' alta in quota)."""
    ok = [(p, line, d) for (line, d), p in cal.items() if p >= threshold]
    if not ok:
        return None
    p, line, d = min(ok, key=lambda t: (t[0], t[1]))
    return line, d, p


def playable_summary(rows: list[tuple[float, bool]]) -> dict[str, Any]:
    if not rows:
        return {"n": 0}
    n = len(rows)
    p_mean = sum(p for p, _ in rows) / n
    freq = sum(1 for _, h in rows if h) / n
    bands: dict[str, dict[str, Any]] = {}
    for lo in (0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95):
        sel = [(p, h) for p, h in rows if lo <= p < lo + 0.05]
        if sel:
            pm = sum(p for p, _ in sel) / len(sel)
            fr = sum(1 for _, h in sel if h) / len(sel)
            bands[f"{int(lo * 100)}-{int(lo * 100) + 5}"] = {"n": len(sel), "p_pct": round(100 * pm, 1), "freq_pct": round(100 * fr, 1), "gap_pts": round(100 * (pm - fr), 1)}
    return {"n": n, "p_pct": round(100 * p_mean, 1), "freq_pct": round(100 * freq, 1), "gap_pts": round(100 * (p_mean - freq), 1), "bands": bands}


def playable_checks(s: dict[str, Any]) -> dict[str, bool]:
    bands_ok = all(abs(b["gap_pts"]) <= BAND_MAX_GAP_PTS for b in (s.get("bands") or {}).values() if b["n"] >= BAND_MIN)
    return {
        "1_almeno_200_linee": s.get("n", 0) >= MIN_SELECTED,
        "2_scarto_medio_entro_3_punti": s.get("n", 0) > 0 and abs(s["gap_pts"]) <= MAX_GAP_PTS,
        "3_fasce_entro_5_punti": s.get("n", 0) > 0 and bands_ok,
    }


def _roi(rows: list[tuple[float, bool]]) -> dict[str, Any]:
    if not rows:
        return {"n": 0}
    n = len(rows)
    profit = sum((q - 1.0) if won else -1.0 for q, won in rows)
    return {
        "n": n,
        "win_pct": round(100.0 * sum(1 for _, w in rows if w) / n, 1),
        "avg_quota": round(sum(q for q, _ in rows) / n, 3),
        "profit": round(profit, 2),
        "roi_pct": round(100.0 * profit / n, 1),
    }


# --- esame -----------------------------------------------------------------------------------------------------------
def run_exam() -> dict[str, Any]:
    from app.services.audit.readonly import readonly_session
    from app.services.cecchino_v5 import stat_v2_exam as v2

    t0 = time.time()
    gen = readonly_session()
    db = next(gen)
    try:
        hist = load_history(db, since=date(2021, 7, 1))
    finally:
        gen.close()
    evaluated = eligible(hist.matches, DEV + (EXAM,))

    part_a: dict[str, Any] = {}
    winners: dict[str, DynParams | None] = {}
    winner_r: dict[str, tuple[float, float]] = {}
    winner_exps: dict[str, list[Exp]] = {}
    for stat in STAT_KEYS:
        spec = stat_spec(stat)
        matches = [m for m in evaluated if stat in m.values]
        dev_mask = [m.season in DEV for m in matches]
        dev_m = [m for m, d in zip(matches, dev_mask) if d]

        def score(exps: list[Exp]) -> tuple[tuple[float, float], list[float | None]]:
            r = dispersion(dev_m, [e for e, d in zip(exps, dev_mask) if d], stat)
            return r, [match_logloss(m, e, stat, r) for m, e in zip(matches, exps)]

        hist.dynamic = {}
        base_exps = expectations(hist, spec, matches)
        base_r, base_ll = score(base_exps)
        variants: dict[str, dict[str, Any]] = {}
        cache: dict[str, tuple[list[Exp], tuple[float, float], list[float | None]]] = {}
        for params in GRID:
            hist.dynamic = {stat: build_dynamic(hist.matches, hist.indexes[stat], stat, params)}
            exps = expectations(hist, spec, matches)
            r, ll = score(exps)
            cache[params.key] = (exps, r, ll)
            dev_ll = _mean([x for x, d in zip(ll, dev_mask) if d and x is not None])
            variants[params.key] = {"dev_logloss": round(dev_ll, 6) if dev_ll is not None else None, "r_team": round(r[0], 2), "r_total": round(r[1], 2)}
        hist.dynamic = {}
        best = min((p for p in GRID if variants[p.key]["dev_logloss"] is not None), key=lambda p: variants[p.key]["dev_logloss"])
        exps, r, ll = cache[best.key]
        exam_base = [x if m.season == EXAM else None for m, x in zip(matches, base_ll)]
        exam_dyn = [x if m.season == EXAM else None for m, x in zip(matches, ll)]
        diff = paired(exam_base, exam_dyn)
        passed = diff.get("n", 0) > 1 and diff["mean"] > 0 and diff["lo90"] > 0
        dev_base = _mean([x for x, d in zip(base_ll, dev_mask) if d and x is not None])
        part_a[stat] = {
            "matches": len(matches),
            "base": {"dev_logloss": round(dev_base, 6) if dev_base is not None else None, "exam_logloss": _round(_mean([x for x in exam_base if x is not None])), "r_team": round(base_r[0], 2), "r_total": round(base_r[1], 2)},
            "variants": variants,
            "chosen_on_dev": best.key,
            "chosen_exam_logloss": _round(_mean([x for x in exam_dyn if x is not None])),
            "exam_base_minus_dynamic": diff,
            "passed": passed,
        }
        winners[stat] = best if passed else None
        winner_r[stat] = r if passed else base_r
        winner_exps[stat] = exps if passed else base_exps
        part_a[stat]["_matches"] = matches  # tolto prima di rispondere

    # parte B: taratura sullo sviluppo, giocabili nell'esame
    part_b: dict[str, Any] = {}
    bins_by_stat: dict[str, dict[str, dict[int, list[int]]]] = {}
    for stat in STAT_KEYS:
        matches = part_a[stat].pop("_matches")
        exps, r = winner_exps[stat], winner_r[stat]
        dev = [(m, e) for m, e in zip(matches, exps) if m.season in DEV]
        bins = build_bins([m for m, _ in dev], [e for _, e in dev], stat, r)
        bins_by_stat[stat] = bins
        picked: dict[float, list[tuple[float, bool]]] = defaultdict(list)
        per_side: dict[str, list[tuple[float, bool]]] = defaultdict(list)
        for m, e in zip(matches, exps):
            if m.season != EXAM or e is None:
                continue
            for side, (mu, x) in _side_values(m, e, stat).items():
                raw = line_probs(mu, r[1] if side == "total" else r[0], all_lines(stat, side))
                cal = {key: calibrate(bins[side], p) for key, p in raw.items()}
                for thr in INFO_THRESHOLDS:
                    pick = pick_playable(cal, thr)
                    if pick is None:
                        continue
                    line, direction, p = pick
                    hit = x > line if direction == "over" else x < line
                    picked[thr].append((p, hit))
                    if thr == THRESHOLD:
                        per_side[side].append((p, hit))
        main = playable_summary(picked[THRESHOLD])
        checks = playable_checks(main)
        part_b[stat] = {
            "model": winners[stat].key if winners[stat] else "base",
            "exam": main,
            "exam_by_side": {s: playable_summary(v) for s, v in per_side.items()},
            "other_thresholds": {f"{int(t * 100)}%": {k: v for k, v in playable_summary(picked[t]).items() if k != "bands"} for t in INFO_THRESHOLDS if t != THRESHOLD},
            "checks": checks,
            "reliable": all(checks.values()),
            "r_team_total": [round(r[0], 2), round(r[1], 2)],
            "calibration_bins": {s: {str(b): v for b, v in sorted(cells.items())} for s, cells in bins.items()},
        }

    # profitto sulle quote del mattino V4 (misura): storico fresco, modello vincitore, taratura dello sviluppo
    gen = readonly_session()
    db = next(gen)
    try:
        hist_live = load_history(db, since=date(2021, 7, 1), with_v4=True)
        fixtures = v2._load_fixtures(db)
        morning, _closing = v2._load_odds(db, [f.id for f in fixtures])
    finally:
        gen.close()
    hist_live.dynamic = {
        stat: build_dynamic(hist_live.matches, hist_live.indexes[stat], stat, p) for stat, p in winners.items() if p is not None
    }
    profit: dict[str, dict[str, list[tuple[float, bool]]]] = {s: {"tutte": [], "valore": [], "senza_valore": []} for s in STAT_KEYS}
    for f in fixtures:
        books = morning.get(f.id)
        if not books:
            continue
        for stat in STAT_KEYS:
            spec = stat_spec(stat)
            e = expected_counts(
                hist_live, spec, division=f.league_code, day=f.match_date, home=f.home_team_history,
                away=f.away_team_history, lambda_home=None, lambda_away=None, referee=f.referee,
            )
            if e is None:
                continue
            r = winner_r[stat]
            for side, mu in (("total", e.home + e.away), ("home", e.home), ("away", e.away)):
                lo, hi = VALID_LINES[(stat, side)]
                offers: list[tuple[float, float, str, str]] = []  # (quota, p tarata, chiave, verso)
                keys = {k for markets, _ in books.values() for k in markets if k.startswith(f"STAT:{stat}:{side}:")}
                lines = sorted({float(k.split(":")[4]) for k in keys if lo <= float(k.split(":")[4]) <= hi})
                if not lines:
                    continue
                raw = line_probs(mu, r[1] if side == "total" else r[0], lines)
                for (line, direction), p in raw.items():
                    key = f"STAT:{stat}:{side}:{direction}:{line:.1f}"
                    q = max((float(b[0].get(key) or 0.0) for b in books.values()), default=0.0)
                    p_cal = calibrate(bins_by_stat[stat][side], p)
                    if q >= MIN_QUOTA and p_cal >= THRESHOLD:
                        offers.append((q, p_cal, key, direction))
                if not offers:
                    continue
                q, p_cal, key, _ = max(offers)
                outcome = settle(key, None, f.stats_json)
                if outcome not in (WON, LOST):
                    continue
                row = (q, outcome == WON)
                profit[stat]["tutte"].append(row)
                profit[stat]["valore" if p_cal * q >= 1.03 else "senza_valore"].append(row)
    profit_out = {s: {k: _roi(v) for k, v in groups.items()} for s, groups in profit.items()}

    return {
        "exam": EXAM_VERSION,
        "preregistration": PREREGISTRATION,
        "history_matches": len(hist.matches),
        "evaluated_matches": len(evaluated),
        "part_a_dynamic_strength": part_a,
        "part_b_playable": part_b,
        "profit_v4_morning_odds": profit_out,
        "winners": {s: (p.key if p else None) for s, p in winners.items()},
        "seconds": round(time.time() - t0, 1),
    }


def _round(x: float | None) -> float | None:
    return round(x, 6) if x is not None else None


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
                    logger.exception("esame V5 fase 2 fallito")
                    with _lock:
                        _state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name="v5-fase2-exam", daemon=True).start()
        return dict(_state)
