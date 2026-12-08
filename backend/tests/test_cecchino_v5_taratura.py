"""Taratura continua delle linee di squadra (playable.calibrate_continuous, cecchino_v5/taratura_exam.py)."""

from __future__ import annotations

import random

import pytest

from app.services.cecchino_v5 import playable as pl
from app.services.cecchino_v5 import taratura_exam as x
from app.services.cecchino_v5.v53_live import MODEL_V53

SIDES = ("total", "home", "away")


def test_continuous_equals_the_band_value_at_its_centre_and_has_no_steps():
    for b in range(20):
        centre = 0.05 * b + 0.025
        assert pl.calibrate_continuous("sot", "home", centre, MODEL_V53) == pytest.approx(pl.calibrate_step("sot", "home", centre, MODEL_V53))
    # a gradini: dentro la fascia 70-75% tutto prende lo stesso valore, e al bordo c'e' il salto
    assert pl.calibrate_step("sot", "home", 0.705, MODEL_V53) == pl.calibrate_step("sot", "home", 0.745, MODEL_V53) == pytest.approx(0.7312, abs=1e-4)
    assert pl.calibrate_step("sot", "home", 0.7501, MODEL_V53) - pl.calibrate_step("sot", "home", 0.7499, MODEL_V53) > 0.04
    # continua: dentro la fascia cresce, al bordo non salta
    low, high = pl.calibrate_continuous("sot", "home", 0.705, MODEL_V53), pl.calibrate_continuous("sot", "home", 0.745, MODEL_V53)
    assert high - low > 0.03
    assert abs(pl.calibrate_continuous("sot", "home", 0.7501, MODEL_V53) - pl.calibrate_continuous("sot", "home", 0.7499, MODEL_V53)) < 1e-3
    # estremi: sotto il primo centro e sopra l'ultimo vale la fascia estrema
    assert pl.calibrate_continuous("sot", "home", 0.001, MODEL_V53) == pl.calibrate_step("sot", "home", 0.001, MODEL_V53)
    assert pl.calibrate_continuous("sot", "home", 0.999, MODEL_V53) == pl.calibrate_step("sot", "home", 0.999, MODEL_V53)


def test_continuous_grows_and_keeps_over_and_under_complementary():
    for stat, model in (("sot", MODEL_V53), ("corners", MODEL_V53), ("cards", MODEL_V53), ("shots", pl.MODEL_FASE2)):
        cont = lambda side, p, s=stat, m=model: pl.calibrate_continuous(s, side, p, m)  # noqa: E731
        assert x.monotone(cont), stat
        for side in SIDES:
            for p in (0.12, 0.31, 0.5, 0.66, 0.73, 0.88):
                assert cont(side, p) + cont(side, 1 - p) == pytest.approx(1.0, abs=0.01), (stat, side, p)


def test_live_calibration_switches_only_for_listed_stats(monkeypatch):
    p = 0.705
    assert pl.CALIBRATION_CONTINUOUS == ("sot", "shots", "corners", "cards")  # attive dal 08/12/2026, dopo il controllo
    monkeypatch.setattr(pl, "CALIBRATION_CONTINUOUS", ())
    assert pl.calibrate("sot", "home", p, MODEL_V53) == pl.calibrate_step("sot", "home", p, MODEL_V53)
    monkeypatch.setattr(pl, "CALIBRATION_CONTINUOUS", ("sot",))
    assert pl.calibrate("sot", "home", p, MODEL_V53) == pl.calibrate_continuous("sot", "home", p, MODEL_V53)
    assert pl.calibrate("corners", "home", p, MODEL_V53) == pl.calibrate_step("corners", "home", p, MODEL_V53)


def test_match_lines_and_scheda_pick():
    lines = x.match_lines((4.0, 3.0), (5.0, 2.0), "sot", (36.4, 99.0))
    assert {side for side, *_ in lines} == set(SIDES)
    home = {line: (p, won) for side, line, p, won in lines if side == "home"}
    assert home[4.5][1] is True and home[5.5][1] is False  # la casa ha fatto 5 tiri in porta
    assert all(home[a][0] >= home[b][0] for a, b in zip(sorted(home), sorted(home)[1:]))  # linea piu' alta, over meno probabile
    ident = lambda side, p: p  # noqa: E731
    row = x.Row(x.EXAM, [("home", 3.5, 0.80, True), ("home", 4.5, 0.70, True), ("away", 2.5, 0.30, False)])
    # 80% paga meno di 1,41; fra 70% (casa over 4,5) e 70% (ospite under 2,5) resta il primo; mai sotto il 65%
    assert x.pick(row, ident)[2:] == ("home", 4.5, "over")
    assert x.pick(x.Row(x.EXAM, [("home", 3.5, 0.80, True), ("home", 5.5, 0.50, False)]), ident) is None
    assert x.logloss(row, ident) > 0


def synthetic(seed: int, n_exam: int = 6000, n_confirm: int = 2500) -> list[x.Row]:
    """Modello perfettamente tarato: l'over esce con la probabilita' del modello."""
    rng = random.Random(seed)
    rows = []
    for season, n in ((x.EXAM, n_exam), (x.CONFIRM, n_confirm)):
        for _ in range(n):
            lines = []
            for side in SIDES:
                for k in range(3):
                    p = rng.uniform(0.04, 0.96)
                    lines.append((side, 2.5 + k, p, rng.random() < p))
            rows.append(x.Row(season, lines))
    return rows


def test_evaluate_prefers_continuous_when_the_model_is_calibrated():
    step = lambda side, p: 0.05 * min(19, int(p / 0.05)) + 0.025  # noqa: E731  il centro della fascia
    cont = lambda side, p: min(0.975, max(0.025, p))  # noqa: E731  la retta fra i centri
    res = x.evaluate(synthetic(3), step, cont)
    assert res["passed"] and all(res["checks"].values())
    assert res["exam_matches"] == 6000 and res["confirm_matches"] == 2500
    assert res["logloss_step_minus_continuous"]["exam"]["lo90"] > 0
    picks = res["picks"]
    assert picks["step"]["distinct_values"] <= 2 and picks["continuous"]["distinct_values"] > 20  # a gradini: sempre lo stesso numero
    assert picks["step"]["modal_share"] > picks["continuous"]["modal_share"]
    assert x.PICK_MIN - 1e-4 <= picks["continuous"]["min"] and picks["continuous"]["max"] <= x.PICK_MAX + 1e-4
    assert len(res["fine_bands_exam"]) == x.FINE_BANDS and res["info"]["table_monotone"] == {"step": True, "continuous": True}


def test_evaluate_rejects_a_dishonest_calibration():
    step = lambda side, p: 0.05 * min(19, int(p / 0.05)) + 0.025  # noqa: E731
    boasting = lambda side, p: min(0.975, max(0.025, p + 0.08))  # noqa: E731  dichiara 8 punti in piu' del vero
    res = x.evaluate(synthetic(5), step, boasting)
    assert not res["passed"]
    assert not res["checks"]["giocate_fedeli"] and not res["checks"]["fedele_nel_dettaglio"]


def test_exam_does_not_start_by_itself():
    assert x.exam_state()["status"] == "idle"
