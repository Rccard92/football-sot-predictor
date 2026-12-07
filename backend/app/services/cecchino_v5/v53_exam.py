"""Esame V5.3 (docs/v5/esami/V53_PREREGISTRAZIONE.md). Sola lettura, sul server, una volta sola.

Per ogni statistica: scelta delle componenti sullo sviluppo (2023/24-2024/25) in ordine arbitro -> scalino di serie ->
appoggio; giudizio sul 2025/26 contro il modello dal vivo, conferma sul 2026/27, taratura delle linee come nella fase 2.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from dataclasses import replace
from datetime import date
from typing import Any

from app.services.cecchino_v5 import fase2_exam as f2
from app.services.cecchino_v5.model import HistMatch, fill_referees, load_history, v4_referees
from app.services.cecchino_v5.v53 import AUX, STEP_FULL, STEP_HALF, STEP_NONE, Config, V53Model

logger = logging.getLogger(__name__)

EXAM_VERSION = "v5_53_exam_20261207"
PREREGISTRATION = "docs/v5/esami/V53_PREREGISTRAZIONE.md"
SINCE = date(2021, 7, 1)
DEV = (2023, 2024)
EXAM = 2025
CONFIRM = 2026
STEP_SEASONS = (2022, 2023, 2024)
STATS = ("shots", "sot", "corners", "cards")
REF_GRID = tuple((d, s) for d in (0.5, 0.75, 1.0) for s in (10.0, 20.0))
STEP_GRID = (STEP_FULL, STEP_HALF)
THETA_GRID = (0.25, 0.5, 0.75)
Exp = tuple[float, float] | None


def _mean(xs: list[float | None]) -> float | None:
    ys = [x for x in xs if x is not None]
    return sum(ys) / len(ys) if ys else None


def _r6(x: float | None) -> float | None:
    return round(x, 6) if x is not None else None


def choose(base_dev: float, candidates: list[tuple[Any, float | None]]) -> tuple[Any | None, float]:
    """Il candidato con la log-loss di sviluppo piu' bassa, solo se strettamente sotto il punto di partenza."""
    best, best_ll = None, base_dev
    for cand, ll in candidates:
        if ll is not None and ll < best_ll:
            best, best_ll = cand, ll
    return best, best_ll


def season_diff(matches: list[HistMatch], base_ll: list[float | None], other_ll: list[float | None], season: int) -> dict[str, Any]:
    pick = [m.season == season for m in matches]
    return f2.paired([x if p else None for x, p in zip(base_ll, pick)], [x if p else None for x, p in zip(other_ll, pick)])


def bias(matches: list[HistMatch], exps: list[Exp], stat: str, season: int) -> dict[str, Any]:
    """Reale - atteso sul totale della partita: positivo = il modello ne stima troppo pochi."""
    d = [sum(m.values[stat]) - (e[0] + e[1]) for m, e in zip(matches, exps) if m.season == season and e is not None]
    return {"n": len(d), "mean": round(sum(d) / len(d), 3) if d else None}


def verdict(changed: bool, exam: dict[str, Any], confirm: dict[str, Any], reliable: bool) -> dict[str, bool]:
    return {
        "0_cambia_qualcosa": changed,
        "1_esame_2025_26_sopra_zero_al_90": changed and exam.get("n", 0) > 1 and exam["mean"] > 0 and exam["lo90"] > 0,
        "2_conferma_2026_27_non_negativa": changed and confirm.get("n", 0) > 1 and confirm["mean"] >= 0,
        "3_taratura": changed and reliable,
    }


def calibration(matches: list[HistMatch], exps: list[Exp], stat: str, r: tuple[float, float]) -> dict[str, Any]:
    """Fasce sullo sviluppo, linee scelte >= 70% nel 2025/26: stessi controlli della fase 2."""
    dev = [(m, e) for m, e in zip(matches, exps) if m.season in DEV]
    bins = f2.build_bins([m for m, _ in dev], [e for _, e in dev], stat, r)
    picked: list[tuple[float, bool]] = []
    for m, e in zip(matches, exps):
        if m.season != EXAM or e is None:
            continue
        for side, (mu, x) in f2._side_values(m, e, stat).items():
            raw = f2.line_probs(mu, r[1] if side == "total" else r[0], f2.all_lines(stat, side))
            pick = f2.pick_playable({key: f2.calibrate(bins[side], p) for key, p in raw.items()})
            if pick is not None:
                line, direction, p = pick
                picked.append((p, x > line if direction == "over" else x < line))
    summary = f2.playable_summary(picked)
    checks = f2.playable_checks(summary)
    return {
        "exam": summary,
        "checks": checks,
        "reliable": all(checks.values()),
        "calibration_bins": {s: {str(b): v for b, v in sorted(cells.items())} for s, cells in bins.items()},
    }


