"""Normalizzazione pura delle forme API-Football v3 (docs/v4/API.md)."""

from __future__ import annotations

from datetime import date, datetime, timezone

from app.services.cecchino_v4.live.normalize import (
    api_season_for,
    classify_bet,
    format_line,
    market_family,
    normalize_bets,
    normalize_events,
    normalize_fixture,
    normalize_injuries,
    normalize_lineups,
    normalize_odds_item,
    normalize_players,
    normalize_standings,
    normalize_statistics,
    season_label_from_api,
    snapshot_kind_for,
)
from tests.v4.test_live_support import load_sample


def _items(name: str):
    return load_sample(name)["response"]


# --- fixture ---------------------------------------------------------------------------------------
def test_normalize_fixture_maps_league_dates_and_teams():
    fields = normalize_fixture(_items("fixtures_by_date")[0])
    assert fields is not None
    assert fields["api_fixture_id"] == 1001
    assert fields["league_code"] == "I1"
    assert fields["competition"] == "Serie A"
    assert fields["season_label"] == "2026/2027"
    assert fields["kickoff_at"] == datetime(2026, 9, 21, 18, 45, tzinfo=timezone.utc)
    assert fields["match_date"] == date(2026, 9, 21)
    assert fields["status"] == "NS"
    assert fields["home_team"] == "AC Milan" and fields["away_team"] == "Inter"
    assert fields["home_team_api_id"] == 489 and fields["away_team_api_id"] == 505
    assert fields["referee"] == "D. Orsato" and fields["venue_city"] == "Milano"
    assert fields["ft_home"] is None and fields["ht_home"] is None


def test_normalize_fixture_finished_has_scores():
    fields = normalize_fixture(_items("fixtures_by_date")[2])
    assert fields["status"] == "FT"
    assert (fields["ft_home"], fields["ft_away"]) == (2, 1)
    assert (fields["ht_home"], fields["ht_away"]) == (1, 0)


def test_normalize_fixture_outside_16_leagues_is_none():
    assert normalize_fixture(_items("fixtures_by_date")[3]) is None


def test_match_date_is_rome_local_day():
    item = _items("fixtures_by_date")[0]
    item["fixture"]["date"] = "2026-09-21T22:30:00+00:00"  # 00:30 del 22 a Roma
    fields = normalize_fixture(item)
    assert fields["match_date"] == date(2026, 9, 22)
    assert fields["kickoff_at"].hour == 22


def test_season_helpers():
    assert season_label_from_api(2025) == "2025/2026"
    assert api_season_for(date(2026, 9, 20)) == 2026
    assert api_season_for(date(2026, 3, 1)) == 2025


def test_snapshot_kind_by_rome_hour():
    assert snapshot_kind_for(datetime(2026, 9, 20, 7, 0, tzinfo=timezone.utc)) == "mattina"  # 09:00 Roma
    assert snapshot_kind_for(datetime(2026, 9, 20, 9, 59, tzinfo=timezone.utc)) == "mattina"  # 11:59 Roma
    assert snapshot_kind_for(datetime(2026, 9, 20, 10, 0, tzinfo=timezone.utc)) == "pomeriggio"  # 12:00 Roma
    assert snapshot_kind_for(datetime(2026, 9, 20, 14, 59, tzinfo=timezone.utc)) == "pomeriggio"  # 16:59 Roma
    assert snapshot_kind_for(datetime(2026, 9, 20, 15, 0, tzinfo=timezone.utc)) == "sera"  # 17:00 Roma
    assert snapshot_kind_for(datetime(2026, 12, 20, 16, 30, tzinfo=timezone.utc)) == "sera"  # 17:30 Roma (ora solare)


# --- statistiche --------------------------------------------------------------------------------------
def test_normalize_statistics_maps_all_types():
    stats = normalize_statistics(_items("fixture_statistics"), 496, 492)
    assert stats is not None
    home, away = stats["home"], stats["away"]
    assert home == {
        "shots": 14, "sot": 6, "shots_inside": 9, "shots_outside": 5, "blocked": 4, "saves": 3, "corners": 7,
        "fouls": 12, "yellow": 2, "red": None, "possession": 55, "xg": 1.87, "offsides": 2,
    }
    assert away["red"] == 1 and away["possession"] == 45 and away["xg"] == 0.92 and away["sot"] == 4


def test_normalize_statistics_missing_team_is_none():
    assert normalize_statistics(_items("fixture_statistics")[:1], 496, 492) is None
    assert normalize_statistics([], 496, 492) is None


