"""Controllo sulla taratura continua delle linee di squadra (docs/v5/esami/TARATURA_CONTINUA_PREREGISTRAZIONE.md).
Sola lettura, sul server, una volta sola.

Stesso modello dal vivo e stesse tabelle: si confronta la taratura a gradini (il valore della fascia di 5 punti) con
quella continua (linea retta fra i centri delle fasce) su 2025/26 (esame) e 2026/27 (conferma), fuori dalle stagioni
con cui le tabelle sono state costruite. Nessuna quota entra nel calcolo.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Callable
from zoneinfo import ZoneInfo

from app.services.cecchino_v5 import fase2_exam as f2
from app.services.cecchino_v5.constants import CONS_EDGE, CONS_MIN_P, CONS_MIN_QUOTA
from app.services.cecchino_v5.dynamic import nb_cdf

logger = logging.getLogger(__name__)

EXAM_VERSION = "v5_taratura_exam_20261208"
PREREGISTRATION = "docs/v5/esami/TARATURA_CONTINUA_PREREGISTRAZIONE.md"
STATS = ("sot", "shots", "corners", "cards")
# 08/12/2026: il primo lancio ha valutato solo i tiri (risultato in TARATURA_CONTINUA_RISULTATO.json). Per le tre
# statistiche della V5.3 l'elenco delle partite era vuoto: dal vivo il modello V5.3 lo lascia andare per non occupare
# memoria (`V53Model.freeze`). Corretto solo il caricamento; il rilancio riguarda solo quelle tre, i tiri non si rifanno.
JUDGED_IN_FIRST_RUN = ("shots",)
EXAM, CONFIRM = 2025, 2026
PICK_MIN, PICK_MAX = CONS_MIN_P, CONS_EDGE / CONS_MIN_QUOTA  # la regola della scheda senza quota del book
PICKS_MIN_N = 200
PICKS_TOL = 0.03
FINE_FROM, FINE_STEP, FINE_BANDS = 0.60, 0.025, 8  # fasce di 2,5 punti fra 60% e 80%
FINE_MIN_N = 300
FINE_TOL = 0.04
ROME = ZoneInfo("Europe/Rome")

# una linea di una partita: (lato, linea, probabilita' del modello che esca l'over, l'over e' uscito)
Line = tuple[str, float, float, bool]
Cal = Callable[[str, float], float]  # (lato, probabilita' del modello) -> probabilita' tarata


@dataclass
class Row:
    season: int
    lines: list[Line]


def match_lines(e: tuple[float, float], x: tuple[float, float], stat: str, r: tuple[float, float]) -> list[Line]:
    """Tutte le linee ammesse di totale, casa e ospite con la probabilita' del modello e l'esito."""
    out: list[Line] = []
    for side, mu, actual, rr in (("total", e[0] + e[1], x[0] + x[1], r[1]), ("home", e[0], x[0], r[0]), ("away", e[1], x[1], r[0])):
        lines = f2.all_lines(stat, side)
        cdf = nb_cdf(mu, rr, int(max(lines)))
        for line in lines:
            out.append((side, line, max(0.0, min(1.0, 1.0 - cdf[int(line)])), actual > line))
    return out


def logloss(row: Row, cal: Cal) -> float:
    total = 0.0
    for side, _line, p, won in row.lines:
        q = min(0.99, max(0.01, cal(side, p)))
        total -= math.log(q if won else 1.0 - q)
    return total / len(row.lines)


def both_ways(row: Row, cal: Cal) -> list[tuple[float, bool, str, float, str]]:
    """Over e under di ogni linea: (probabilita' tarata, vinta, lato, linea, verso)."""
    out = []
    for side, line, p, won in row.lines:
        out.append((cal(side, p), won, side, line, "over"))
        out.append((cal(side, 1.0 - p), not won, side, line, "under"))
    return out


def pick(row: Row, cal: Cal) -> tuple[float, bool, str, float, str] | None:
    """La giocata della scheda senza quota del book: la linea piu' probabile fra 65% e 74,5%."""
    ok = [c for c in both_ways(row, cal) if PICK_MIN <= c[0] <= PICK_MAX]
    return max(ok, key=lambda c: c[0]) if ok else None


def picks_summary(picks: list[tuple[float, bool, str, float, str]]) -> dict[str, Any]:
    n = len(picks)
    if not n:
        return {"n": 0, "hit": None, "stated": None, "gap": None}
    hit, stated = sum(1 for c in picks if c[1]) / n, sum(c[0] for c in picks) / n
    values = Counter(round(c[0], 3) for c in picks)
    return {
        "n": n, "hit": round(hit, 4), "stated": round(stated, 4), "gap": round(hit - stated, 4),
        "distinct_values": len(values), "modal_share": round(values.most_common(1)[0][1] / n, 4),
        "min": round(min(c[0] for c in picks), 4), "max": round(max(c[0] for c in picks), 4),
        "sides": dict(Counter(c[2] for c in picks)),
    }


def fine_bands(rows: list[Row], cal: Cal) -> list[dict[str, Any]]:
    acc = [[0, 0, 0.0] for _ in range(FINE_BANDS)]
    for row in rows:
        for pc, won, _side, _line, _dir in both_ways(row, cal):
            i = int((pc - FINE_FROM) / FINE_STEP) if pc >= FINE_FROM else -1
            if 0 <= i < FINE_BANDS:
                acc[i][0] += 1
                acc[i][1] += won
                acc[i][2] += pc
    out = []
    for i, (n, w, s) in enumerate(acc):
        lo = FINE_FROM + i * FINE_STEP
        out.append({
            "band": [round(lo, 3), round(lo + FINE_STEP, 3)], "n": n,
            "hit": round(w / n, 4) if n else None, "stated": round(s / n, 4) if n else None,
            "gap": round(w / n - s / n, 4) if n else None,
        })
    return out


def monotone(cal: Cal) -> bool:
    """La taratura cresce sempre con la probabilita' del modello, su tutti e tre i lati."""
    grid = [i / 200 for i in range(1, 200)]
    return all(cal(side, a) <= cal(side, b) + 1e-9 for side in ("total", "home", "away") for a, b in zip(grid, grid[1:]))


def evaluate(rows: list[Row], step: Cal, cont: Cal) -> dict[str, Any]:
    exam = [r for r in rows if r.season == EXAM]
    confirm = [r for r in rows if r.season == CONFIRM]
    ll = {
        name: f2.paired([logloss(r, step) for r in group], [logloss(r, cont) for r in group])
        for name, group in (("exam", exam), ("confirm", confirm))
    }
    picked = {name: [(r, pick(r, cal)) for r in exam] for name, cal in (("step", step), ("continuous", cont))}
    picks = {name: picks_summary([p for _, p in pairs if p is not None]) for name, pairs in picked.items()}
    changed = sum(
        1 for (_, a), (_, b) in zip(picked["step"], picked["continuous"])
        if (a is None) != (b is None) or (a is not None and b is not None and a[2:] != b[2:])
    )
    fine = fine_bands(exam, cont)
    worst = max((abs(b["gap"]) for b in fine if b["n"] >= FINE_MIN_N), default=None)
    pc = picks["continuous"]
    checks = {
        "esame_sopra_zero": bool(ll["exam"].get("lo90") is not None and ll["exam"]["lo90"] > 0),
        "conferma_non_negativa": bool(ll["confirm"].get("mean") is not None and ll["confirm"]["mean"] >= 0),
        "giocate_fedeli": bool(pc["n"] >= PICKS_MIN_N and abs(pc["gap"]) <= PICKS_TOL),
        "fedele_nel_dettaglio": bool(worst is not None and worst <= FINE_TOL),
    }
    return {
        "exam_matches": len(exam), "confirm_matches": len(confirm),
        "logloss_step_minus_continuous": ll,
        "picks": picks,
        "fine_bands_exam": fine,
        "worst_fine_gap": worst,
        "checks": checks,
        "passed": all(checks.values()),
        # solo misura
        "info": {
            "pick_changed_share": round(changed / len(exam), 4) if exam else None,
            "fine_bands_exam_step": fine_bands(exam, step),
            "table_monotone": {"step": monotone(step), "continuous": monotone(cont)},
        },
    }


def run_exam(today: date | None = None) -> dict[str, Any]:
    from app.services.audit.readonly import readonly_session
    from app.services.cecchino_v5.constants import HISTORY_WITH_V4, V53_R, V53_SINCE
    from app.services.cecchino_v5.model import load_history
    from app.services.cecchino_v5.playable import calibrate_continuous, calibrate_step, playable_spec, team_breakdown
    from app.services.cecchino_v5.v53_live import MODEL_FASE2, MODEL_V53, load_live_history, uses_v53

    t0 = time.time()
    today = today or datetime.now(ROME).date()
    gen = readonly_session()
    db = next(gen)
    try:
        hist = load_live_history(db)
        # le partite dello storico V5.3 (dal 2021/22, arbitri V4 compresi): lo stesso caricamento del modello dal vivo,
        # che pero' dopo aver preparato le forze non tiene piu' l'elenco
        v53_matches = load_history(db, since=V53_SINCE, with_v4=HISTORY_WITH_V4, referees_from_v4=True).matches
    finally:
        gen.close()
    stats: dict[str, Any] = {}
    for stat in STATS:
        if stat in JUDGED_IN_FIRST_RUN:
            continue
        on_v53 = uses_v53(hist, stat)
        if stat in V53_R and not on_v53:
            stats[stat] = {"passed": False, "reason": f"modello V5.3 non caricato: {getattr(hist, 'v53_error', None)}"}
            continue
        model = MODEL_V53 if on_v53 else MODEL_FASE2
        matches = v53_matches if on_v53 else hist.matches
        spec = playable_spec(stat)
        r = tuple(V53_R[stat]) if on_v53 else (spec.r_team, spec.r_total)
        rows: list[Row] = []
        for m in f2.eligible(matches, (EXAM, CONFIRM)):
            if stat not in m.values or m.day >= today:
                continue
            b = team_breakdown(hist, stat, division=m.division, day=m.day, home=m.home, away=m.away, referee=m.referee)
            if b is None or b.home <= 0 or b.away <= 0:
                continue
            rows.append(Row(m.season, match_lines((b.home, b.away), m.values[stat], stat, r)))  # type: ignore[arg-type]
        if not rows:  # senza partite non e' un esito: e' un errore di caricamento, e si vede
            raise RuntimeError(f"nessuna partita valutabile per {stat}: {len(matches)} nello storico")
        stats[stat] = {
            "model": model, "r": list(r),
            **evaluate(
                rows,
                lambda side, p, s=stat, mdl=model: calibrate_step(s, side, p, mdl),
                lambda side, p, s=stat, mdl=model: calibrate_continuous(s, side, p, mdl),
            ),
        }
    return {
        "exam": EXAM_VERSION,
        "preregistration": PREREGISTRATION,
        "seasons": {"exam": EXAM, "confirm": CONFIRM, "confirm_before": today.isoformat()},
        "stats": stats,
        "judged_in_first_run": list(JUDGED_IN_FIRST_RUN),
        "passed": {stat: bool(res.get("passed")) for stat, res in stats.items()},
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
                    logger.exception("controllo taratura continua fallito")
                    with _lock:
                        _state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name="v5-taratura-exam", daemon=True).start()
        return dict(_state)
