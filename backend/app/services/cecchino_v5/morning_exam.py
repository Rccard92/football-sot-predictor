"""Esame C3 — giocatori al mattino, senza formazione ufficiale (docs/v5/esami/C3_GIOCATORI_MATTINO_PREREGISTRAZIONE.md).

Formazione del mattino = titolari dell'ultima partita di campionato della squadra nei dati (solo il passato).
Candidati: non portieri con almeno 450 minuti. Gruppo "fisso" se titolare nelle ultime 3 partite della squadra.
Per gruppo, sulla sola prima meta' (01/10-08/11/2026): quota titolare s, quota dalla panchina b, minuti medi dalla
panchina m. p = [s * P(>=1 | lambda) + b * P(>=1 | lambda * m / minuti attesi)] / (s + b): chi non gioca e' rimborsato.
Linee: p >= 60%, al massimo 8 per partita. Giudizio una volta sulla seconda meta' (09/11-04/12/2026). Nessuna quota.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from datetime import date
from typing import Any

from app.services.cecchino_v5.lineup_exam import SEASON_LABEL, TEST_FROM, TEST_TO, TUNE_FROM, _load
from app.services.cecchino_v5.player_exam import MIN_PRIOR_MINUTES, PlayerModel, _calibration, poisson_at_least

logger = logging.getLogger(__name__)

EXAM_VERSION = "v5_c3_mattino_20261205"
FIXED_LAST = 3  # titolare nelle ultime 3 partite della squadra = gruppo "fisso"
MIN_P = 0.60
MAX_PER_MATCH = 8
MAX_GAP = 0.03
MIN_LINES = 300
GROUPS = ("fisso", "altro")
_lock = threading.Lock()
_state: dict[str, Any] = {"status": "idle"}


class MorningIndex:
    """Formazioni passate per squadra: chi ha giocato, chi era titolare, solo partite prima del giorno richiesto."""

    def __init__(self, rows: list[Any], fixtures: dict[int, Any]) -> None:
        self.fixtures = fixtures
        lineups: dict[tuple[int, int], list[tuple[int, str]]] = defaultdict(list)
        self.played: dict[tuple[int, int], tuple[float, float, bool]] = {}  # (partita, giocatore) -> minuti, tiri, titolare
        for r in rows:
            if r.fixture_id not in fixtures:
                continue
            pid = int(r.player_api_id)
            self.played[(r.fixture_id, pid)] = (float(r.minutes or 0), float(r.shots_total or 0), bool(r.started))
            if r.started:
                lineups[(r.fixture_id, int(r.team_api_id))].append((pid, (r.position or "M")[:1].upper()))
        self.lineups = {k: v for k, v in lineups.items() if len(v) >= 10}
        games: dict[int, list[tuple[date, int]]] = defaultdict(list)
        for fid, team in self.lineups:
            games[team].append((fixtures[fid].match_date, fid))
        self.team_games = {t: sorted(v) for t, v in games.items()}

    def previous(self, team: int, day: date, n: int) -> list[int]:
        return [fid for d, fid in (self.team_games.get(team) or []) if d < day][-n:]

    def candidates(self, team: int, day: date) -> list[tuple[int, str, str]]:
        """(giocatore, ruolo, gruppo) dai titolari dell'ultima partita della squadra; vuoto senza partite precedenti."""
        prev = self.previous(team, day, FIXED_LAST)
        if not prev:
            return []
        last = self.lineups[(prev[-1], team)]
        out = []
        for pid, pos in last:
            if pos == "G":
                continue
            fixed = len(prev) == FIXED_LAST and all(any(p == pid for p, _ in self.lineups[(f, team)]) for f in prev)
            out.append((pid, pos, "fisso" if fixed else "altro"))
        return out

    def outcome(self, fid: int, pid: int) -> tuple[str, float, float]:
        """("titolare" | "panchina" | "non_gioca", minuti, tiri) nella partita."""
        minutes, shots, started = self.played.get((fid, pid), (0.0, 0.0, False))
        if minutes <= 0:
            return "non_gioca", 0.0, 0.0
        return ("titolare" if started else "panchina"), minutes, shots


