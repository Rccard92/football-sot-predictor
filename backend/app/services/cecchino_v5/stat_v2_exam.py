"""Esame specialisti statistici v2 (docs/v5/esami/STATISTICI_V2_PREREGISTRAZIONE.md). Sola lettura, sul server.

Sulle partite V4 con le quote del mattino registrate (20/09-04/12/2026) confronta lo storico attuale (M1, solo
Lab) con quello fresco (M2, Lab + partite V4) e la regola di oggi (R0, tutte le linee) con la sola linea
principale (R1), per Tiri totali, Tiri in porta, Angoli e Cartellini. Le quote decidono solo quando si gioca.
"""

from __future__ import annotations

import json
import logging
import math
import threading
import time
from collections import defaultdict
from dataclasses import replace
from datetime import date, datetime, timezone
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import bindparam, text

from app.services.analyst.novig import novig_prob
from app.services.cecchino_v4.selection.settlement import LOST, WON, settle
from app.services.cecchino_v5.constants import (
    STAT_MAX_PER_DAY,
    STAT_PRUDENCE,
    STAT_SPECIALIST_BY_KEY,
    STATUS_OBSERVATION,
    VALID_LINES,
    StatSpecialist,
)
from app.services.cecchino_v5.model import History, expected_counts, load_history, nb_prob_over
from app.services.cecchino_v5.pipeline import Candidate, main_line_keys, stat_candidates

logger = logging.getLogger(__name__)

EXAM_VERSION = "stat_v2_exam_20261205"
PREREGISTRATION = "docs/v5/esami/STATISTICI_V2_PREREGISTRAZIONE.md"
ROME = ZoneInfo("Europe/Rome")
WINDOW_FROM = date(2026, 9, 20)
DEV_TO = date(2026, 10, 31)
EXAM_TO = date(2026, 12, 4)
BOOKS = (8, 3)
MIN_PLAYS = 30
MAX_GAP_PTS = 5.0
R_MIN, R_MAX = 5.0, 500.0
DISPERSION_SEASON = 2024  # Lab 2024/25, fuori dalla finestra delle quote

