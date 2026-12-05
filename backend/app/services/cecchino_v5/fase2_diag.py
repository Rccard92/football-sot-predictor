"""Diagnosi delle linee giocabili sulle partite V4 con quote del mattino (20/09-04/12/2026). Sola lettura, sul server.

Perche' angoli e cartellini perdono? Tre ipotesi, misurate con il modello dal vivo (forza dinamica + taratura):
1. distorsione delle attese: valore reale - attesa, per statistica e lato (fonti diverse tra Lab e V4?);
2. selezione: tutte le linee quotate con probabilita' tarata >= 70% contro la sola linea scelta (quota piu' alta);
3. dove si perde: verso, lato, fascia di quota, distanza tra probabilita' tarata e probabilita' implicita del book.
Le regole alternative sono SOLO diagnosi sugli stessi dati: una regola nuova va preregistrata e provata in avanti.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from datetime import date
from typing import Any

from app.services.cecchino_v4.selection.settlement import LOST, WON, settle, stat_value
from app.services.cecchino_v5.constants import PLAYABLE_MIN_QUOTA, PLAYABLE_STATS, PLAYABLE_THRESHOLD
from app.services.cecchino_v5.model import load_history

logger = logging.getLogger(__name__)

DIAG_VERSION = "v5_fase2_diag_20261205"
MID = date(2026, 11, 1)  # due meta' del periodo, per vedere se un effetto regge nel tempo


def _roi(rows: list[tuple[float, float, bool]]) -> dict[str, Any]:
    """rows: (quota, p tarata, vinta)."""
    if not rows:
        return {"n": 0}
    n = len(rows)
    profit = sum((q - 1.0) if w else -1.0 for q, _, w in rows)
    return {
        "n": n,
        "win_pct": round(100.0 * sum(1 for *_, w in rows if w) / n, 1),
        "p_cal_pct": round(100.0 * sum(p for _, p, _ in rows) / n, 1),
        "avg_quota": round(sum(q for q, _, _ in rows) / n, 3),
        "roi_pct": round(100.0 * profit / n, 1),
    }


def _band(q: float) -> str:
    for lo, hi in ((1.0, 1.3), (1.3, 1.5), (1.5, 1.8), (1.8, 2.2), (2.2, 99.0)):
        if lo <= q < hi:
            return f"{lo:.1f}-{hi:.1f}" if hi < 99 else f">={lo:.1f}"
    return "?"


def _gap_band(g: float) -> str:
    """p tarata - probabilita' implicita del book (1/quota): quanto il Cecchino e' piu' ottimista del book."""
    for lo, hi in ((-1.0, 0.0), (0.0, 0.05), (0.05, 0.10), (0.10, 0.20), (0.20, 1.0)):
        if lo <= g < hi:
            return f"{lo:+.2f}..{hi:+.2f}"
    return "?"