def morning_p(lam_start: float, exp_min: float, rates: dict[str, float]) -> float | None:
    s, b, m = rates.get("start", 0.0), rates.get("bench", 0.0), rates.get("bench_minutes", 0.0)
    if s + b <= 0:
        return None
    p_start = poisson_at_least(lam_start, 1)
    p_bench = poisson_at_least(lam_start * m / max(exp_min, 1.0), 1)
    return (s * p_start + b * p_bench) / (s + b)


def _def_opp(hist: Any, opp: str | None, day: date) -> float:
    dyn = (getattr(hist, "dynamic", None) or {}).get("shots")
    if dyn is None or not opp:
        return 1.0
    return float(dyn.strength(opp, day)[1])


def _team_sides(f: Any) -> list[tuple[int, str | None]]:
    """(squadra, nome avversaria per la forza dinamica)."""
    return [(int(f.home_team_api_id), f.away), (int(f.away_team_api_id), f.home)]


def measure_rates(idx: MorningIndex, model: PlayerModel, start: date, end: date) -> dict[str, dict[str, float]]:
    counts = {g: {"n": 0, "start": 0, "bench": 0, "none": 0, "bench_min": 0.0} for g in GROUPS}
    for fid, f in idx.fixtures.items():
        day = f.match_date
        if day < start or day >= end:
            continue
        for team, _ in _team_sides(f):
            if (fid, team) not in idx.lineups:
                continue
            for pid, _, group in idx.candidates(team, day):
                if model.prior_minutes(pid, day) < MIN_PRIOR_MINUTES:
                    continue
                kind, minutes, _ = idx.outcome(fid, pid)
                c = counts[group]
                c["n"] += 1
                if kind == "titolare":
                    c["start"] += 1
                elif kind == "panchina":
                    c["bench"] += 1
                    c["bench_min"] += minutes
                else:
                    c["none"] += 1
    rates = {}
    for g, c in counts.items():
        n = max(1, c["n"])
        rates[g] = {
            "n": c["n"],
            "start": round(c["start"] / n, 4),
            "bench": round(c["bench"] / n, 4),
            "none": round(c["none"] / n, 4),
            "bench_minutes": round(c["bench_min"] / max(1, c["bench"]), 1),
        }
    return rates


def morning_entries(
    idx: MorningIndex, model: PlayerModel, hist: Any, rates: dict[str, dict[str, float]], start: date, end: date
) -> list[dict[str, Any]]:
    """Ogni candidato del mattino con probabilita', esito e se C2 l'avrebbe dato con la formazione ufficiale."""
    out = []
    for fid, f in idx.fixtures.items():
        day = f.match_date
        if day < start or day > end:
            continue
        for team, opp in _team_sides(f):
            if (fid, team) not in idx.lineups:
                continue  # senza formazione e giocatori della partita non si puo' chiudere l'esito
            d_opp = _def_opp(hist, opp, day)
            for pid, pos, group in idx.candidates(team, day):
                if model.prior_minutes(pid, day) < MIN_PRIOR_MINUTES:
                    continue
                lam = model.lam(pid, pos, f.league_code, day, "shots") * d_opp
                p = morning_p(lam, model.expected_minutes(pid, day), rates[group])
                if p is None:
                    continue
                kind, _, shots = idx.outcome(fid, pid)
                out.append({"fid": fid, "player": pid, "group": group, "p": p, "p_official": poisson_at_least(lam, 1),
                            "kind": kind, "y": None if kind == "non_gioca" else shots >= 1})
    return out