# --- eventi, formazioni, giocatori ------------------------------------------------------------------------
def test_normalize_events_sides_and_types():
    events = normalize_events(_items("fixture_events"), 496, 492)
    assert len(events) == 5
    assert events[0] == {
        "minute": 23, "extra": None, "type": "goal", "team": "home", "player": "D. Vlahovic", "player_id": 30410,
        "assist": "K. Yildiz", "assist_id": 1, "detail": "Normal Goal", "comments": None,
    }
    assert [e["type"] for e in events] == ["goal", "card", "subst", "card", "goal"]
    assert events[3]["team"] == "away" and events[3]["detail"] == "Red Card"
    assert events[4]["minute"] == 90 and events[4]["extra"] == 3


def test_normalize_lineups_official_when_both_start_xi():
    now = datetime(2026, 9, 21, 17, 50, tzinfo=timezone.utc)
    lineups, status = normalize_lineups(_items("fixture_lineups"), 489, 505, fetched_at=now)
    assert status == "ufficiali"
    assert lineups["home"]["formation"] == "3-5-2" and lineups["home"]["coach"] == "M. Allegri"
    assert len(lineups["home"]["starters"]) == 11 and len(lineups["away"]["starters"]) == 11
    assert lineups["home"]["starters"][0] == {"id": 301, "name": "M. Maignan", "pos": "G", "number": 16, "grid": "1:1"}
    assert len(lineups["home"]["bench"]) == 3
    assert lineups["fetched_at"] == now.isoformat()


def test_normalize_lineups_partial_is_not_official():
    items = _items("fixture_lineups")
    items[1]["startXI"] = []
    lineups, status = normalize_lineups(items, 489, 505, fetched_at=datetime.now(timezone.utc))
    assert status == "non_note" and lineups is not None
    assert normalize_lineups([], 489, 505, fetched_at=datetime.now(timezone.utc)) == (None, "non_note")


def test_normalize_players_minutes_started_rating():
    rows = normalize_players(_items("fixture_players"))
    assert len(rows) == 6
    by_id = {r["player_api_id"]: r for r in rows}
    base = {"team_api_id": 496, "player_api_id": 101, "player_name": "M. Di Gregorio", "position": "G", "minutes": 90, "started": True, "rating": 7.1}
    assert {k: by_id[101][k] for k in base} == base
    # V5 fase 2: tiri della stessa risposta (null = non registrato)
    assert (by_id[102]["shots_total"], by_id[102]["shots_on"]) == (4, 3)
    assert by_id[101]["shots_total"] is None and by_id[102]["fouls_committed"] is None
    assert by_id[103]["started"] is False and by_id[103]["minutes"] == 12
    assert by_id[104]["minutes"] == 0 and by_id[104]["rating"] is None
    assert by_id[202]["team_api_id"] == 492


# --- infortuni e classifica -----------------------------------------------------------------------------
def test_normalize_injuries_and_standings():
    inj = normalize_injuries(_items("injuries"))
    assert inj[0] == {"player_id": 30410, "player": "D. Vlahovic", "type": "Missing Fixture", "reason": "Knee Injury", "team_id": 496, "team": "Juventus", "fixture_id": 1010, "fixture_date": "2026-09-27T18:45:00+00:00"}
    table = normalize_standings(_items("standings"))
    assert [r["rank"] for r in table] == [1, 2, 3]
    assert table[0]["team"] == "Juventus" and table[0]["points"] == 9 and table[0]["gf"] == 8 and table[0]["ga"] == 2
    assert table[1]["form"] == "LWW" and table[1]["played"] == 3 and table[1]["goal_diff"] == 2


# --- quote -----------------------------------------------------------------------------------------------
def test_format_line_sign_convention():
    assert format_line(-0.5) == "-0.5"
    assert format_line(0.25) == "+0.25"
    assert format_line(0.0) == "0.0"
    assert format_line(-1.0) == "-1.0"
    assert format_line(1.75) == "+1.75"


