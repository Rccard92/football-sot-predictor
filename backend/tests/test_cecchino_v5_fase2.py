"""V5 fase 2 (docs/v5/esami/FASE2_FORZA_DINAMICA_PREREGISTRAZIONE.md): forza dinamica e linee giocabili."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.services.cecchino_v5 import fase2_exam as exam
from app.services.cecchino_v5.dynamic import DynParams, DynamicIndex, build_dynamic, nb_cdf
from app.services.cecchino_v5.model import History, HistMatch, _build_index, expected_counts, nb_prob_over


def _matches(n: int = 80) -> list[HistMatch]:
    """A segna sempre 8 tiri in porta, B 2, C e D 4: girone all'italiana ripetuto."""
    level = {"A": 8.0, "B": 2.0, "C": 4.0, "D": 4.0}
    pairs = [("A", "B"), ("C", "D"), ("A", "C"), ("B", "D"), ("A", "D"), ("B", "C")]
    out = []
    start = date(2025, 8, 1)
    for i in range(n):
        h, a = pairs[i % len(pairs)]
        out.append(HistMatch("I1", 2025, start + timedelta(days=i), h, a, None, {"sot": (level[h], level[a])}, None))
    return out


def test_nb_cdf_matches_single_line_probability():
    cdf = nb_cdf(9.3, 40.0, 14)
    for line in (4.5, 8.5, 9.5, 12.5):
        assert 1.0 - cdf[int(line)] == pytest.approx(nb_prob_over(9.3, 40.0, line), abs=1e-9)


def test_dynamic_strength_uses_only_past_and_shrinks():
    ms = _matches()
    base = _build_index(ms, "sot")
    idx = build_dynamic(ms, base, "sot", DynParams(6.0, 5.0, False))
    att_a, _, n0 = idx.strength("A", ms[0].day)
    assert n0 == 0 and att_a == 1.0  # nessuna partita prima: forza neutra
    att_a, def_a, n = idx.strength("A", ms[-1].day + timedelta(days=1))
    att_b, _, _ = idx.strength("B", ms[-1].day + timedelta(days=1))
    assert n > 10 and att_a > 1.2 and att_b < 0.7


def test_recent_matches_weigh_more_with_short_half_life():
    idx_short = DynamicIndex(DynParams(2.0, 1.0, False))
    idx_long = DynamicIndex(DynParams(100.0, 1.0, False))
    d = date(2025, 9, 1)
    for i, r in enumerate([1.0] * 10 + [2.0] * 3):
        for idx in (idx_short, idx_long):
            idx.push("X", d + timedelta(days=i), r, 1.0)
    later = d + timedelta(days=30)
    assert idx_short.strength("X", later)[0] > idx_long.strength("X", later)[0]


def test_opponent_adjustment_rewards_output_against_strong_defence():
    ms = _matches()
    base = _build_index(ms, "sot")
    raw = build_dynamic(ms, base, "sot", DynParams(12.0, 5.0, False))
    adj = build_dynamic(ms, base, "sot", DynParams(12.0, 5.0, True))
    day = ms[-1].day + timedelta(days=1)
    assert adj.strength("A", day)[0] != raw.strength("A", day)[0]


def test_expected_counts_switches_to_dynamic_when_present():
    ms = _matches()
    hist = History(matches=ms, indexes={"sot": _build_index(ms, "sot")}, goals_index=_build_index(ms, "goals"))
    spec = exam.stat_spec("sot")
    kw = dict(division="I1", day=ms[-1].day + timedelta(days=1), home="A", away="B", lambda_home=None, lambda_away=None)
    before = expected_counts(hist, spec, **kw)
    hist.dynamic = {"sot": build_dynamic(ms, hist.indexes["sot"], "sot", DynParams(6.0, 5.0, True))}
    after = expected_counts(hist, spec, **kw)
    assert before is not None and after is not None and after.home != before.home


def test_eligible_needs_five_prior_matches_each():
    ms = _matches(30)
    out = exam.eligible(ms, (2025,))
    assert out and all(m.day >= ms[9].day for m in out)


def test_pick_playable_takes_lowest_probability_above_threshold():
    cal = {(8.5, "over"): 0.82, (9.5, "over"): 0.71, (10.5, "over"): 0.60, (12.5, "under"): 0.74}
    assert exam.pick_playable(cal) == (9.5, "over", 0.71)
    assert exam.pick_playable({(8.5, "over"): 0.5}) is None


def test_calibration_and_checks():
    bins = {14: [1000, 700]}  # fascia 70-75: frequenza reale 70%
    assert exam.calibrate(bins, 0.73) == pytest.approx((700 + 20 * 0.725) / 1020)
    rows = [(0.72, True)] * 150 + [(0.72, False)] * 60 + [(0.81, True)] * 40
    s = exam.playable_summary(rows)
    assert s["n"] == 250 and s["bands"]["70-75"]["n"] == 210
    assert all(exam.playable_checks(s).values())
    bad = exam.playable_summary([(0.72, False)] * 210)
    assert not exam.playable_checks(bad)["2_scarto_medio_entro_3_punti"]


def test_paired_difference_sign():
    out = exam.paired([0.70, 0.71, 0.69, 0.70], [0.69, 0.70, 0.68, 0.69])
    assert out["n"] == 4 and out["mean"] > 0 and out["lo90"] > 0
