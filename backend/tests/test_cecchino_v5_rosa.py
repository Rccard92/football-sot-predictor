"""Esame V5 dalla rosa (app/services/cecchino_v5/rosa_exam.py, docs/v5/esami/ROSA_V1_PREREGISTRAZIONE.md)."""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

import pytest

from app.services.cecchino_v5 import rosa_exam as x

R = (36.4, 99.0)
POS = ["G", "D", "D", "D", "D", "M", "M", "M", "F", "F", "F"]


def poisson(rng: random.Random, mean: float) -> int:
    limit, k, p = math.exp(-mean), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def squad_rows(fid: int, team: int, sot: int, shots: int, rng: random.Random, star_out: bool = False) -> list[x.PRow]:
    """Undici titolari e tre subentrati; il centravanti (ultimo attaccante) fa meta' dei tiri della squadra quando gioca."""
    ids = [team * 100 + i for i in range(14)]
    starters = ids[:11] if not star_out else ids[:10] + [ids[13]]
    weights = {pid: (6.0 if i == 10 else 0.3 if i >= 11 else 1.0 if i >= 5 else 0.2) for i, pid in enumerate(ids)}
    out = {pid: {"sot": 0.0, "shots": 0.0} for pid in ids}
    playing = starters + [p for p in ids[11:] if p not in starters]
    for stat, total in (("sot", sot), ("shots", shots)):
        for _ in range(total):
            out[rng.choices(playing, [weights[p] for p in playing])[0]][stat] += 1
    rows = []
    for i, pid in enumerate(ids):
        started = pid in starters
        minutes = 85.0 if started else (20.0 if pid in playing else 0.0)
        rows.append(x.PRow(fid, team, pid, POS[i] if i < 11 else "F", minutes, started, dict(out[pid])))
    return rows


def season(teams: int = 20, start: date = date(2026, 8, 1), end: date = date(2026, 12, 5), seed: int = 7):
    """Campionato finto: una giornata ogni 3 giorni, squadre con forze molto diverse; ogni tanto il centravanti resta fuori."""
    rng = random.Random(seed)
    strength = {t: 0.6 + 0.9 * (t - 1) / (teams - 1) for t in range(1, teams + 1)}
    fixtures, rows, fid, day = [], {}, 0, start
    order = list(range(1, teams + 1))
    while day <= end:
        rng.shuffle(order)
        for i in range(0, teams, 2):
            home, away = order[i], order[i + 1]
            fid += 1
            out_h, out_a = rng.random() < 0.15, rng.random() < 0.15
            sot_h = poisson(rng, 4.8 * strength[home] / strength[away] ** 0.5 * (0.6 if out_h else 1.0))
            sot_a = poisson(rng, 3.9 * strength[away] / strength[home] ** 0.5 * (0.6 if out_a else 1.0))
            shots_h, shots_a = sot_h + poisson(rng, 9.0), sot_a + poisson(rng, 8.0)
            fixtures.append(x.Fx(fid, "X", day, home, away, f"T{home}", f"T{away}", f"T{home}", f"T{away}", None,
                                 {"sot": (float(sot_h), float(sot_a)), "shots": (float(shots_h), float(shots_a))}))
            rows[fid] = squad_rows(fid, home, sot_h, shots_h, rng, out_h) + squad_rows(fid, away, sot_a, shots_a, rng, out_a)
        day += timedelta(days=3)
    return fixtures, rows


def test_rescale_brings_player_shots_to_the_team_total():
    rows = [x.PRow(1, 1, i, "F", 90, True, {"shots": v, "sot": 1.0}) for i, v in enumerate((3.0, 1.0, 0.0))]
    x.rescale_shots(rows, 6.0)  # il fornitore ne da' 4 su 6: mancano i respinti
    assert [r.values["shots"] for r in rows] == [4.5, 1.5, 0.0] and all(r.values["sot"] == 1.0 for r in rows)
    untouched = [x.PRow(1, 1, 9, "F", 90, True, {"shots": 0.0, "sot": 0.0})]
    x.rescale_shots(untouched, 5.0)
    assert untouched[0].values["shots"] == 0.0


def filled_state(fixtures, rows) -> x.State:
    state = x.State()
    for f in fixtures:
        state.update(f, rows[f.id])
    return state


def test_season_numbers_follow_this_season_only():
    fixtures, rows = season(end=date(2026, 10, 1))
    state = filled_state(fixtures, rows)
    f = x.Fx(999, "X", date(2026, 10, 2), 20, 1, "T20", "T1", "T20", "T1", None, {})
    strong_home = state.season_expect(f, "sot")
    weak_home = state.season_expect(x.Fx(998, "X", date(2026, 10, 2), 1, 20, "T1", "T20", "T1", "T20", None, {}), "sot")
    assert strong_home[0] > weak_home[0] * 1.5 and strong_home[0] > strong_home[1]  # la squadra forte tira molto di piu'
    assert state.attack(20, "sot") > 1.1 > 0.9 > state.attack(1, "sot")
    assert x.State().season_expect(f, "sot") is None  # senza partite non c'e' stima


