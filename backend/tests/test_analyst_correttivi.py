"""Correttivi di Giovanni del 04/12/2026: calendario ufficiale (prompt 10 e 2) e conteggio delle voci (prompt 0)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/test")

from app.services.analyst.field_counts import compare, field_counts
from app.services.analyst.season_calendar import SeasonCalendar, parse_calendar
from app.services.analyst.zones import parse_standings

START = datetime(2026, 8, 1, 15, 0, tzinfo=timezone.utc)


def _round_robin(teams: list[int], start: datetime, *, legs: int = 2, label: str = "Regular Season", gap_after: int | None = None, gap_days: int = 0) -> list[dict]:
    """Calendario all'italiana (metodo del cerchio): una giornata a settimana."""
    ts = list(teams)
    if len(ts) % 2:
        ts.append(-1)
    n = len(ts)
    out, rnd = [], 0
    for leg in range(legs):
        order = list(ts)
        for _ in range(n - 1):
            rnd += 1
            day = start + timedelta(days=7 * (rnd - 1))
            if gap_after is not None and rnd > gap_after:
                day += timedelta(days=gap_days)
            for i in range(n // 2):
                h, a = order[i], order[n - 1 - i]
                if -1 in (h, a):
                    continue
                if leg % 2:
                    h, a = a, h
                out.append({"d": day.isoformat(), "r": f"{label} - {rnd}", "h": h, "a": a, "s": "NS"})
            order = [order[0], order[-1], *order[1:-1]]
    return out


def test_parse_calendar_keeps_every_game_with_both_teams():
    response = [
        {"fixture": {"date": "2026-12-13T06:00:00+00:00", "status": {"short": "TBD"}}, "league": {"round": "Regular Season - 19"}, "teams": {"home": {"id": 1}, "away": {"id": 2}}},
        {"fixture": {"date": None, "status": {"short": "NS"}}, "league": {"round": "Regular Season - 20"}, "teams": {"home": {"id": 2}, "away": {"id": None}}},
    ]
    games = parse_calendar(response)
    assert games == [{"d": "2026-12-13T06:00:00+00:00", "r": "Regular Season - 19", "h": 1, "a": 2, "s": "TBD"}]


def test_twenty_teams_give_thirty_eight_rounds_never_less_than_the_current_one():
    # Giappone J1 (prompt 2): 20 squadre, giornata 18 -> 18 di 38, mai "fine"
    games = _round_robin(list(range(1, 21)), START)
    cal = SeasonCalendar(games)
    kickoff = START + timedelta(days=7 * 17)
    view = cal.team_view(1, kickoff, "Regular Season - 18")
    assert view["season_games"] == 38
    assert view["round"] == 18
    assert view["games"] == 21
    assert view["exact"] is True
    assert view["group_teams"] == 20


def test_ten_teams_four_rounds_slovenia():
    games = _round_robin(list(range(1, 11)), START, legs=4)
    view = SeasonCalendar(games).team_view(3, START + timedelta(days=7 * 9), "Regular Season - 10")
    assert view["season_games"] == 36
    assert view["round"] == 10 and view["games"] == 27 and view["exact"] is True


def test_two_groups_are_counted_separately_turkey():
    white = _round_robin(list(range(1, 19)), START)  # 18 squadre: 34 giornate
    red = _round_robin(list(range(101, 120)), START)  # 19 squadre: 36 giornate con il turno di riposo
    cal = SeasonCalendar(white + red)
    a = cal.team_view(1, START + timedelta(days=7 * 13), "Regular Season - 14")
    b = cal.team_view(101, START + timedelta(days=7 * 13), "Regular Season - 14")
    assert a["group_teams"] == 18 and a["season_games"] == 34 and a["exact"] is True
    assert b["group_teams"] == 19 and b["season_games"] == 36 and b["exact"] is True
    assert cal.groups()[1] != cal.groups()[101]


def test_partial_calendar_is_only_an_estimate():
    # Segunda: il fornitore ha pubblicato solo l'andata
    games = _round_robin(list(range(1, 23)), START, legs=1)
    view = SeasonCalendar(games).team_view(1, START + timedelta(days=7 * 14), "Regular Season - 15")
    assert view["season_games"] == 21 and view["exact"] is False


def test_winter_break_after_this_game():
    games = _round_robin(list(range(1, 11)), START, gap_after=15, gap_days=60)
    kickoff = START + timedelta(days=7 * 14)  # giornata 15, poi due mesi di pausa
    view = SeasonCalendar(games).team_view(2, kickoff, "Regular Season - 15")
    assert view["break_until"] is not None
    assert view["games"] == 4  # 15, 16, 17, 18 (comprese quelle dopo la pausa)
    assert SeasonCalendar(games).team_view(2, START + timedelta(days=7 * 10), "Regular Season - 11").get("break_until") is None


def test_postponed_game_stays_to_play_and_knockout_has_no_view():
    games = _round_robin([1, 2, 3, 4], START)
    games[0]["s"] = "PST"
    cal = SeasonCalendar(games)
    late = START + timedelta(days=7 * 4)
    assert cal.team_view(games[0]["h"], late, "Regular Season - 5")["games"] == 3
    assert cal.team_view(1, late, "Final") is None
    assert not SeasonCalendar([])


def test_standings_with_two_groups_keep_the_zones_of_each_group():
    white = [{"rank": 1, "team": {"id": 1}, "description": "Promotion"}, {"rank": 2, "team": {"id": 2}, "description": None}]
    red = [{"rank": 1, "team": {"id": 101}, "description": "Promotion"}, {"rank": 2, "team": {"id": 102}, "description": "Relegation"}]
    status, teams, zones = parse_standings([{"league": {"standings": [white, red]}}])
    assert status == "groups" and teams is None
    assert zones["groups"][1] == {"teams": [101, 102], "zones": {"1": "Promotion", "2": "Relegation"}}


def test_field_counts_and_compare():
    row = {
        "today_fixture_id": 1,
        "season_end": {"home": {"status": "lotta"}, "away": None, "alerts": [{"code": "p27"}]},
        "remaining": {"home": {"games": 3, "exact": True}, "away": {"games": 3, "exact": True}},
        "penalties": {"home": -4},
        "squads": {"home": {"missing_starters": None}, "away": {"missing_starters": 2}},
        "match_type": "Equilibrio",
        "blocks": {b: {"enough": True, "strength_level": "even", "results": [{"ht_outcome": "N", "ft_outcome": "V"}]} for b in ("forma_casa", "forma_fuori", "forma_totale_casa", "forma_totale_fuori")},
        "reliability": {"level": "green"},
    }
    ev = {1: {"signs": [{"state": "blocked", "reasons": [{"code": "r1"}], "notes": ["avviso"]}]}}
    before = field_counts([row], ev)
    assert before["fine_campionato"] == 1 and before["stato_squadre"] == 1 and before["avviso_p27"] == 1
    assert before["giornate_esatte"] == 1 and before["penalita"] == 1
    assert before["titolari_nd"] == 1 and before["titolari_noti"] == 1
    assert before["cornici"] == 4 and before["forza"] == 4 and before["motivo_r1"] == 1
    assert before["turnover"] == 0  # le voci a zero ci sono lo stesso
    after = field_counts([{**row, "season_end": None}], ev)
    diff = compare(before, after)
    assert "fine_campionato" in diff["scese"] and "avviso_p27" in diff["scese"]


def test_reliability_uses_latest_read_and_flags_missing_second_read():
    # prompt 3: con la seconda lettura fatta l'affidabilita' guarda l'ultima lettura, non la prima
    from app.services.analyst.table import SECOND_READ_BEFORE, _reliability

    ko = datetime(2026, 12, 5, 20, 0, tzinfo=timezone.utc)
    cards = {"home": {"available": True}, "away": {"available": True}}
    base = dict(problems=[], future_games=[], standings_complete=True, kickoff=ko, cards=cards)
    old = _reliability(**base, odds_at=ko - timedelta(hours=14))
    assert "Quote lette più di 12 ore prima della gara" in old["yellow"]
    fresh = _reliability(**base, odds_at=ko - timedelta(minutes=75))
    assert fresh["level"] == "green"
    due = ko - SECOND_READ_BEFORE
    late = _reliability(**base, odds_at=ko - timedelta(hours=3), second_read={"planned": True, "done": False, "due": due}, now=due + timedelta(minutes=11))
    assert any(y.startswith("2ª lettura mancante (prevista ") for y in late["yellow"])
    on_time = _reliability(**base, odds_at=ko - timedelta(hours=3), second_read={"planned": True, "done": False, "due": due}, now=due + timedelta(minutes=9))
    assert on_time["level"] == "green"
    not_planned = _reliability(**base, odds_at=ko - timedelta(hours=3), second_read={"planned": False, "done": False, "due": due}, now=due + timedelta(minutes=30))
    assert not_planned["level"] == "green"
    done = _reliability(**base, odds_at=ko - timedelta(minutes=70), second_read={"planned": True, "done": True, "due": due}, now=due + timedelta(minutes=30))
    assert done["level"] == "green"
    after_ko = _reliability(**base, odds_at=ko - timedelta(hours=3), second_read={"planned": True, "done": False, "due": due}, now=ko + timedelta(minutes=5))
    assert not any(y.startswith("2ª lettura mancante") for y in after_ko["yellow"])


def test_coverage_only_when_the_narrow_sign_was_inside_every_rule():
    # prompt 4 del 04/12, regola corretta dal CF il 05/12/2026 sera (prompt E): sul segno stretto conta SOLO book >=
    # quota Cecchino nella stessa lettura; le fasce e il tipo partita del segno stretto non contano piu'
    from app.services.analyst.report_extras import narrow_inside
    from app.services.analyst.rules import DEFAULT_RULES

    rules = {**DEFAULT_RULES, "markets": {"HOME": {"min": 1.5, "max": 2.5}, "DRAW": {"min": 2.8, "max": 3.8}, "UNDER_2_5": {"min": 1.6}}}
    kpi = {"HOME": {"quota_book": 2.30, "quota_cecchino": 2.40}, "DRAW": {"quota_book": 3.40, "quota_cecchino": 3.60}}
    assert narrow_inside(rules, "ONE_X", kpi, {}, None) is False  # 1 e X sotto il Cecchino
    assert narrow_inside(rules, "ONE_X", {**kpi, "HOME": {"quota_book": 2.70, "quota_cecchino": 2.40}}, {}, None) is True
    under = {"UNDER_2_5": {"quota_book": 1.80, "quota_cecchino": 1.70}}
    assert narrow_inside(rules, "UNDER_3_5", under, {}, None) is True
    assert narrow_inside(rules, "UNDER_3_5", under, {}, "Squilibrio") is True  # lo squilibrio blocca il segno LARGO, non lo stretto
    assert narrow_inside(None, "UNDER_3_5", under, {"UNDER_2_5": 1.65}, None) is False  # stessa lettura: la seconda


def test_probability_bands_add_up_to_settled_plays():
    # prompt 6: "sotto 60" e "n.d." perche' la somma delle fasce torni alle giocate chiuse
    from types import SimpleNamespace

    from app.services.analyst.report_extras import prob_bands

    plays = [SimpleNamespace(tool_json={"probability": p}, outcome="won", profit_units=0.5) for p in (0.41, 0.58, 0.62, 0.81, None)]
    bands = {b["band"]: b for b in prob_bands(plays)}
    assert list(bands)[0] == "sotto 60" and list(bands)[-1] == "n.d."
    assert bands["sotto 60"]["settled"] == 2 and bands["n.d."]["settled"] == 1 and bands["oltre 80"]["settled"] == 1
    assert sum(b["settled"] for b in bands.values()) == len(plays)


def test_rules_table_never_counts_out_of_perimeter_or_exceptions_inside():
    # prompt 5: "dentro" uguale in tutte le tabelle
    from datetime import date
    from types import SimpleNamespace

    from app.services.analyst.journal import build_report

    def entry(i: int) -> SimpleNamespace:
        return SimpleNamespace(
            id=i, match_date=date(2026, 12, 4), market_key="ONE_X", source="diario", outcome="won", quota=1.5, stake=None,
            profit_units=0.5, profit=None, minutes_spent=None, tool_json={}, checklist_json=None, clv=None, clv_ratio=None,
            closing_prob=None, closing_quota=None,
        )

    rows = [entry(i) for i in range(1, 6)]
    out = build_report(rows, codes={}, inside_ids={1, 2, 3}, perimeter_ids={4})
    by = {r["key"]: r["entries"] for r in out["rules"]}
    assert by == {"dentro": 3, "fuori": 1, "perimetro": 1}


def test_group_summary_has_the_clv():
    from types import SimpleNamespace

    from app.services.analyst.paper import group_summary

    plays = [SimpleNamespace(outcome="won", profit_units=0.7, clv=0.04), SimpleNamespace(outcome="lost", profit_units=-1, clv=-0.02), SimpleNamespace(outcome="pending", profit_units=None)]
    s = group_summary(plays)
    assert s["entries"] == 3 and s["won"] == 1 and s["units"] == -0.3
    assert s["clv_n"] == 2 and s["clv_avg_pct"] == 1.0


def test_match_without_type_is_not_classified_with_the_reason():
    # prompt 7: FC Thun-FC Luzern 2,45 · 4,00 · 2,45; dal 05/12/2026 sera (prompt M) e' "Equilibrio aperto"
    from app.services.analyst.rules import match_type, match_type_reason

    assert match_type(2.45, 4.00, 2.45) == "Equilibrio aperto"
    assert match_type_reason(2.45, 4.00, 2.45) is None
    assert match_type_reason(2.0, 3.4, 3.6) is None
    assert match_type_reason(None, 3.4, 3.6) == "quote 1X2 n.d."


def test_total_averages_for_the_switch_keep_their_own_numbers():
    # prompt 12: Club Guarani-Sportivo Trinidense, Casa/Fuori 2,1 gol e Totale diverso; la funzione e' la stessa
    from app.services.analyst.form import goal_form, pt_form

    def block(fts, hts):
        return {"enough": True, "results": [{"ft": f, "ht": h} for f, h in zip(fts, hts)]}

    cf = goal_form(block(["1-0", "2-1", "1-1", "1-1", "3-1"], ["0-0"] * 5), block(["1-2", "0-1", "2-0", "1-0", "1-1"], ["0-0"] * 5))
    tot = goal_form(block(["3-1", "1-1", "1-0", "2-0", "2-1"], ["1-0"] * 5), block(["2-2", "0-3", "2-1", "1-1", "2-1"], ["1-1"] * 5))
    assert cf["avg"] == 2.1 and tot["avg"] == 2.7
    assert pt_form(block(["3-1"] * 5, ["1-0"] * 5), block(["2-2"] * 5, ["1-1"] * 5))["avg"] == 1.5