def test_classify_bet_variants():
    assert classify_bet("Match Winner") == ("FT_1X2", {})
    assert classify_bet("Double Chance") == ("DOUBLE_CHANCE", {})
    assert classify_bet("Goals Over/Under") == ("FT_OVER_UNDER", {})
    assert classify_bet("First Half Winner") == ("HT_1X2", {})
    assert classify_bet("Half Time Result") == ("HT_1X2", {})
    assert classify_bet("Asian Handicap") == ("AH", {})
    assert classify_bet("Corners Over Under") == ("STAT", {"stat": "corners", "side": "total"})
    assert classify_bet("Total Corners") == ("STAT", {"stat": "corners", "side": "total"})
    assert classify_bet("Home Corners") == ("STAT", {"stat": "corners", "side": "home"})
    assert classify_bet("Corners Over Under - Away") == ("STAT", {"stat": "corners", "side": "away"})
    assert classify_bet("Cards Over/Under") == ("STAT", {"stat": "cards", "side": "total"})
    assert classify_bet("Away Cards") == ("STAT", {"stat": "cards", "side": "away"})
    assert classify_bet("Total Shots") == ("STAT", {"stat": "shots", "side": "total"})
    assert classify_bet("Home Total Shots") == ("STAT", {"stat": "shots", "side": "home"})
    assert classify_bet("Shots On Target") == ("STAT", {"stat": "sot", "side": "total"})
    assert classify_bet("Total Shots On Target") == ("STAT", {"stat": "sot", "side": "total"})
    assert classify_bet("Away Shots On Target") == ("STAT", {"stat": "sot", "side": "away"})
    assert classify_bet("Total ShotOnGoal") == ("STAT", {"stat": "sot", "side": "total"})
    assert classify_bet("Home Total ShotOnGoal") == ("STAT", {"stat": "sot", "side": "home"})
    assert classify_bet("Total Fouls") == ("STAT", {"stat": "fouls", "side": "total"})
    # fuori contratto
    assert classify_bet("Both Teams Score") is None
    assert classify_bet("HT/FT Double") is None
    assert classify_bet("Corners 1x2") is None
    assert classify_bet("Asian Handicap First Half") is None
    assert classify_bet("Goals Over/Under First Half") is None
    assert classify_bet("Player Shots On Target") is None
    assert classify_bet("Second Half Winner") is None


def test_normalize_bets_full_bet365_sample():
    bets = _items("odds_by_fixture")[0]["bookmakers"][0]["bets"]
    markets, unmapped = normalize_bets(bets)
    assert markets["HOME"] == 2.60 and markets["DRAW"] == 3.30 and markets["AWAY"] == 2.75
    assert markets["ONE_X"] == 1.45 and markets["ONE_TWO"] == 1.33 and markets["X_TWO"] == 1.50
    assert markets["OVER_2_5"] == 1.85 and markets["UNDER_2_5"] == 1.95
    assert markets["OVER_0_5"] == 1.03 and markets["UNDER_3_5"] == 1.35
    assert "OVER_4_5" not in markets  # oltre 3,5 non nel contratto
    assert markets["HOME_PT"] == 3.40 and markets["DRAW_PT"] == 2.10 and markets["AWAY_PT"] == 3.60
    # handicap asiatico: segno della squadra indicata, formato -0.5 / +0.25 / 0.0 / -1.0
    assert markets["AH_HOME:-0.5"] == 2.60
    assert markets["AH_AWAY:+0.5"] == 1.50
    # quarti, interi e linea zero non si registrano (solo linee a meta')
    assert not any(k in markets for k in ("AH_HOME:+0.25", "AH_AWAY:-0.25", "AH_HOME:0.0", "AH_AWAY:0.0", "AH_HOME:-1.0", "AH_AWAY:+1.0"))
    # statistiche
    assert markets["STAT:corners:total:over:9.5"] == 1.85 and markets["STAT:corners:total:under:10.5"] == 1.60
    assert not any(k.startswith("STAT:corners:total:over:10.0") for k in markets)  # linea intera scartata
    assert markets["STAT:corners:home:over:4.5"] == 1.70
    assert markets["STAT:corners:away:under:5.5"] == 1.65
    assert markets["STAT:cards:total:over:4.5"] == 1.80
    assert markets["STAT:cards:home:over:1.5"] == 1.60
    assert markets["STAT:cards:away:under:2.5"] == 1.75
    assert markets["STAT:sot:total:over:8.5"] == 1.90
    assert markets["STAT:sot:home:under:3.5"] == 2.15
    assert markets["STAT:sot:away:over:6.5"] == 1.85
    assert markets["STAT:shots:total:over:24.5"] == 1.95
    assert markets["STAT:shots:home:over:12.5"] == 1.90
    assert markets["STAT:fouls:total:over:24.5"] == 1.88
    assert set(unmapped) == {"Both Teams Score", "HT/FT Double", "Corners 1x2", "Player Shots On Target"}


