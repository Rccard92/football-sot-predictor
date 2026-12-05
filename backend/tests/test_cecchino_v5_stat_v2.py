"""V5 specialisti statistici v2 (docs/v5/esami/STATISTICI_V2_PREREGISTRAZIONE.md): storico fresco, linea principale, esame."""

from __future__ import annotations

from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.cecchino_v5 import stat_v2_exam as exam
from app.services.cecchino_v5.constants import STAT_SPECIALIST_BY_KEY
from app.services.cecchino_v5.model import History, HistMatch, _build_index, _v4_matches
from app.services.cecchino_v5.pipeline import main_line_keys, stat_candidates

T = datetime(2026, 11, 20, 8, 0, tzinfo=timezone.utc)


def _books(bet365: dict[str, float] | None = None, betfair: dict[str, float] | None = None):
    out = {}
    if bet365 is not None:
        out[8] = (bet365, T)
    if betfair is not None:
        out[3] = (betfair, T)
    return out


def test_main_line_is_closest_over_under():
    b365 = {
        "STAT:shots:total:over:24.5": 1.50, "STAT:shots:total:under:24.5": 2.50,
        "STAT:shots:total:over:26.5": 1.85, "STAT:shots:total:under:26.5": 1.85,
        "STAT:shots:total:over:28.5": 2.30, "STAT:shots:total:under:28.5": 1.57,
    }
    keys = main_line_keys(_books(b365), "shots")
    assert keys == {"STAT:shots:total:over:26.5", "STAT:shots:total:under:26.5"}


def test_main_line_prefers_bet365_and_falls_back_to_betfair_per_side():
    b365 = {"STAT:corners:total:over:9.5": 1.80, "STAT:corners:total:under:9.5": 1.90}
    betfair = {
        "STAT:corners:total:over:10.5": 1.95, "STAT:corners:total:under:10.5": 1.95,
        "STAT:corners:home:over:5.5": 1.90, "STAT:corners:home:under:5.5": 1.90,
    }
    keys = main_line_keys(_books(b365, betfair), "corners")
    assert "STAT:corners:total:over:9.5" in keys and "STAT:corners:total:over:10.5" not in keys
    assert "STAT:corners:home:under:5.5" in keys


def test_main_line_needs_both_sides():
    keys = main_line_keys(_books({"STAT:sot:total:over:8.5": 1.8}), "sot")
    assert keys == set()


def _history() -> History:
    matches = []
    teams = ["A", "B", "C", "D"]
    day = date(2026, 8, 1)
    for i in range(60):
        h, a = teams[i % 4], teams[(i + 1) % 4]
        d = date.fromordinal(day.toordinal() + i)
        matches.append(
            HistMatch("E0", 2026, d, h, a, None, {"shots": (14.0, 11.0), "goals": (1.0, 1.0)}, (1.0, 1.0))
        )
    return History(matches=matches, indexes={"shots": _build_index(matches, "shots")}, goals_index=_build_index(matches, "goals"))


def test_stat_candidates_main_line_only_filters_lines():
    spec = exam.TIRI_TEMPLATE
    fixture = SimpleNamespace(
        id=1, league_code="E0", match_date=date(2026, 11, 1), home_team_history="A", away_team_history="B", referee=None
    )
    b365 = {
        "STAT:shots:total:over:22.5": 1.55, "STAT:shots:total:under:22.5": 2.40,
        "STAT:shots:total:over:25.5": 1.87, "STAT:shots:total:under:25.5": 1.87,
        "STAT:shots:total:over:29.5": 2.60, "STAT:shots:total:under:29.5": 1.50,
    }
    hist = _history()
    every = stat_candidates(spec, hist, fixture, None, _books(b365), main_line_only=False)
    main = stat_candidates(spec, hist, fixture, None, _books(b365), main_line_only=True)
    assert {c.market_key.split(":")[-1] for c in main} <= {"25.5"}
    assert len(every) >= len(main)
    assert all(c.prob_prudent * c.quota >= 1.03 for c in every)


