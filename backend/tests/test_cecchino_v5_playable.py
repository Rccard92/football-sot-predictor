"""V5 fase 2 dal vivo (docs/v5/esami/FASE2_FORZA_DINAMICA_RISULTATO.md): linee giocabili e forza dinamica."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace

from app.services.cecchino_v5 import playable
from app.services.cecchino_v5.constants import (
    DYNAMIC_PARAMS,
    PLAYABLE_CALIBRATION,
    PLAYABLE_MIN_QUOTA,
    PLAYABLE_STATS,
    PLAYABLE_THRESHOLD,
    SPECIALIST_LABELS,
)
from app.services.cecchino_v5.dynamic import DynParams, build_dynamic
from app.services.cecchino_v5.model import History, HistMatch, _build_index

LEVEL = {"A": 1.6, "B": 0.5, "C": 1.0, "D": 1.0}
BASE = {"sot": 4.5, "corners": 5.0, "cards": 2.0, "shots": 12.0}


def _history(n: int = 120) -> tuple[History, date]:
    pairs = [("A", "B"), ("C", "D"), ("A", "C"), ("B", "D"), ("A", "D"), ("B", "C")]
    start = date(2025, 8, 1)
    ms = []
    for i in range(n):
        h, a = pairs[i % len(pairs)]
        values = {s: (round(b * LEVEL[h]), round(b * LEVEL[a])) for s, b in BASE.items()}
        ms.append(HistMatch("I1", 2025, start + timedelta(days=i), h, a, None, values, None))
    hist = History(matches=ms, indexes={s: _build_index(ms, s) for s in BASE}, goals_index=_build_index(ms, "goals"))
    hist.dynamic = {s: build_dynamic(ms, hist.indexes[s], s, DynParams(*p)) for s, p in DYNAMIC_PARAMS.items()}
    return hist, ms[-1].day + timedelta(days=1)


def _fixture(day: date) -> SimpleNamespace:
    return SimpleNamespace(id=1, home_team_history="A", away_team_history="B", league_code="I1", match_date=day, referee=None)


def test_calibration_tables_are_complete_and_symmetric():
    """Over e under della stessa linea cadono in fasce speculari: un errore di copiatura romperebbe la simmetria."""
    assert set(PLAYABLE_CALIBRATION) == set(PLAYABLE_STATS) == set(DYNAMIC_PARAMS)
    for stat, sides in PLAYABLE_CALIBRATION.items():
        assert set(sides) == {"total", "home", "away"}
        for side, bins in sides.items():
            assert sorted(bins) == list(range(20)), (stat, side)
            for b in range(20):
                n, w = bins[b]
                n2, w2 = bins[19 - b]
                assert n == n2 and w + w2 == n and 0 <= w <= n, (stat, side, b)


def test_calibrate_follows_observed_frequency_and_grows():
    for stat in PLAYABLE_STATS:
        for side in ("total", "home", "away"):
            ps = [playable.calibrate(stat, side, 0.05 * b + 0.025) for b in range(10, 20)]
            assert ps == sorted(ps), (stat, side)
            assert 0.6 < playable.calibrate(stat, side, 0.72) < 0.85


def test_playable_keys_fit_the_column_and_have_labels():
    keys = playable.playable_keys()
    assert len(keys) == 12
    for key in keys:
        assert len(key) <= 24 and key in SPECIALIST_LABELS
    assert playable.playable_key("corners", "total") == "gioc_angoli_tot"


def test_breakdown_shows_strengths_from_dynamic_index():
    hist, day = _history()
    b = playable.breakdown(hist, "sot", division="I1", day=day, home="A", away="B", referee=None)
    assert b is not None
    d = b.as_dict()
    assert d["home_team"]["attack"] > 1.0 > d["away_team"]["attack"]
    assert d["home_team"]["matches"] > 10 and d["league"]["matches"] > 0
    assert d["expected"]["total"] == round(b.home + b.away, 2)


def _books(stat: str, quotes: dict[str, float]) -> dict[int, tuple[dict[str, float], datetime]]:
    return {8: ({f"STAT:{stat}:{k}": q for k, q in quotes.items()}, datetime(2026, 12, 5, 9, 0))}


def test_picks_take_highest_quota_line_with_probability_above_threshold():
    hist, day = _history()
    quotes = {f"total:over:{x}.5": 1.05 + 0.15 * (x - 3) for x in range(3, 10)}
    quotes |= {f"total:under:{x}.5": 4.0 - 0.3 * (x - 3) for x in range(3, 10)}
    books = _books("sot", quotes)
    picks = [p for p in playable.picks_for_fixture(hist, _fixture(day), books) if p.stat == "sot"]
    assert len(picks) == 1
    pick = picks[0]
    assert pick.p_cal >= PLAYABLE_THRESHOLD and pick.quota >= PLAYABLE_MIN_QUOTA
    b = playable.breakdown(hist, "sot", division="I1", day=day, home="A", away="B", referee=None)
    table = playable.line_table("sot", "total", b.total, playable.market_lines(books, "sot", "total"))
    ok = [
        quotes[f"total:{d}:{line:.1f}"]
        for (line, d), (_, pc) in table.items()
        if pc >= PLAYABLE_THRESHOLD and quotes[f"total:{d}:{line:.1f}"] >= PLAYABLE_MIN_QUOTA
    ]
    assert pick.quota == max(ok)


def test_pick_is_signalled_even_without_margin(monkeypatch):
    """Il principio della fase 2: linea che vince spesso anche a quota pari o sotto la stima; valore solo bollino."""
    hist, day = _history()
    monkeypatch.setattr(
        playable, "line_table", lambda stat, side, mean, lines, model=None: {(x, d): (0.78, 0.78) for x in lines for d in ("over", "under")}
    )
    books = _books("corners", {"total:over:8.5": 1.25, "total:under:8.5": 3.5})
    picks = [p for p in playable.picks_for_fixture(hist, _fixture(day), books) if p.stat == "corners"]
    assert len(picks) == 1 and picks[0].quota == 3.5  # stessa probabilita': vince la quota piu' alta
    books = _books("corners", {"total:over:8.5": 1.25, "total:under:8.5": 1.10})
    picks = [p for p in playable.picks_for_fixture(hist, _fixture(day), books) if p.stat == "corners"]
    assert len(picks) == 1 and picks[0].quota == 1.25 and picks[0].valore is False  # 0,78 x 1,25 < 1,03


def test_no_pick_below_min_quota_or_without_teams():
    hist, day = _history()
    books = _books("sot", {"total:over:2.5": 1.10, "total:under:2.5": 7.0})
    picks = [p for p in playable.picks_for_fixture(hist, _fixture(day), books) if p.stat == "sot"]
    assert all(p.quota >= PLAYABLE_MIN_QUOTA for p in picks)
    f = _fixture(day)
    f.home_team_history = None
    assert playable.picks_for_fixture(hist, f, books) == []


def test_compare_groups_playable_sides_by_stat():
    from app.services.audit.models_compare import _v5_engine
    from app.services.cecchino_v5.serving import ENGINE_LABELS, PLAYABLE_ENGINES

    assert _v5_engine("gioc_tiri_porta_casa") == "gioc_tiri_porta"
    assert _v5_engine("tiri_porta") == "tiri_porta"
    assert PLAYABLE_ENGINES == {"v5_gioc_tiri", "v5_gioc_tiri_porta", "v5_gioc_angoli", "v5_gioc_cartellini"}
    assert PLAYABLE_ENGINES <= set(ENGINE_LABELS)