def test_normalize_bets_split_asian_line_is_averaged():
    # API-Football scrive la linea di casa su entrambi i lati: "Away -0.5/-1" = ospite +0,75
    markets, _ = normalize_bets([{"name": "Asian Handicap", "values": [{"value": "Home -0.5, -1", "odd": "3.00"}, {"value": "Away -0.5/-1", "odd": "1.40"}]}])
    assert markets == {}  # linea a quarti: scartata


def test_normalize_odds_item_filters_bookmakers():
    item = _items("odds_by_fixture")[0]
    out = normalize_odds_item(item, bookmaker_ids={8, 3})
    assert set(out) == {8, 3}
    assert out[3].bookmaker_name == "Betfair"
    assert out[3].markets["AH_HOME:-0.5"] == 3.10 and out[3].markets["AH_AWAY:+0.5"] == 1.36
    assert out[3].unmapped_bets == []
    everything = normalize_odds_item(item)
    assert 11 in everything


def test_market_family():
    assert market_family("HOME") == "FT_1X2"
    assert market_family("ONE_X") == "DOUBLE_CHANCE"
    assert market_family("UNDER_2_5") == "FT_OVER_UNDER"
    assert market_family("DRAW_PT") == "HT_1X2"
    assert market_family("AH_AWAY:+0.5") == "AH"
    assert market_family("STAT:sot:away:over:6.5") == "STAT:sot"
    assert market_family("BTTS") is None


# --- mercati giocatore (05/12/2026) ---------------------------------------------------------------------------------
def test_player_bets_are_kept_raw_and_read():
    from app.services.cecchino_v4.live.normalize import normalize_bets, parse_player_value, player_bets_of, player_lines_of

    bets = [
        {"id": 1, "name": "Match Winner", "values": [{"value": "Home", "odd": "2.00"}]},
        {"id": 2, "name": "Home Player Shots On Target", "values": [{"value": "Rasmus Højlund - Over 1.5", "odd": "3.40"}]},
        {"id": 3, "name": "Away Player Shots", "values": [{"value": "Nikola Krstović 2+", "odd": "1.90"}]},
        {"id": 4, "name": "Anytime Goal Scorer", "values": [{"value": "Rasmus Højlund", "odd": "2.50"}]},
        {"id": 5, "name": "Player Fouls Committed", "values": [{"value": "Over", "odd": "1.70", "handicap": "1"}]},
    ]
    markets, unmapped = normalize_bets(bets)
    assert markets == {"HOME": 2.0} and "Home Player Shots On Target" in unmapped  # i mercati di squadra non cambiano
    raw = player_bets_of(bets)
    assert [b["bet"] for b in raw] == ["Home Player Shots On Target", "Away Player Shots", "Anytime Goal Scorer", "Player Fouls Committed"]
    lines = player_lines_of(raw)
    sot, shots, goal, fouls = lines
    assert sot == {"market": "sot", "bet": "Home Player Shots On Target", "side": "home", "player_name": "Rasmus Højlund",
                   "direction": "over", "line": 1.5, "odd": 3.4}
    assert (shots["market"], shots["side"], shots["player_name"], shots["line"]) == ("shots", "away", "Nikola Krstović", 1.5)
    assert (goal["market"], goal["player_name"], goal["direction"]) == ("goal", "Rasmus Højlund", None)
    assert (fouls["market"], fouls["direction"], fouls["line"]) == ("fouls", "over", 0.5)
    assert parse_player_value("Player Shots", {"value": "X", "odd": "1.00"}) is None


def test_bet365_shots_on_target_total_is_two_plus_for_both_teams():
    from app.services.cecchino_v4.live.normalize import parse_player_value

    sot = parse_player_value("Away Player Shots On Target Total", {"value": "Raphinha", "odd": "17.00"})
    assert sot == {"market": "sot", "bet": "Away Player Shots On Target Total", "side": None, "player_name": "Raphinha",
                   "direction": "over", "line": 1.5, "odd": 17.0}
    plain = parse_player_value("Away Player Shots", {"value": "Raphinha", "odd": "2.10"})
    assert (plain["side"], plain["direction"], plain["line"]) == ("away", None, None)  # senza linea nota resta grezzo


def test_player_names_link_only_when_unique():
    from app.services.cecchino_v4.live.normalize import fold_name, link_player_name

    assert fold_name("R. Højlund") == "r hojlund"
    cands = [(1, "R. Højlund", "home"), (2, "S. McTominay", "home"), (3, "N. Krstović", "away"), (4, "A. Krstović", "away")]
    assert link_player_name("Rasmus Højlund", cands) == (1, "home")
    assert link_player_name("Nikola Krstovic", cands, "away") == (3, "away")  # stessa iniziale
    assert link_player_name("Marco Krstovic", cands) is None  # due Krstović, iniziale diversa: non si indovina
    assert link_player_name("Scott McTominay", cands, "away") is None  # lato sbagliato
    assert link_player_name("", cands) is None