def official_lines(idx: MorningIndex, model: PlayerModel, hist: Any, fid: int) -> set[int]:
    """Giocatori che C2 avrebbe dato con la formazione ufficiale (>= 60%, al massimo 8)."""
    f = idx.fixtures[fid]
    day = f.match_date
    pool = []
    for team, opp in _team_sides(f):
        d_opp = _def_opp(hist, opp, day)
        for pid, pos in idx.lineups.get((fid, team)) or []:
            if pos == "G" or model.prior_minutes(pid, day) < MIN_PRIOR_MINUTES:
                continue
            p = poisson_at_least(model.lam(pid, pos, f.league_code, day, "shots") * d_opp, 1)
            if p >= MIN_P:
                pool.append((p, pid))
    pool.sort(reverse=True)
    return {pid for _, pid in pool[:MAX_PER_MATCH]}


def pick_lines(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_fix: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for e in entries:
        if e["p"] >= MIN_P:
            by_fix[e["fid"]].append(e)
    lines = []
    for items in by_fix.values():
        items.sort(key=lambda e: e["p"], reverse=True)
        lines.extend(items[:MAX_PER_MATCH])
    return lines


def summarize(lines: list[dict[str, Any]]) -> dict[str, Any]:
    closed = [e for e in lines if e["y"] is not None]
    n = len(closed)
    return {
        "lines": len(lines),
        "closed": n,
        "void_pct": round(1 - n / len(lines), 4) if lines else None,
        "started_pct": round(sum(1 for e in lines if e["kind"] == "titolare") / len(lines), 4) if lines else None,
        "p": round(sum(e["p"] for e in closed) / n, 4) if n else None,
        "won": round(sum(1 for e in closed if e["y"]) / n, 4) if n else None,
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
    idx = MorningIndex(rows, fixtures)

    rates = measure_rates(idx, model, TUNE_FROM, TEST_FROM)
    tune_lines = pick_lines(morning_entries(idx, model, hist, rates, TUNE_FROM, date.fromordinal(TEST_FROM.toordinal() - 1)))
    test_entries = morning_entries(idx, model, hist, rates, TEST_FROM, TEST_TO)
    test_lines = pick_lines(test_entries)
    summary = summarize(test_lines)
    calib = _calibration([(e["p"], bool(e["y"])) for e in test_entries if e["y"] is not None])

    official_cache: dict[int, set[int]] = {}
    overlap = 0
    for e in test_lines:
        if e["fid"] not in official_cache:
            official_cache[e["fid"]] = official_lines(idx, model, hist, e["fid"])
        overlap += e["player"] in official_cache[e["fid"]]
    official_total = sum(len(v) for v in official_cache.values())

    checks = {
        "lines_at_least_300": summary["closed"] >= MIN_LINES,
        "won_within_3pt": summary["won"] is not None and summary["won"] >= summary["p"] - MAX_GAP,
        "ece_within_3pt": calib["ece"] <= MAX_GAP,
    }
    return {
        "exam": EXAM_VERSION,
        "season": SEASON_LABEL,
        "windows": {"tune": [str(TUNE_FROM), str(TEST_FROM)], "test": [str(TEST_FROM), str(TEST_TO)]},
        "params": {"fixed_last": FIXED_LAST, "min_p": MIN_P, "max_per_match": MAX_PER_MATCH, "max_gap": MAX_GAP,
                   "min_lines": MIN_LINES, "min_prior_minutes": MIN_PRIOR_MINUTES},
        "rates_tune": rates,
        "tune": summarize(tune_lines),
        "test": summary,
        "test_by_group": {g: summarize([e for e in test_lines if e["group"] == g]) for g in GROUPS},
        "test_calibration_all_candidates": calib,
        "test_matches_with_lines": len({e["fid"] for e in test_lines}),
        "overlap_with_official": {"morning_lines_also_official": overlap, "morning_lines": len(test_lines),
                                  "official_lines_same_matches": official_total},
        "checks": checks,
        "passed": all(checks.values()),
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
                    logger.exception("esame C3 mattino fallito")
                    with _lock:
                        _state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name="v5-c3-morning", daemon=True).start()
        return dict(_state)