def test_squad_attack_drops_when_the_striker_is_out():
    fixtures, rows = season(end=date(2026, 10, 1))
    state = filled_state(fixtures, rows)
    full = [(1000 + i, POS[i]) for i in range(11)]  # squadra 10
    without = full[:10] + [(1013, "F")]
    a_full = state.squad_attack("X", 10, full, "sot", 8.0, 2.0)
    a_without = state.squad_attack("X", 10, without, "sot", 8.0, 2.0)
    assert a_full is not None and a_without is not None and a_without < a_full * 0.85
    assert state.squad_attack("X", 10, full[:10], "sot", 8.0, 2.0) is None  # senza undici titolari non si stima


def test_player_rate_weighs_recent_matches_and_brakes_small_samples():
    state = x.State()
    for i in range(40):  # ruolo: un tiro in porta a partita
        state.update(x.Fx(i, "X", date(2026, 8, 1), 1, 2, "a", "b", "a", "b", None, {}), [x.PRow(i, 1, 500 + i, "F", 90, True, {"sot": 1.0, "shots": 2.0})])
    for i, sot in enumerate([0, 0, 0, 0, 3, 3, 3, 3]):  # giocatore in crescita
        state.update(x.Fx(100 + i, "X", date(2026, 9, 1), 1, 2, "a", "b", "a", "b", None, {}), [x.PRow(100 + i, 1, 7, "F", 90, True, {"sot": float(sot), "shots": 4.0})])
    assert state.role_rate("X", "F", "sot") == pytest.approx((40 + 12) / 48)
    fast, slow = state.player_rate(7, "X", "F", "sot", 4.0, 2.0), state.player_rate(7, "X", "F", "sot", 8.0, 2.0)
    assert fast > slow > 1.5  # con il dimezzamento a 4 partite le ultime contano di piu'
    state.update(x.Fx(200, "X", date(2026, 9, 2), 1, 2, "a", "b", "a", "b", None, {}), [x.PRow(200, 1, 8, "F", 90, True, {"sot": 5.0, "shots": 6.0})])
    loose, tight = state.player_rate(8, "X", "F", "sot", 8.0, 2.0), state.player_rate(8, "X", "F", "sot", 8.0, 5.0)
    assert 5.0 > loose > tight > state.role_rate("X", "F", "sot")  # una partita sola: quasi la media del ruolo


def test_predictions_never_see_the_same_day_or_later():
    fixtures, rows = season(end=date(2026, 9, 15))
    live = lambda f, stat: (4.8, 3.9) if stat == "sot" else (13.8, 11.9)  # noqa: E731
    before = x.predict_all(fixtures, rows, live)
    last = fixtures[-1].day
    for f in fixtures:
        if f.day == last:
            f.values = {"sot": (30.0, 30.0), "shots": (60.0, 60.0)}
            for r in rows[f.id]:
                r.values = {"sot": 9.0, "shots": 9.0}
    after = x.predict_all(fixtures, rows, live)
    for a, b in zip(before, after):
        assert a.season == b.season and a.squad == b.squad
    assert not before[0].ok and before[-1].ok  # le prime partite sono di rodaggio


def pred(season_exp, live_exp=(4.5, 3.5), actual=(6.0, 2.0)) -> x.Pred:
    f = x.Fx(1, "X", date(2026, 11, 10), 1, 2, "Casa", "Ospite", "Casa", "Ospite", None, {"sot": actual})
    return x.Pred(f, True, {"sot": live_exp}, {"sot": season_exp}, {"sot": {}})


def test_thesis_picks_need_distance_from_the_season_numbers():
    same = x.thesis_picks(pred((4.5, 3.5)), (4.5, 3.5), "sot", R, x.THESIS_MIN)
    assert same == []  # la rosa dice quello che dicono le medie: nessuna giocata
    picks = x.thesis_picks(pred((4.5, 3.5)), (6.2, 3.5), "sot", R, x.THESIS_MIN)
    home = next(p for p in picks if p["side"] == "home")
    assert home["direction"] == "over" and x.THESIS_BAND[0] <= home["p_squad"] <= x.THESIS_BAND[1]
    assert home["thesis"] >= x.THESIS_MIN and home["p_squad"] - home["p_season"] == pytest.approx(home["thesis"], abs=1e-3)
    assert home["won"] == (6.0 > home["line"]) and home["expected"] == {"squad": 6.2, "season": 4.5, "live": 4.5}
    assert not any(p["side"] == "away" for p in picks)  # sull'ospite le due stime coincidono
    under = x.thesis_picks(pred((4.5, 3.5)), (3.0, 3.5), "sot", R, x.THESIS_MIN)
    assert next(p for p in under if p["side"] == "home")["direction"] == "under"
    legs = x.thesis_picks(pred((4.5, 3.5)), (6.2, 3.5), "sot", R, x.LEG_MIN, x.LEG_BAND)
    leg = next(p for p in legs if p["side"] == "home")
    assert x.LEG_BAND[0] <= leg["p_squad"] <= x.LEG_BAND[1] and leg["line"] < home["line"]  # gamba da combo: linea piu' bassa


