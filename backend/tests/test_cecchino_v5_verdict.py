"""Verdetto V5 della scheda partita: consigliate e combo delle giocabili (app/services/cecchino_v5/verdict.py)."""

from __future__ import annotations

import pytest

from app.services.cecchino_v5 import verdict as v
from app.services.cecchino_v5.constants import COMBO_GIOC_MIN_P


def leg(stat: str, side: str, direction: str, p: float, q: float, valore: bool = False, line: float = 4.5) -> v.VLeg:
    key = f"STAT:{stat}:{side}:{direction}:{line:.1f}"
    return v.VLeg(stat, side, direction, line, key, key, p, q, "Bet365", valore)


def test_correlation_follows_measured_links_and_direction():
    c = v.leg_correlation([leg("sot", "home", "over", 0.7, 1.4), leg("corners", "home", "over", 0.7, 1.4)])
    assert c[0, 1] == pytest.approx(0.193, abs=1e-6)
    c = v.leg_correlation([leg("sot", "home", "over", 0.7, 1.4), leg("corners", "home", "under", 0.7, 1.4)])
    assert c[0, 1] == pytest.approx(-0.193, abs=1e-6)
    c = v.leg_correlation([leg("cards", "total", "over", 0.7, 1.4), leg("corners", "home", "over", 0.7, 1.4)])
    assert c[0, 1] == 0.0


def test_independent_legs_multiply():
    legs = [leg("cards", "home", "over", 0.8, 1.3), leg("cards", "away", "over", 0.75, 1.3)]
    assert v.joint_probability(legs) == pytest.approx(0.6, abs=0.01)


def test_positive_link_raises_joint_probability():
    a = [leg("sot", "home", "over", 0.75, 1.4), leg("corners", "home", "over", 0.75, 1.4)]
    b = [leg("sot", "home", "over", 0.75, 1.4), leg("corners", "home", "under", 0.75, 1.4)]
    assert v.joint_probability(a) > 0.75 * 0.75 > v.joint_probability(b)


def test_compatibility_rules():
    assert not v._compatible((leg("shots", "home", "over", 0.7, 1.4), leg("sot", "away", "over", 0.7, 1.4)))
    assert not v._compatible((leg("sot", "total", "over", 0.7, 1.4), leg("sot", "home", "over", 0.7, 1.4)))
    assert v._compatible((leg("sot", "home", "over", 0.7, 1.4), leg("sot", "away", "over", 0.7, 1.4)))


def test_best_combo_takes_highest_quota_above_min_probability():
    legs = [
        leg("sot", "home", "over", 0.80, 1.30),
        leg("sot", "away", "over", 0.78, 1.35),
        leg("corners", "total", "over", 0.76, 1.40, line=8.5),
        leg("cards", "total", "over", 0.90, 1.20),  # cartellini fuori dalle combo
    ]
    combo = v.best_combo(legs)
    assert combo is not None
    assert combo["probability"] >= COMBO_GIOC_MIN_P
    assert all(x["stat"] != "cards" for x in combo["legs"])
    assert combo["quota"] == pytest.approx(1.30 * 1.35 * 1.40, abs=0.01)  # tre gambe: p ~ 0,47
    assert v.best_combo(legs[:1]) is None


def test_verdict_follows_rules_and_explains_empty():
    legs = [
        leg("corners", "total", "over", 0.77, 1.20, line=6.5),  # niente valore: non consigliata
        leg("cards", "away", "over", 0.78, 1.44, valore=True),  # cartellini esclusi
    ]
    out = v.verdict(legs, has_odds=True)
    assert out["advised"] == [] and out["reason"]
    legs.append(leg("sot", "home", "over", 0.74, 1.50))
    out = v.verdict(legs, has_odds=True)
    assert [x["stat"] for x in out["advised"]] == ["sot"] and out["reason"] is None
    assert v.verdict([], has_odds=False)["reason"].startswith("Quote")
