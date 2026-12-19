"""Esame «giocatore ammonito» v1 (docs/v5/esami/AMMONITO_PREREGISTRAZIONE.md): conti puri, senza database."""

from __future__ import annotations

import random
from datetime import date, timedelta

import pytest

from app.services.cecchino_v5 import ammonito_exam as e


def test_weighted_counts_by_season_age():
    store: e.Store = {}
    e.add(store, "p", 2025, 2, 4)
    e.add(store, "p", 2024, 4, 8)
    e.add(store, "p", 2023, 8, 16)
    e.add(store, "p", 2021, 100, 100)  # troppo vecchia: pesa 0
    assert e.weighted(store, "p", 2025) == (2 + 2 + 2, 4 + 4 + 4)
    assert e.weighted(store, "p", 2024) == (4 + 4, 8 + 8)  # la stagione dopo non si vede
    assert e.weighted(store, "x", 2025) == (0.0, 0.0)


def test_clustered_mean_and_bound():
    out = e.clustered([(10, 1.0), (10, 1.2), (10, 0.8), (10, 1.0)])
    assert out["media"] == 0.1 and 0 < out["lo90"] < 0.1
    assert e.clustered([(10, 1.0)])["media"] is None


def _season(label: str, rng: random.Random, start: date, harsh_ref: bool) -> list[e.Match]:
    """Un campionato finto: il giocatore 1 e' ammonito spesso, l'arbitro «Duro» raddoppia le ammonizioni."""
    out = []
    for i in range(400):
        day = start + timedelta(days=i // 4)
        ref = "A. Duro" if (i // 10) % 2 == 0 else "B. Mite"  # ogni coppia di squadre ha tutti e due gli arbitri
        m = e.Match(10_000 * e.season_int(label) + i, "I1", e.season_int(label), label, day, 1 + i % 10, 11 + i % 10, ref)
        for side, team in ((True, m.home_id), (False, m.away_id)):
            for k in range(11):
                pid = team * 100 + k
                base = 0.35 if k == 0 else 0.12
                if harsh_ref and ref == "A. Duro":
                    base *= 2
                m.starters.append(e.Starter(pid, team, side, rng.random() < base))
        out.append(m)
    return out


def test_run_matches_finds_the_referee_when_it_matters():
    rng = random.Random(7)
    seasons = [(label, _season(label, rng, date(int(label[:4]), 8, 20), harsh_ref=True))
               for label in (*e.WARMUP, *e.DEV, e.EXAM, e.CONFIRM)]
    out = e.run_matches(seasons)
    assert (out["scelta"]["k"], out["scelta"]["c"]) in {(k, c) for k in e.K_GRID for c in e.C_GRID}
    ex = out["esame"]
    assert ex["titolari"] == 400 * 22 and ex["B_meno_M"]["lo90"] > 0  # l'arbitro conta: M batte B
    assert ex["L_meno_B"]["media"] > 0  # il giocatore conta: B batte la sola media
    assert out["giudizio"]["passa"] is (out["conferma"]["B_meno_M"]["lo90"] > 0 and e.calibration_ok(ex)[0])
    assert len(ex["taratura"]["fasce"]) == len(e.BIN_EDGES)


def test_run_matches_without_referee_effect_does_not_pass():
    rng = random.Random(3)
    seasons = [(label, _season(label, rng, date(int(label[:4]), 8, 20), harsh_ref=False))
               for label in (*e.WARMUP, *e.DEV, e.EXAM, e.CONFIRM)]
    out = e.run_matches(seasons)
    assert out["esame"]["B_meno_M"]["lo90"] <= 0
    assert out["giudizio"]["passa"] is False


def test_no_future_within_the_same_day():
    """Due partite dello stesso giorno: la seconda non vede la prima."""
    st = e.State()
    d = date(2025, 9, 1)
    for i in range(30):  # storia del campionato
        m = e.Match(i, "I1", 2025, "2025/2026", d - timedelta(days=30 - i), 1, 2, None,
                    [e.Starter(100 + k, 1, True, k < 2) for k in range(11)] + [e.Starter(200 + k, 2, False, k < 2) for k in range(11)])
        st.update(m)
    a = e.Match(100, "I1", 2025, "2025/2026", d, 3, 4, None, [e.Starter(999, 3, True, True)])
    before = st.predict(a, a.starters[0], 10, 30)
    seasons = [("2025/2026", [a, e.Match(101, "I1", 2025, "2025/2026", d, 5, 6, None, [e.Starter(999, 5, True, True)])])]
    assert before is not None and before[1] == pytest.approx(before[0])  # giocatore nuovo: B = base del campionato
    e.run_matches(seasons)  # non deve rompersi con un campionato senza storia