def test_picks_are_judged_on_count_calibration_and_distance():
    def picks(n: int, won: int, ps: float, pb: float) -> list[dict]:
        return [{"won": i < won, "p_squad": ps, "p_season": pb, "p_live": pb} for i in range(n)]

    good = x.picks_summary(picks(200, 122, 0.60, 0.50))
    assert x.picks_checks(good) == {"enough": True, "calibrated": True, "beats_season": True}
    few = x.picks_checks(x.picks_summary(picks(100, 61, 0.60, 0.50)))
    assert few == {"enough": False, "calibrated": False, "beats_season": False}  # sotto 150 non si giudica
    flat = x.picks_checks(x.picks_summary(picks(200, 104, 0.60, 0.50)))
    assert flat == {"enough": True, "calibrated": False, "beats_season": False}  # vincono come dicevano le medie
    assert x.picks_summary([])["n"] == 0
    # poche giocate non sono una bocciatura: la regola resta da giudicare in avanti
    assert x.picks_status(x.picks_summary(picks(100, 61, 0.60, 0.50))) == x.PICKS_FEW
    assert x.picks_status(x.picks_summary([])) == x.PICKS_FEW
    assert x.picks_status(good) == x.PICKS_OK and x.picks_status(x.picks_summary(picks(200, 104, 0.60, 0.50))) == x.PICKS_BAD


def test_blend_and_scale():
    assert x.blend((4.0, 2.0), (9.0, 8.0), 0.5, 1.0) == pytest.approx((4.5, 4.0))
    assert x.blend((4.0, 2.0), (9.0, 8.0), 0.5, 0.5) == pytest.approx((math.sqrt(18.0), math.sqrt(8.0)))
    p = x.Pred(x.Fx(1, "X", date(2026, 9, 1), 1, 2, "a", "b", "a", "b", None, {"sot": (6.0, 4.0)}), True, {}, {}, {"sot": {(4.0, 2.0): (4.0, 4.0)}})
    assert x.scale([p], "sot", (4.0, 2.0)) == pytest.approx(1.25)


def test_exam_runs_end_to_end_on_a_synthetic_season():
    fixtures, rows = season()
    live = lambda f, stat: (4.8, 3.9) if stat == "sot" else (13.8, 11.9)  # noqa: E731 - "dal vivo" finto: sempre la media
    preds = x.predict_all(fixtures, rows, live)
    res = x.examine_stat(preds, "sot", R, date(2026, 12, 5))
    assert res["dev_matches"] >= 100 and res["exam_matches"] >= 100
    assert (res["chosen"]["h"], res["chosen"]["k"], res["chosen"]["w"]) in {(h, k, w) for h in x.H_GRID for k in x.K_GRID for w in x.W_GRID}
    assert len(res["dev_grid"]) == 16 and 0.5 < res["chosen"]["scale"] < 2.0
    ll = res["exam"]["logloss"]
    assert ll["season"] < ll["live"] and ll["squad"] < ll["live"]  # squadre molto diverse: la media fissa sbaglia di piu'
    assert set(res["checks"]) == {"beats_live", "beats_season", "picks_enough", "picks_calibrated", "picks_beats_season"}
    assert res["picks_status"] in (x.PICKS_OK, x.PICKS_BAD, x.PICKS_FEW)
    assert res["passed"] == (res["checks"]["beats_live"] and res["checks"]["beats_season"] and res["picks_status"] != x.PICKS_BAD)
    assert set(res["picks_info"]) == {"0.05", "0.08", "0.12"} and res["picks_info"]["0.05"]["n"] >= res["picks_info"]["0.12"]["n"]
    assert {"n", "checks", "matches", "matches_with_2_or_more"} <= set(res["combo_legs"]) and res["picks_per_day"] >= 0
    assert len(res["examples"]) <= x.EXAMPLES
    short = x.examine_stat(preds[:60], "sot", R, date(2026, 12, 5))
    assert short["passed"] is False and "poche" in short["reason"]


def test_dispersions_are_the_live_ones():
    from app.services.cecchino_v5.constants import PLAYABLE_R, V53_R

    r = x.dispersions()
    assert r["sot"] == tuple(V53_R["sot"]) and r["shots"] == tuple(PLAYABLE_R["shots"])