def test_v4_matches_skip_lab_duplicates_and_read_stats():
    row = SimpleNamespace(
        league_code="E0", match_date=date(2026, 11, 2), home_team="Leeds United", away_team="Coventry City",
        home_team_history="Leeds", away_team_history=None, referee="Paul Tierney",
        stats_json={"home": {"shots": 22, "sot": 6, "corners": 9, "yellow": 1, "red": 1},
                    "away": {"shots": 8, "sot": 3, "corners": 3, "yellow": 2, "red": 0}},
        ft_home=2, ft_away=0,
    )
    dup = SimpleNamespace(**{**row.__dict__, "match_date": date(2026, 10, 1), "away_team_history": "Coventry"})
    db = MagicMock()
    db.execute.return_value.all.return_value = [dup, row]
    seen = {("E0", date(2026, 10, 1), "Leeds", "Coventry")}
    out = _v4_matches(db, date(2023, 7, 1), seen)
    assert len(out) == 1
    m = out[0]
    assert (m.home, m.away) == ("Leeds", "Coventry City")  # squadra non mappata: nome V4
    assert m.values["shots"] == (22.0, 8.0) and m.values["sot"] == (6.0, 3.0)
    assert m.values["cards"] == (3.0, 2.0)  # giallo 1, rosso 2
    assert m.values["goals"] == (2.0, 0.0) and m.season == 2026


def _p(day, won, q=2.0, p_prud=0.55, clv=0.02, score=1.1):
    return {"day": day, "won": won, "q": q, "p_prud": p_prud, "clv": clv, "score": score}


def test_summarize_profit_clv_and_gap():
    d = date(2026, 11, 5)
    s = exam.summarize([_p(d, True), _p(d, False), _p(d, True, clv=None)])
    assert s["n"] == 3 and s["won"] == 2
    assert s["profit"] == 1.0 and s["roi_pct"] == 33.3
    assert s["clv_n"] == 2 and s["clv_pct"] == 2.0
    assert s["gap_pts"] == round(55.0 - 66.7, 1)
    assert exam.summarize([]) == {"n": 0}


def test_choose_combo_needs_30_plays_and_ties_go_to_m2_r1():
    many = {"n": 40, "clv_pct": 1.0}
    assert exam.choose_combo({"M1_R0": {"n": 10, "clv_pct": 9.0}, "M2_R0": many}) == "M2_R0"
    assert exam.choose_combo({"M1_R0": many, "M2_R1": dict(many)}) == "M2_R1"
    assert exam.choose_combo({"M1_R0": {"n": 5, "clv_pct": 1.0}}) is None


def test_exam_checks_all_four():
    good = {"n": 35, "clv_pct": 0.5, "roi_pct": 2.0, "gap_pts": -3.0}
    assert all(exam.exam_checks(good).values())
    assert not exam.exam_checks({**good, "gap_pts": 6.0})["4_scarto_entro_5_punti"]
    assert not exam.exam_checks({**good, "clv_pct": -0.1})["2_clv_senza_margine_positivo"]
    assert not exam.exam_checks({**good, "n": 29})["1_almeno_30_giocate"]


def test_cap_per_day_keeps_best_scores():
    d1, d2 = date(2026, 11, 5), date(2026, 11, 6)
    plays = [_p(d1, True, score=1.0 + i / 100) for i in range(8)] + [_p(d2, False)]
    out = exam.cap_per_day(plays, cap=5)
    assert len(out) == 6
    assert min(p["score"] for p in out if p["day"] == d1) == 1.03


def test_live_config_follows_exam_v2():
    from app.services.cecchino_v5.constants import HISTORY_WITH_V4, STAT_SPECIALISTS, STATUS_OBSERVATION

    assert HISTORY_WITH_V4 is True
    tiri = STAT_SPECIALIST_BY_KEY["tiri"]
    assert tiri.stat == "shots" and (tiri.r_team, tiri.r_total) == (17.5, 76.54)
    assert all(s.status == STATUS_OBSERVATION for s in STAT_SPECIALISTS)  # nessuno ha passato l'esame v2
    assert STAT_SPECIALIST_BY_KEY["cartellini"].main_line_only is True
    assert not any(STAT_SPECIALIST_BY_KEY[k].main_line_only for k in ("tiri", "tiri_porta", "angoli"))