# --- titolari dalla formazione finale (08/12/2026) ------------------------------------------------------------
def test_same_player_recognises_two_spellings():
    from app.services.cecchino_v4.live.normalize import same_player

    assert same_player("J. Schaken", "Jerayno Schaken") and same_player("Ángel Recio", "A. Recio")
    assert same_player("Adrián Rodríguez", "Adrian Rodriguez del Rosario")
    assert not same_player("Jack Hunt", "Alex Hunt") and not same_player("Rafita", "Rafael Sanchez")
    assert not same_player("", "Rafita") and same_player("Rafita", "rafita")


def test_normalize_players_keeps_every_player_without_code():
    from app.services.cecchino_v4.live.normalize import synthetic_player_id

    items = [{"team": {"id": 9}, "players": [
        {"player": {"id": 0, "name": "Primo Ignoto"}, "statistics": [{"games": {"minutes": 90, "substitute": False}}]},
        {"player": {"id": None, "name": "Secondo Ignoto"}, "statistics": [{}]},
        {"player": {"id": 0, "name": ""}, "statistics": [{}]},
    ]}]
    rows = normalize_players(items)
    assert [r["player_name"] for r in rows] == ["Primo Ignoto", "Secondo Ignoto"]
    assert rows[0]["player_api_id"] == synthetic_player_id(9, "primo ignoto") < 0  # stabile: stesso nome, stesso codice
    assert rows[1]["player_api_id"] < 0 and rows[1]["player_api_id"] != rows[0]["player_api_id"]
    assert synthetic_player_id(8, "Primo Ignoto") != rows[0]["player_api_id"]


def test_reconcile_roster_marks_exactly_eleven_starters():
    from app.services.cecchino_v4.live.normalize import reconcile_roster, synthetic_player_id

    def xi(team, entries):
        return {"team": {"id": team}, "startXI": [{"player": {"id": i, "name": n, "pos": "M"}} for i, n in entries]}

    def row(team, pid, name, minutes=90):
        # appena finita la partita il fornitore segna tutti come titolari
        return {"team_api_id": team, "player_api_id": pid, "player_name": name, "minutes": minutes, "started": True}

    home = [(i, f"Casa {i}") for i in range(1, 12)]
    away = [(100 + i, f"Ospite {i}") for i in range(1, 9)] + [(None, "Jerayno Schaken"), (500, "A. Recio"), (600, "B. Lawal")]
    players = [row(1, i, f"Casa {i}") for i in range(1, 12)] + [row(1, 50, "Riserva Casa", 20)]
    players += [row(2, 100 + i, f"Ospite {i}") for i in range(1, 9)]
    players += [
        row(2, synthetic_player_id(2, "Jerayno Schaken"), "Jerayno Schaken"),  # senza codice anche nelle statistiche
        row(2, synthetic_player_id(2, "Ángel Recio"), "Ángel Recio"),  # codice solo nella formazione
        row(2, 700, "Riserva Ospite", 30),
    ]
    out, ok = reconcile_roster([xi(1, home), xi(2, away)], players)
    assert ok
    assert [sum(1 for p in out if p["team_api_id"] == team and p["started"]) for team in (1, 2)] == [11, 11]
    by = {p["player_name"]: p for p in out}
    assert not by["Riserva Casa"]["started"] and not by["Riserva Ospite"]["started"]
    assert by["Jerayno Schaken"]["started"] and by["Jerayno Schaken"]["player_api_id"] < 0
    assert by["Ángel Recio"]["started"] and by["Ángel Recio"]["player_api_id"] == 500
    lawal = by["B. Lawal"]  # titolare che manca dalle statistiche: riga dalla formazione, solo il segno titolare
    assert lawal["lineup_only"] and lawal["started"] and (lawal["player_api_id"], lawal["position"], lawal["minutes"]) == (600, "M", 0)
    assert all(p["started"] for p in players) and len(out) == len(players) + 1  # le righe in ingresso non si toccano
    # formazione finale senza undici titolari per squadra: si lascia tutto com'e'
    same, ok = reconcile_roster([xi(1, home[:10]), xi(2, away)], players)
    assert not ok and same is players
    assert reconcile_roster([xi(1, home)], players)[1] is False and reconcile_roster([], players)[1] is False