def run_diag() -> dict[str, Any]:
    from app.services.audit.readonly import readonly_session
    from app.services.cecchino_v5 import stat_v2_exam as v2
    from app.services.cecchino_v5.playable import _quote, breakdown, line_table, market_lines

    t0 = time.time()
    gen = readonly_session()
    db = next(gen)
    try:
        hist = load_history(db, since=date(2021, 7, 1), with_v4=True, dynamic=True)
        fixtures = v2._load_fixtures(db)
        morning, _closing = v2._load_odds(db, [f.id for f in fixtures])
    finally:
        gen.close()

    bias: dict[str, dict[str, list[float]]] = {s: defaultdict(list) for s in PLAYABLE_STATS}
    all_lines: dict[str, list[tuple[float, float, bool]]] = {s: [] for s in PLAYABLE_STATS}
    picks: dict[str, list[dict[str, Any]]] = {s: [] for s in PLAYABLE_STATS}
    alt: dict[str, dict[str, list[tuple[float, float, bool]]]] = {s: defaultdict(list) for s in PLAYABLE_STATS}

    for f in fixtures:
        books = morning.get(f.id)
        for stat in PLAYABLE_STATS:
            b = breakdown(
                hist, stat, division=f.league_code, day=f.match_date, home=f.home_team_history, away=f.away_team_history,
                referee=f.referee,
            )
            if b is None:
                continue
            for side, mean in (("total", b.total), ("home", b.home), ("away", b.away)):
                actual = stat_value(f.stats_json, stat, side)
                if actual is not None:
                    bias[stat][side].append(actual - mean)
                if not books:
                    continue
                lines = market_lines(books, stat, side)
                if not lines:
                    continue
                offers = []
                for (line, direction), (p, p_cal) in line_table(stat, side, mean, lines).items():
                    key = f"STAT:{stat}:{side}:{direction}:{line:.1f}"
                    q = _quote(books, key)
                    if q is None or q[0] < PLAYABLE_MIN_QUOTA or p_cal < PLAYABLE_THRESHOLD:
                        continue
                    outcome = settle(key, None, f.stats_json)
                    if outcome not in (WON, LOST):
                        continue
                    won = outcome == WON
                    all_lines[stat].append((q[0], p_cal, won))
                    offers.append({"quota": q[0], "p_cal": p_cal, "won": won, "direction": direction, "side": side, "line": line,
                                   "league": f.league_code, "half": "prima" if f.match_date < MID else "seconda"})
                if not offers:
                    continue
                chosen = max(offers, key=lambda o: (o["quota"], o["p_cal"]))
                picks[stat].append(chosen)
                # regole alternative, solo diagnosi
                safest = max(offers, key=lambda o: (o["p_cal"], o["quota"]))
                alt[stat]["piu_probabile"].append((safest["quota"], safest["p_cal"], safest["won"]))
                agree = [o for o in offers if o["p_cal"] - 1.0 / o["quota"] < 0.10]
                if agree:
                    a = max(agree, key=lambda o: (o["quota"], o["p_cal"]))
                    alt[stat]["book_d_accordo_10pt"].append((a["quota"], a["p_cal"], a["won"]))
                val = [o for o in offers if o["p_cal"] * o["quota"] >= 1.03]
                if val:
                    v = max(val, key=lambda o: (o["quota"], o["p_cal"]))
                    alt[stat]["solo_valore"].append((v["quota"], v["p_cal"], v["won"]))

    unquoted = _unquoted_lines(hist, fixtures, morning)

    out: dict[str, Any] = {}
    for stat in PLAYABLE_STATS:
        rows = picks[stat]

        def group(key: str, rows: list[dict[str, Any]] = rows) -> dict[str, Any]:
            g: dict[str, list[tuple[float, float, bool]]] = defaultdict(list)
            for o in rows:
                g[str(key(o)) if callable(key) else str(o[key])].append((o["quota"], o["p_cal"], o["won"]))
            return {k: _roi(v) for k, v in sorted(g.items())}

        out[stat] = {
            "bias_actual_minus_expected": {
                side: {"n": len(v), "mean": round(sum(v) / len(v), 3) if v else None} for side, v in bias[stat].items()
            },
            "all_quoted_lines_p70": _roi(all_lines[stat]),
            "picks": _roi([(o["quota"], o["p_cal"], o["won"]) for o in rows]),
            "picks_by_direction": group("direction"),
            "picks_by_side": group("side"),
            "picks_by_half": group("half"),
            "picks_by_quota_band": group(lambda o: _band(o["quota"])),  # type: ignore[arg-type]
            "picks_by_gap_vs_book": group(lambda o: _gap_band(o["p_cal"] - 1.0 / o["quota"])),  # type: ignore[arg-type]
            "picks_by_league": group("league"),
            "alternative_rules_in_sample": {k: _roi(v) for k, v in alt[stat].items()},
        }
    return {
        "diag": DIAG_VERSION,
        "window": [str(v2.WINDOW_FROM), str(v2.EXAM_TO)],
        "fixtures": len(fixtures),
        "with_morning_odds": sum(1 for f in fixtures if morning.get(f.id)),
        "stats": out,
        "unquoted_lines": unquoted,
        "seconds": round(time.time() - t0, 1),
    }