# Tiri totali: stessi parametri dei tiri in porta, dispersioni stimate dall'esame.
TIRI_TEMPLATE = StatSpecialist("tiri", "Tiri totali", "shots", STATUS_OBSERVATION, 20.0, 0.25, 0.0, 30.0, 60.0)
SPECIALIST_KEYS = ("tiri", "tiri_porta", "angoli", "cartellini")
COMBOS = (("M1", "R0"), ("M1", "R1"), ("M2", "R0"), ("M2", "R1"))


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _num(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x > 1.0 else None


def estimate_dispersion(hist: History, spec: StatSpecialist, season: int) -> dict[str, Any]:
    """r = somma mu^2 / somma((x - mu)^2 - mu) per squadra e per totale, sulle partite della stagione (gamma = 0)."""
    base = replace(spec, gamma=0.0, delta=0.0)
    acc = {"team": [0.0, 0.0, 0], "total": [0.0, 0.0, 0]}
    for m in hist.matches:
        if m.season != season or spec.stat not in m.values:
            continue
        e = expected_counts(hist, base, division=m.division, day=m.day, home=m.home, away=m.away, lambda_home=None, lambda_away=None)
        if e is None:
            continue
        xh, xa = m.values[spec.stat]
        for mu, x, kind in ((e.home, xh, "team"), (e.away, xa, "team"), (e.total, xh + xa, "total")):
            acc[kind][0] += mu * mu
            acc[kind][1] += (x - mu) ** 2 - mu
            acc[kind][2] += 1
    out: dict[str, Any] = {}
    for kind, (num, den, n) in acc.items():
        r = num / den if den > 0 else R_MAX
        out[kind] = {"r": round(min(R_MAX, max(R_MIN, r)), 2), "n": n}
    return out


def _load_fixtures(db) -> list[SimpleNamespace]:
    rows = db.execute(
        text(
            """
            SELECT id, league_code, match_date, kickoff_at, home_team, away_team, home_team_history,
                   away_team_history, referee, stats_json, ft_home, ft_away
            FROM cecchino_v4_fixtures
            WHERE match_date BETWEEN :a AND :b AND stats_json IS NOT NULL AND status IN ('FT', 'AET', 'PEN')
              AND home_team_history IS NOT NULL AND away_team_history IS NOT NULL
            ORDER BY match_date, id
            """
        ),
        {"a": WINDOW_FROM, "b": EXAM_TO},
    ).mappings().all()
    out = []
    for r in rows:
        d = dict(r)
        if isinstance(d["stats_json"], str):
            d["stats_json"] = json.loads(d["stats_json"])
        out.append(SimpleNamespace(**d))
    return out


def _load_odds(db, ids: list[int]) -> tuple[dict[int, dict[int, tuple[dict[str, float], datetime]]], dict[int, dict[int, dict[str, float]]]]:
    """Per partita e book: ultima istantanea `mattina` del giorno della partita (solo STAT) e la `chiusura`."""
    morning: dict[int, dict[int, tuple[dict[str, float], datetime]]] = defaultdict(dict)
    closing: dict[int, dict[int, dict[str, float]]] = defaultdict(dict)
    if not ids:
        return morning, closing
    rows = db.execute(
        text(
            """
            SELECT s.fixture_id, s.bookmaker_id, s.kind, s.taken_at, f.match_date, f.kickoff_at,
                   (SELECT jsonb_object_agg(e.key, e.value) FROM jsonb_each(s.markets_json) e WHERE e.key LIKE 'STAT:%') AS m
            FROM cecchino_v4_odds_snapshots s JOIN cecchino_v4_fixtures f ON f.id = s.fixture_id
            WHERE s.fixture_id IN :ids AND s.bookmaker_id IN (3, 8) AND s.kind IN ('mattina', 'chiusura')
            ORDER BY s.taken_at
            """
        ).bindparams(bindparam("ids", expanding=True)),
        {"ids": ids},
    ).all()
    for fid, bk, kind, taken, day, kickoff, m in rows:
        markets = {k: q for k, q in ((k, _num(v)) for k, v in (m or {}).items()) if q is not None}
        if not markets:
            continue
        if kind == "chiusura":
            closing[fid][bk] = markets
        elif _aware(taken).astimezone(ROME).date() == day and _aware(taken) < _aware(kickoff):
            morning[fid][bk] = (markets, taken)
    return morning, closing


def _load_goals(db, fixtures: list[SimpleNamespace]) -> dict[int, dict[str, float]]:
    kick = {f.id: _aware(f.kickoff_at) for f in fixtures}
    rows = db.execute(
        text(
            """
            SELECT fixture_id, computed_at, payload_json->>'lambda_home' AS lh, payload_json->>'lambda_away' AS la
            FROM cecchino_v4_predictions WHERE kind = 'goals' AND fixture_id IN :ids ORDER BY computed_at
            """
        ).bindparams(bindparam("ids", expanding=True)),
        {"ids": list(kick)},
    ).all()
    out: dict[int, dict[str, float]] = {}
    for fid, computed, lh, la in rows:
        if computed is None or _aware(computed) >= kick[fid] or lh is None or la is None:
            continue
        out[fid] = {"lambda_home": float(lh), "lambda_away": float(la)}
    return out


def _play(c: Candidate, spec_key: str, closing: dict[int, dict[str, float]]) -> dict[str, Any] | None:
    f = c.fixture
    outcome = settle(c.market_key, None, f.stats_json)
    if outcome not in (WON, LOST):
        return None
    p_close = novig_prob(closing.get(c.bookmaker_id), c.market_key)
    return {
        "spec": spec_key,
        "day": f.match_date,
        "fixture": f.id,
        "key": c.market_key,
        "p": c.probability,
        "p_prud": c.prob_prudent,
        "q": c.quota,
        "score": c.score,
        "won": outcome == WON,
        "clv": c.quota * p_close - 1.0 if p_close else None,
    }


def summarize(plays: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(plays)
    if n == 0:
        return {"n": 0}
    won = sum(1 for p in plays if p["won"])
    profit = sum((p["q"] - 1.0) if p["won"] else -1.0 for p in plays)
    clvs = [p["clv"] for p in plays if p["clv"] is not None]
    out: dict[str, Any] = {
        "n": n,
        "won": won,
        "win_pct": round(100.0 * won / n, 1),
        "p_prud_pct": round(100.0 * sum(p["p_prud"] for p in plays) / n, 1),
        "avg_quota": round(sum(p["q"] for p in plays) / n, 3),
        "profit": round(profit, 2),
        "roi_pct": round(100.0 * profit / n, 1),
    }
    out["gap_pts"] = round(out["p_prud_pct"] - out["win_pct"], 1)
    if clvs:
        mean = sum(clvs) / len(clvs)
        sd = math.sqrt(sum((x - mean) ** 2 for x in clvs) / max(1, len(clvs) - 1))
        half = 1.645 * sd / math.sqrt(len(clvs))
        out.update(
            {
                "clv_n": len(clvs),
                "clv_pct": round(100.0 * mean, 2),
                "clv_lo90_pct": round(100.0 * (mean - half), 2),
                "clv_hi90_pct": round(100.0 * (mean + half), 2),
            }
        )
    return out


def cap_per_day(plays: list[dict[str, Any]], cap: int = STAT_MAX_PER_DAY) -> list[dict[str, Any]]:
    by_day: dict[date, list[dict[str, Any]]] = defaultdict(list)
    for p in plays:
        by_day[p["day"]].append(p)
    out: list[dict[str, Any]] = []
    for day in sorted(by_day):
        out.extend(sorted(by_day[day], key=lambda p: p["score"], reverse=True)[:cap])
    return out


def choose_combo(dev: dict[str, dict[str, Any]]) -> str | None:
    """Combinazione con il CLV senza margine medio piu' alto fra quelle con almeno 30 giocate (parita': M2_R1)."""
    ok = [(k, s) for k, s in dev.items() if s.get("n", 0) >= MIN_PLAYS and s.get("clv_pct") is not None]
    if not ok:
        return None
    best = max(s["clv_pct"] for _, s in ok)
    tied = [k for k, s in ok if s["clv_pct"] == best]
    return "M2_R1" if "M2_R1" in tied else tied[0]


def exam_checks(s: dict[str, Any]) -> dict[str, bool]:
    return {
        "1_almeno_30_giocate": s.get("n", 0) >= MIN_PLAYS,
        "2_clv_senza_margine_positivo": (s.get("clv_pct") or 0.0) > 0.0,
        "3_roi_positivo": (s.get("roi_pct") or 0.0) > 0.0,
        "4_scarto_entro_5_punti": s.get("n", 0) > 0 and abs(s["gap_pts"]) <= MAX_GAP_PTS,
    }


def _logloss(rows: list[tuple[float, bool]]) -> float | None:
    if not rows:
        return None
    total = 0.0
    for p, hit in rows:
        p = min(0.99, max(0.01, p))
        total -= math.log(p if hit else 1.0 - p)
    return round(total / len(rows), 5)


def run_exam() -> dict[str, Any]:
    from app.services.audit.readonly import readonly_session

    gen = readonly_session()
    db = next(gen)
    try:
        t0 = time.time()
        hists = {"M1": load_history(db), "M2": load_history(db, with_v4=True)}
        disp_shots = estimate_dispersion(hists["M1"], TIRI_TEMPLATE, DISPERSION_SEASON)
        disp_sot = estimate_dispersion(hists["M1"], STAT_SPECIALIST_BY_KEY["tiri_porta"], DISPERSION_SEASON)
        tiri = replace(TIRI_TEMPLATE, r_team=disp_shots["team"]["r"], r_total=disp_shots["total"]["r"])
        specs = {"tiri": tiri, **{k: STAT_SPECIALIST_BY_KEY[k] for k in SPECIALIST_KEYS if k != "tiri"}}

        fixtures = _load_fixtures(db)
        morning, closing = _load_odds(db, [f.id for f in fixtures])
        goals = _load_goals(db, fixtures)
    finally:
        gen.close()
    fixtures = [f for f in fixtures if morning.get(f.id)]

    plays: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)  # (spec, combo) -> giocate
    ll_rows: dict[str, dict[str, list[tuple[float, bool]]]] = {k: defaultdict(list) for k in SPECIALIST_KEYS}
    for f in fixtures:
        books = morning[f.id]
        g = goals.get(f.id)
        for key, spec in specs.items():
            for model in ("M1", "M2"):
                for rule in ("R0", "R1"):
                    cands = stat_candidates(spec, hists[model], f, g, books, main_line_only=(rule == "R1"))
                    if not cands:
                        continue
                    play = _play(max(cands, key=lambda c: c.score), key, closing.get(f.id, {}))
                    if play is not None:
                        plays[(key, f"{model}_{rule}")].append(play)
            # diagnosi: log-loss sulle linee principali (over), modello contro book del mattino e di chiusura
            book_bk = next((bk for bk in BOOKS if bk in books), None)
            mains = sorted(k for k in main_line_keys(books, spec.stat) if ":over:" in k)
            for over_key in mains:
                outcome = settle(over_key, None, f.stats_json)
                if outcome not in (WON, LOST):
                    continue
                _, stat, side, _, line = over_key.split(":")
                bounds = VALID_LINES.get((stat, side))
                if bounds is None or not (bounds[0] <= float(line) <= bounds[1]):
                    continue
                p_m = novig_prob(books[book_bk][0], over_key) if book_bk is not None else None
                p_c = novig_prob(closing.get(f.id, {}).get(book_bk), over_key) if book_bk is not None else None
                model_p = {}
                for model in ("M1", "M2"):
                    e = expected_counts(
                        hists[model], spec, division=f.league_code, day=f.match_date, home=f.home_team_history,
                        away=f.away_team_history, lambda_home=(g or {}).get("lambda_home"),
                        lambda_away=(g or {}).get("lambda_away"), referee=f.referee,
                    )
                    if e is not None:
                        mean = {"home": e.home, "away": e.away, "total": e.total}[side]
                        model_p[model] = nb_prob_over(mean, spec.r_total if side == "total" else spec.r_team, float(line))
                if len(model_p) < 2 or p_m is None or p_c is None:
                    continue
                hit = outcome == WON
                for name, p in (("M1", model_p["M1"]), ("M2", model_p["M2"]), ("book_mattina", p_m), ("book_chiusura", p_c)):
                    ll_rows[key][name].append((p, hit))

    grid: dict[str, dict[str, Any]] = {}
    chosen: dict[str, str | None] = {}
    checks: dict[str, dict[str, bool]] = {}
    passed: dict[str, bool] = {}
    capped: dict[str, Any] = {}
    for key in SPECIALIST_KEYS:
        grid[key] = {}
        for model, rule in COMBOS:
            combo = f"{model}_{rule}"
            rows = plays.get((key, combo), [])
            grid[key][combo] = {
                "sviluppo": summarize([p for p in rows if p["day"] <= DEV_TO]),
                "esame": summarize([p for p in rows if p["day"] > DEV_TO]),
            }
        pick = choose_combo({c: v["sviluppo"] for c, v in grid[key].items()})
        chosen[key] = pick
        if pick is None:
            checks[key] = {"0_nessuna_combinazione_con_30_giocate_in_sviluppo": False}
            passed[key] = False
            continue
        exam_rows = [p for p in plays.get((key, pick), []) if p["day"] > DEV_TO]
        checks[key] = exam_checks(grid[key][pick]["esame"])
        passed[key] = all(checks[key].values())
        capped[key] = summarize(cap_per_day(exam_rows))

    logloss = {
        key: {name: {"n": len(rows), "logloss": _logloss(rows)} for name, rows in ll_rows[key].items()}
        for key in SPECIALIST_KEYS
    }
    m1_all = [r for key in SPECIALIST_KEYS for r in ll_rows[key].get("M1", [])]
    m2_all = [r for key in SPECIALIST_KEYS for r in ll_rows[key].get("M2", [])]
    ll_m1, ll_m2 = _logloss(m1_all), _logloss(m2_all)
    by_league: dict[str, dict[str, Any]] = {}
    for key in SPECIALIST_KEYS:
        pick = chosen.get(key)
        if pick is None:
            continue
        per: dict[str, list[dict[str, Any]]] = defaultdict(list)
        lc = {f.id: f.league_code for f in fixtures}
        for p in plays.get((key, pick), []):
            if p["day"] > DEV_TO:
                per[lc[p["fixture"]]].append(p)
        by_league[key] = {league: summarize(rows) for league, rows in sorted(per.items())}
    return {
        "exam": EXAM_VERSION,
        "preregistration": PREREGISTRATION,
        "window": {"from": WINDOW_FROM.isoformat(), "dev_to": DEV_TO.isoformat(), "exam_to": EXAM_TO.isoformat()},
        "fixtures_with_morning_odds": len(fixtures),
        "fixtures_with_goals": sum(1 for f in fixtures if f.id in goals),
        "history_matches": {k: len(h.matches) for k, h in hists.items()},
        "history_last_day": {k: (h.matches[-1].day.isoformat() if h.matches else None) for k, h in hists.items()},
        "dispersion_shots_2024_25": disp_shots,
        "dispersion_sot_2024_25_check": disp_sot,
        "sot_constants_in_use": {"r_team": specs["tiri_porta"].r_team, "r_total": specs["tiri_porta"].r_total},
        "logloss_main_lines": logloss,
        "history_v4_goes_live": ll_m1 is not None and ll_m2 is not None and ll_m2 <= ll_m1,
        "logloss_all_main_lines": {"M1": ll_m1, "M2": ll_m2, "n": len(m1_all)},
        "grid": grid,
        "chosen_on_sviluppo": chosen,
        "esame_checks": checks,
        "passed": passed,
        "esame_capped_5_per_day": capped,
        "esame_by_league": by_league,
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
                    logger.exception("esame statistici v2 fallito")
                    with _lock:
                        _state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name="stat-v2-exam", daemon=True).start()
        return dict(_state)