def examine_stat(model: V53Model, stat: str, evaluated: list[HistMatch], early: list[HistMatch], live_ref: dict[int, str | None]) -> dict[str, Any]:
    matches = [m for m in evaluated if stat in m.values]
    dev_mask = [m.season in DEV for m in matches]
    dev_m = [m for m, d in zip(matches, dev_mask) if d]

    def exps_for(cfg: Config, ms: list[HistMatch]) -> list[Exp]:
        return [
            model.expect(cfg, stat, division=m.division, day=m.day, home=m.home, away=m.away, referee=m.referee, referee_live=live_ref.get(id(m)))
            for m in ms
        ]

    def score(cfg: Config) -> dict[str, Any]:
        exps = exps_for(cfg, matches)
        r = f2.dispersion(dev_m, [e for e, d in zip(exps, dev_mask) if d], stat)
        ll = [f2.match_logloss(m, e, stat, r) for m, e in zip(matches, exps)]
        return {"cfg": cfg, "exps": exps, "r": r, "ll": ll, "dev": _mean([x for x, d in zip(ll, dev_mask) if d])}

    base = score(Config())
    current = base
    stages: list[dict[str, Any]] = []

    def stage(name: str, configs: list[Config]) -> None:
        nonlocal current
        tried = [score(c) for c in configs]
        best, _ = choose(current["dev"], [(t, t["dev"]) for t in tried])
        previous = current
        if best is not None:
            current = best
        stages.append({
            "component": name,
            "start_dev_logloss": _r6(previous["dev"]),
            "tried": {t["cfg"].key: _r6(t["dev"]) for t in tried},
            "chosen": current["cfg"].key if best is not None else "come prima",
            # solo misura: quanto sposta questa componente nell'esame
            "exam_gain_info": season_diff(matches, previous["ll"], current["ll"], EXAM) if best is not None else None,
        })
        model.prune({(stat, current["cfg"].step), (AUX.get(stat, stat), current["cfg"].step)})

    if stat == "cards":
        stage("A arbitro", [replace(current["cfg"], ref_delta=d, ref_shrink=s) for d, s in REF_GRID])
    stage("B scalino di serie", [replace(current["cfg"], step=s) for s in STEP_GRID])
    if stat in AUX:
        stage("C appoggio", [replace(current["cfg"], theta=t) for t in THETA_GRID])

    changed = current["cfg"] != base["cfg"]
    exam = season_diff(matches, base["ll"], current["ll"], EXAM)
    confirm = season_diff(matches, base["ll"], current["ll"], CONFIRM)
    cal = calibration(matches, current["exps"], stat, current["r"]) if changed else {"reliable": False}
    checks = verdict(changed, exam, confirm, bool(cal.get("reliable")))

    # solo misura: partite di inizio stagione (escluse dal giudizio), con la dispersione dello sviluppo
    early_m = [m for m in early if stat in m.values]
    early_base = [f2.match_logloss(m, e, stat, base["r"]) for m, e in zip(early_m, exps_for(base["cfg"], early_m))]
    early_new = [f2.match_logloss(m, e, stat, current["r"]) for m, e in zip(early_m, exps_for(current["cfg"], early_m))] if changed else early_base

    out = {
        "matches": len(matches),
        "base": {"dev_logloss": _r6(base["dev"]), "r_team_total": [round(base["r"][0], 2), round(base["r"][1], 2)]},
        "stages": stages,
        "chosen": current["cfg"].as_dict(),
        "chosen_key": current["cfg"].key,
        "chosen_dev_logloss": _r6(current["dev"]),
        "r_team_total": [round(current["r"][0], 2), round(current["r"][1], 2)],
        "steps": {s: model.steps(s) for s in {stat, AUX.get(stat, stat)}} if current["cfg"].step != STEP_NONE else {},
        "exam_base_minus_v53": exam,
        "confirm_base_minus_v53": confirm,
        "calibration": cal,
        "checks": checks,
        "passed": all(checks.values()),
        "info": {
            "bias_real_minus_expected": {
                str(season): {"base": bias(matches, base["exps"], stat, season), "v53": bias(matches, current["exps"], stat, season)}
                for season in (EXAM, CONFIRM)
            },
            "early_season_base_minus_v53": f2.paired(early_base, early_new),
        },
    }
    model.prune(set())
    return out


def run_exam() -> dict[str, Any]:
    from app.services.audit.readonly import readonly_session

    t0 = time.time()
    gen = readonly_session()
    db = next(gen)
    try:
        hist = load_history(db, since=SINCE, with_v4=True)
        referees = v4_referees(db, SINCE)
    finally:
        gen.close()
    live_cards = hist.indexes["cards"]  # prima di completare gli arbitri: e' l'arbitro "come oggi"
    live_ref = {id(m): m.referee for m in hist.matches}
    filled = fill_referees(hist.matches, referees)
    model = V53Model(hist, live_cards_index=live_cards, step_seasons=STEP_SEASONS)

    seasons = DEV + (EXAM, CONFIRM)
    evaluated = f2.eligible(hist.matches, seasons)
    in_eval = {id(m) for m in evaluated}
    early = [m for m in hist.matches if m.season in (EXAM, CONFIRM) and id(m) not in in_eval]

    kinds: dict[str, int] = defaultdict(int)
    for (_, season), kind in model.entries.items():
        if season in STEP_SEASONS:
            kinds[kind] += 1
    stats = {stat: examine_stat(model, stat, evaluated, early, live_ref) for stat in STATS}
    return {
        "exam": EXAM_VERSION,
        "preregistration": PREREGISTRATION,
        "history_matches": len(hist.matches),
        "evaluated_matches": len(evaluated),
        "early_matches_info": len(early),
        "referees": {"matches_with_referee_before": sum(1 for v in live_ref.values() if v), "filled_from_v4": filled, "known": len(model.refs.days)},
        "entries_used_for_steps": dict(kinds),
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
                    logger.exception("esame V5.3 fallito")
                    with _lock:
                        _state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name="v5-53-exam", daemon=True).start()
        return dict(_state)