def _unquoted_lines(hist: Any, fixtures: list[Any], morning: dict[int, Any]) -> dict[str, Any]:
    """Linee probabili anche senza quota del book (05/12 sera, domanda dell'utente: "Inter over tiri in porta?").

    Per ogni partita e mercato (statistica x totale/casa/ospite): fra tutte le linee x,5 valide, la piu' esigente con
    probabilita' tarata >= 70% (over alla linea piu' alta, under alla piu' bassa); delle due si tiene quella con la
    probabilita' piu' bassa, cioe' la quota piu' alta. Si misura quanto vince, contro quanto stimato, senza quote.
    Dove il book quota proprio quella linea, si misura anche il profitto giocando solo se la quota e' almeno
    1,05 / probabilita' (la regola "gioca se la quota e' almeno ...").
    """
    from app.services.cecchino_v5.constants import VALID_LINES
    from app.services.cecchino_v5.playable import _quote, breakdown, line_table

    hits: dict[str, list[tuple[float, bool]]] = defaultdict(list)
    priced: dict[str, list[tuple[float, float, bool]]] = defaultdict(list)
    per_fixture: dict[int, int] = defaultdict(int)
    for f in fixtures:
        books = morning.get(f.id) or {}
        for stat in PLAYABLE_STATS:
            b = breakdown(
                hist, stat, division=f.league_code, day=f.match_date, home=f.home_team_history, away=f.away_team_history,
                referee=f.referee,
            )
            if b is None:
                continue
            for side, mean in (("total", b.total), ("home", b.home), ("away", b.away)):
                lo, hi = VALID_LINES[(stat, side)]
                lines = [x + 0.5 for x in range(int(lo), int(hi) + 1) if lo <= x + 0.5 <= hi]
                if not lines:
                    continue
                table = line_table(stat, side, mean, lines)
                overs = [(ln, pc) for (ln, d), (_, pc) in table.items() if d == "over" and pc >= PLAYABLE_THRESHOLD]
                unders = [(ln, pc) for (ln, d), (_, pc) in table.items() if d == "under" and pc >= PLAYABLE_THRESHOLD]
                cands = []
                if overs:
                    ln, pc = max(overs)
                    cands.append(("over", ln, pc))
                if unders:
                    ln, pc = min(unders)
                    cands.append(("under", ln, pc))
                if not cands:
                    continue
                direction, line, p_cal = min(cands, key=lambda c: c[2])
                key = f"STAT:{stat}:{side}:{direction}:{line:.1f}"
                outcome = settle(key, None, f.stats_json)
                if outcome not in (WON, LOST):
                    continue
                won = outcome == WON
                group = f"{stat}:{side}:{direction}"
                hits[group].append((p_cal, won))
                if stat != "cards":
                    per_fixture[f.id] += 1
                q = _quote(books, key) if books else None
                if q is not None and q[0] >= 1.05 / p_cal:
                    priced[group].append((q[0], p_cal, won))

    def summary(rows: list[tuple[float, bool]]) -> dict[str, Any]:
        n = len(rows)
        return {
            "n": n,
            "win_pct": round(100.0 * sum(1 for _, w in rows if w) / n, 1) if n else None,
            "p_cal_pct": round(100.0 * sum(p for p, _ in rows) / n, 1) if n else None,
            "min_quota_avg": round(sum(1.05 / p for p, _ in rows) / n, 3) if n else None,
        }

    by_stat: dict[str, list[tuple[float, bool]]] = defaultdict(list)
    for g, rows in hits.items():
        by_stat[g.split(":")[0]].extend(rows)
    return {
        "by_market": {g: {**summary(rows), "priced_play_if_quota_ok": _roi(priced.get(g, []))} for g, rows in sorted(hits.items())},
        "by_stat": {s: summary(rows) for s, rows in sorted(by_stat.items())},
        "fixtures_with_a_line_no_cards": len(per_fixture),
    }


_state: dict[str, Any] = {"status": "idle"}
_lock = threading.Lock()


def diag_state(start: bool = False) -> dict[str, Any]:
    with _lock:
        if start and _state.get("status") in ("idle", "failed", "done"):
            _state.clear()
            _state.update({"status": "running", "started_at": time.time()})

            def target() -> None:
                try:
                    result = run_diag()
                    with _lock:
                        _state.update({"status": "done", "result": result, "finished_at": time.time()})
                except Exception as exc:  # noqa: BLE001
                    logger.exception("diagnosi V5 fase 2 fallita")
                    with _lock:
                        _state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name="v5-fase2-diag", daemon=True).start()
        return dict(_state)
