"""Capitolato di Giovanni del 24/11/2026: stati dei segni, R1/R2, motivazione, meteo, zone, foto."""

from __future__ import annotations

import io
import os
from datetime import datetime, timezone
from types import SimpleNamespace

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/test")

from app.services.analyst.motivation import (
    STATUS_DECIDED,
    STATUS_GOAL,
    STATUS_NONE,
    STATUS_SAFETY,
    close_games,
    end_of_season,
    fasce,
    motivation_alerts,
    team_status,
    turnover_alert,
)
from app.services.analyst.rules import DEFAULT_RULES, clean_rules, rules_version
from app.services.analyst.signs import (
    STATE_BLOCKED,
    STATE_CHECK,
    STATE_OUT,
    STATE_PLAYABLE,
    evaluate_row,
    half_up,
    sign_state,
    used_quotes,
)
from app.services.analyst.weather import clean_city, parse_forecast, pick_place, weather_view
from app.services.analyst.zones import parse_standings

RULES = {**DEFAULT_RULES}


def _home(points: int = 7, hts: tuple[str, ...] = ("0-1", "0-1", "1-0", "0-0", "1-0")) -> dict:
    return {"enough": True, "points": points, "max_points": 15, "results": [{"ht": h} for h in hts]}


# --- modifiche 1-3: Juve Stabia - Catanzaro (24/11/2026, quote delle 06:03) -------------------------


def test_juve_stabia_catanzaro_four_signs():
    x = sign_state(RULES, "DRAW", 3.50, 3.75, "Scala 1X", _home())
    assert x["state"] == STATE_PLAYABLE and round(x["value"] * 100) == -7
    xpt = sign_state(RULES, "DRAW_PT", 2.30, 2.09, "Scala 1X", _home())
    assert xpt["state"] == STATE_PLAYABLE and round(xpt["value"] * 100) == 10
    over = sign_state(RULES, "OVER_2_5", 1.75, 2.26, "Scala 1X", _home())
    assert over["state"] == STATE_BLOCKED
    assert over["reasons"][0]["text"] == "R1 · book 23% sotto il Cecchino"
    over_pt = sign_state(RULES, "OVER_PT_0_5", 1.30, 1.56, "Scala 1X", _home())
    assert over_pt["state"] == STATE_BLOCKED
    assert over_pt["reasons"][0]["text"] == "R1 · book 17% sotto il Cecchino"


def test_out_of_range_only_for_the_quota_avoid_is_blocked():
    # correttivi del 04/12/2026 (prompt 9): "fuori fascia" solo per la quota; il segno da evitare va nei bloccati
    assert sign_state(RULES, "DRAW", 4.20, 4.0, None, None)["state"] == STATE_OUT  # oltre 3,80
    avoid = sign_state(RULES, "OVER_3_5", 3.0, 3.0, None, None)
    assert avoid["state"] == STATE_BLOCKED and avoid["reasons"][0]["code"] == "segno_da_evitare"


def test_anomaly_over_30_percent_is_a_block():
    # decisione di Giovanni del 05/12/2026: l'anomalia su un segno e' un blocco (prima "da verificare")
    s = sign_state(RULES, "DRAW", 3.60, 2.70, None, _home())  # valore +33%
    assert s["state"] == STATE_BLOCKED and s["state"] != STATE_CHECK
    assert s["reasons"][0] == {"code": "anomalia", "rule": "anomalia", "text": "anomalia: book 33% sopra il Cecchino", "short": "anomalia"}


def test_every_reason_is_shown_not_only_the_first():
    # Over 2,5 a 2,10 con Cecchino 2,80: oltre la quota massima 2,00 E R1 25% sotto il Cecchino
    rules = {**RULES, "markets": {**RULES["markets"], "OVER_2_5": {"min": 1.5, "max": 2.0}}}
    s = sign_state(rules, "OVER_2_5", 2.10, 2.80, None, _home())
    assert s["state"] == STATE_BLOCKED
    assert [r["code"] for r in s["reasons"]] == ["sopra_massimo", "r1"]
    assert s["reasons"][1]["text"] == "R1 · book 25% sotto il Cecchino"
    # 1X a 1,70 con Cecchino 1,20: oltre la quota massima e anomalia +42%
    rules = {**RULES, "markets": {**RULES["markets"], "ONE_X": {"min": 1.2, "max": 1.55}}}
    s = sign_state(rules, "ONE_X", 1.70, 1.20, None, _home())
    assert [r["code"] for r in s["reasons"]] == ["sopra_massimo", "anomalia"] and s["state"] == STATE_BLOCKED


def test_single_figure_for_the_minimum_and_disagreement_on_one_two():
    from app.services.analyst.rules import quota_warnings
    from app.services.analyst.signs import disagreement

    rules = {**RULES, "markets": {**RULES["markets"], "UNDER_2_5": {"min": 2.0}}}
    assert quota_warnings(rules, "UNDER_2_5", 1.70, 1.56)[0]["text"] == "Sotto la quota minima 2,00"
    signs = [
        {"key": "HOME", "label": "1", "value": 0.63, "prob_cecchino": 0.53, "prob_book": 0.30},
        {"key": "DRAW", "label": "X", "value": 0.9, "prob_cecchino": 0.2, "prob_book": 0.3},
        {"key": "AWAY", "label": "2", "value": -0.63, "prob_cecchino": 0.17, "prob_book": 0.42},
    ]
    assert [d["key"] for d in disagreement(RULES, signs)] == ["HOME", "AWAY"]
    assert disagreement(RULES, [{**signs[0], "value": 0.2}]) == []


def test_squilibrio_no_under_is_a_block_with_the_site_text():
    s = sign_state(RULES, "UNDER_3_5", 1.90, 1.50, "Squilibrio", _home())
    assert s["state"] == STATE_BLOCKED and s["reasons"][0]["text"] == "squilibrio: niente Under"


def test_r2_home_is_only_a_note_by_default_and_blocks_when_switched_on():
    s = sign_state(RULES, "ONE_X", 1.40, 1.45, None, _home(points=3))
    assert s["state"] == STATE_PLAYABLE
    assert s["notes"][0]["text"] == "R2 · casa 3 punti su 15 in casa"
    on = sign_state({**RULES, "r2_home_block": True}, "ONE_X", 1.40, 1.45, None, _home(points=3))
    assert on["state"] == STATE_BLOCKED and on["reasons"][0]["code"] == "r2_casa"


def test_r2_over_pt_with_three_zero_zero_at_half_time():
    s = sign_state(RULES, "OVER_PT_0_5", 1.40, 1.45, None, _home(hts=("0-0", "0-0", "1-0", "0-0", "2-1")))
    assert s["state"] == STATE_BLOCKED
    assert s["reasons"][0]["text"] == "R2 · casa 3 volte 0-0 al PT su 5"


def test_half_up_rounding():
    assert half_up(12.5) == 13 and half_up(12.49) == 12


def test_second_read_replaces_the_morning_quote():
    quotes = [{"key": "UNDER_3_5", "label": "Under 3.5", "quota": 1.40}, {"key": "DRAW", "label": "X", "quota": 3.5}]
    move = {"status": "ok", "read_at": "2026-11-23T18:15:00+00:00", "markets": [{"key": "UNDER_3_5", "later_quota": 1.30}]}
    used = used_quotes(quotes, move, "2026-11-23T05:00:00+00:00")
    assert used["UNDER_3_5"]["q"] == 1.30 and used["UNDER_3_5"]["source"] == "t75"
    assert round(used["UNDER_3_5"]["change"] * 100, 1) == -7.1
    assert used["DRAW"]["q"] == 3.5 and used["DRAW"]["source"] == "morning"
    # 1,40 si compra, 1,30 e' fuori fascia (minimo 1,35 in questa prova) solo sull'ultima lettura
    row = {
        "quotes": [{**q, "group": "", "quota_cecchino": None} for q in quotes],
        "odds_move": move,
        "odds_checked_at": "2026-11-23T05:00:00+00:00",
        "kickoff": "2026-11-23T19:30:00+00:00",
        "blocks": {},
    }
    ev = evaluate_row({**RULES, "markets": {"UNDER_3_5": {"min": 1.35}}}, row)
    under = next(s for s in ev["signs"] if s["key"] == "UNDER_3_5")
    assert under["state"] == STATE_OUT and under["q"] == 1.30
    assert ev["second_read"]["done"] is True


def test_counts_and_second_read_due_time():
    row = {
        "quotes": [
            {"key": "DRAW", "label": "X", "group": "", "quota": 3.50, "quota_cecchino": 3.75},
            {"key": "OVER_2_5", "label": "Over 2.5", "group": "", "quota": 1.75, "quota_cecchino": 2.26},
        ],
        "odds_move": None,
        "odds_checked_at": "2026-11-24T05:03:00+00:00",
        "kickoff": "2026-11-24T18:00:00+00:00",
        "match_type": "Scala 1X",
        "blocks": {"forma_casa": _home()},
    }
    ev = evaluate_row(RULES, row)
    assert ev["counts"]["playable"] == 1 and ev["counts"]["blocked"] == 1
    assert ev["second_read"]["due"].startswith("2026-11-24T16:45")


def test_rules_version_and_admin_fields():
    assert rules_version(RULES) == "R1 10% + R2 PT · 26 nov 2026"
    clean = clean_rules({"r1_pct": 12, "r2_home_block": True, "markets": {}}, set())
    assert clean["r1_pct"] == 12 and clean["r2_home_block"] is True and clean["r2_pt_block"] is True


# --- modifica 17: motivazione -----------------------------------------------------------------------


def _table(points: list[int], wins: list[int] | None = None) -> list[dict]:
    wins = wins or [p // 3 for p in points]
    return [{"rank": i + 1, "team_id": i + 1, "points": p, "won": w} for i, (p, w) in enumerate(zip(points, wins))]


ZONES20 = {"1": "Champions League", "2": "Champions League", "3": "Champions League", "4": "Champions League", "17": None, "18": "Relegation", "19": "Relegation", "20": "Relegation"}


def test_fasce_need_descriptions():
    assert fasce({}, 20) is None
    z = fasce(ZONES20, 20)
    assert z[0] == "titolo" and z[1] == "obiettivo" and z[9] == "centro" and z[19] == "pericolo"


def test_team_status_two_rounds_from_the_end():
    pts = [85, 75, 60, 58, 54, 48, 46, 45, 44, 43, 42, 41, 40, 39, 38, 37, 36, 30, 20, 15]
    table = _table(pts)
    left = {i + 1: 2 for i in range(20)}
    zones = fasce(ZONES20, 20)
    champion = team_status(1, table, left, zones, descriptions=ZONES20)
    assert champion["status"] == STATUS_DECIDED and "campione" in champion["text"]
    second = team_status(2, table, left, zones, descriptions=ZONES20)
    assert second["status"] == STATUS_DECIDED and "(2ª)" in second["text"]
    last = team_status(20, table, left, zones, descriptions=ZONES20)
    assert last["status"] == STATUS_DECIDED and "retrocessa" in last["text"]
    fourth = team_status(4, table, left, zones, descriptions=ZONES20)
    assert fourth["status"] == STATUS_GOAL
    seventeenth = team_status(17, table, left, zones, descriptions=ZONES20)
    assert seventeenth["status"] == STATUS_SAFETY
    # 26/11 (Giovanni): centro deciso a piu' di 6 punti da entrambe le zone = senza obiettivi (43: 15 sotto, 13 sopra)
    middle = team_status(10, table, left, zones, descriptions=ZONES20)
    assert middle["status"] == STATUS_NONE and middle["text"].startswith("senza obiettivi (centro classifica deciso: 15 punti sotto")
    # con la regola del 24/11 restava "posizione decisa"
    old = team_status(10, table, left, zones, descriptions=ZONES20, middle_none_gap=None)
    assert old["status"] == STATUS_DECIDED and "centro classifica" in old["text"]
    # a 6 punti o meno da una zona resta "posizione decisa"
    near = _table([85, 75, 60, 58, 54, 48, 46, 45, 44, 43, 42, 41, 40, 39, 38, 37, 36, 37, 20, 15])
    assert team_status(16, near, left, zones, descriptions=ZONES20)["status"] != STATUS_NONE


def test_brazil_tie_on_points_is_decided_by_wins():
    pts = [70, 64, 50]
    table = _table(pts, wins=[22, 18, 14])
    left = {1: 2, 2: 2, 3: 2}
    zones = ["titolo", "obiettivo", "centro"]
    # la seconda puo' arrivare a 70 punti ma con al massimo 20 vittorie: la prima ne ha gia' 22
    assert team_status(2, table, left, zones, descriptions={}, wins_tiebreak=True)["text"].startswith("posizione decisa")
    assert team_status(2, table, left, zones, descriptions={}, wins_tiebreak=False)["status"] == STATUS_GOAL


def test_close_games_and_turnover_alerts():
    schedule = {
        "home": {"last": {"days": 2, "league_match": True}, "next": {"days": 5, "league_match": True}, "games_7": 2},
        "away": {"last": {"days": 4, "league_match": True}, "next": {"days": 4, "league_match": False, "competition": "CONMEBOL Libertadores"}, "games_7": 2},
    }
    a = close_games("Chapecoense", "Palmeiras", schedule)
    assert a["code"] == "ravvicinata"
    assert "Chapecoense ha giocato 2 giorni fa (campionato)" in a["text"] and "Palmeiras ha 2 gare in 7 giorni" in a["text"]
    alerts = motivation_alerts(
        home="Chapecoense",
        away="Palmeiras",
        home_status={"status": STATUS_DECIDED},
        away_status={"status": STATUS_DECIDED},
        remaining=None,
        favorite="away",
        schedule=schedule,
    )
    codes = [x["code"] for x in alerts]
    assert codes == ["senza_motivazioni"]
    # 05/12/2026 (correttivi, prompt 1): il turnover vale in ogni giornata, anche per una squadra in lotta
    t = turnover_alert("Chapecoense", "Palmeiras", schedule)
    assert t["label"] == "⚠ turnover: Palmeiras"
    assert t["text"] == "⚠ possibile turnover: Palmeiras gioca CONMEBOL Libertadores tra 4 giorni"
    assert turnover_alert("A", "B", None) is None
    assert close_games("A", "B", {"home": {"last": {"days": 3}, "next": {"days": 4}, "games_7": 1}, "away": None}) is None


def test_p27_and_hypothesis_two():
    p27 = motivation_alerts(home="A", away="B", home_status={"status": STATUS_DECIDED}, away_status={"status": STATUS_GOAL}, remaining=None, favorite="home", schedule=None)
    assert p27[0]["code"] == "p27"
    h2 = motivation_alerts(home="A", away="B", home_status={"status": STATUS_NONE}, away_status={"status": STATUS_SAFETY}, remaining=None, favorite="home", schedule=None)
    # la casa favorita senza obiettivi contro una squadra in lotta: P27 senza obiettivi (26/11) e ipotesi 2
    assert [x["code"] for x in h2] == ["p27_senza", "ipotesi_2"]
    away_fav = motivation_alerts(home="A", away="B", home_status={"status": STATUS_NONE}, away_status={"status": STATUS_SAFETY}, remaining=None, favorite="away", schedule=None)
    assert [x["code"] for x in away_fav] == ["ipotesi_2"]


def test_end_of_season_only_in_the_last_eight_rounds_and_nd_without_zones():
    remaining = {"home": {"games": 26, "exact": False}, "away": {"games": 26, "exact": False}}
    assert end_of_season(home_id=1, away_id=2, home="A", away="B", remaining=remaining, table=_table([10, 9]), left={1: 26, 2: 26}, zones_row=None, country=None, favorite=None, schedule=None) is None
    # 05/12/2026 (risposte di Giovanni): con il conteggio "circa" solo etichetta e stato, nessun avviso
    near = {"home": {"games": 6, "exact": False}, "away": {"games": 6, "exact": False}}
    circa = end_of_season(home_id=1, away_id=2, home="A", away="B", remaining=near, table=_table([10, 9]), left={1: 6, 2: 6}, zones_row=None, country=None, favorite=None, schedule=None)
    assert circa["label"] == "⚑ ultime circa 6 giornate" and circa["alerts"] == [] and circa["exact"] is False
    last = {"home": {"games": 1, "exact": True, "season_games": 38}, "away": {"games": 1, "exact": True, "season_games": 38}}
    out = end_of_season(home_id=1, away_id=2, home="A", away="B", remaining=last, table=_table([10, 9]), left={1: 1, 2: 1}, zones_row=None, country=None, favorite=None, schedule=None)
    assert out["label"] == "⚑ ultima giornata · 38 di 38"
    exact = {"home": {"games": 6, "exact": True}, "away": {"games": 6, "exact": True}}
    out = end_of_season(home_id=1, away_id=2, home="A", away="B", remaining=exact, table=_table([10, 9]), left={1: 6, 2: 6}, zones_row=None, country=None, favorite=None, schedule=None)
    # 05/12/2026 sera (prompt A): mai «motivazione n.d.» senza il motivo
    assert out["label"] == "⚑ ultime 6 giornate" and out["text"].startswith("motivazione n.d.: zone della classifica non note")


def test_parse_standings_single_and_groups():
    one = [{"league": {"standings": [[{"rank": 1, "description": "Promotion - Serie A"}, {"rank": 2, "description": None}]]}}]
    assert parse_standings(one) == ("ok", 2, {"1": "Promotion - Serie A", "2": None})
    two = [{"league": {"standings": [[{"rank": 1}], [{"rank": 1}]]}}]
    assert parse_standings(two)[0] == "groups"
    assert parse_standings([])[0] == "nd"


# --- modifiche 5 e 13: meteo ------------------------------------------------------------------------


def test_weather_city_country_and_forecast():
    assert clean_city("Napoli (NA)") == "Napoli" and clean_city("Castellammare di Stabia, Campania") == "Castellammare di Stabia"
    results = [{"name": "Boston", "country": "United States", "latitude": 42.3, "longitude": -71.0}, {"name": "Boston", "country": "United Kingdom", "latitude": 52.9, "longitude": -0.02}]
    assert pick_place(results, "England")["latitude"] == 52.9
    assert pick_place(results, "Italy") is None
    body = {"hourly": {"time": ["2026-11-24T16:00", "2026-11-24T17:00", "2026-11-24T18:00", "2026-11-24T19:00", "2026-11-24T20:00"], "temperature_2m": [15, 14.5, 14, 13, 12], "precipitation": [0, 0, 0, 0.2, 0], "wind_speed_10m": [10, 12, 12, 9, 8], "weather_code": [3, 3, 3, 61, 3]}}
    hourly = parse_forecast(body)
    w = SimpleNamespace(status="ok", hourly_json=hourly, fetched_at=datetime(2026, 11, 24, 6, 0, tzinfo=timezone.utc))
    view = weather_view(w, datetime(2026, 11, 24, 18, 0, tzinfo=timezone.utc))
    assert view["kickoff"]["temperature"] == 14 and view["kickoff"]["icon"] == "☁"
    assert len(view["hours"]) == 5
    assert weather_view(SimpleNamespace(status="nd", hourly_json=None, fetched_at=None), None)["status"] == "nd"


# --- modifica 18: foto ------------------------------------------------------------------------------


def test_photo_is_resized_and_loses_exif():
    from PIL import Image

    from app.services.analyst.photos import TOO_BIG, PhotoError, process_photo

    img = Image.new("RGB", (3200, 1600), (200, 10, 10))
    exif = Image.Exif()
    exif[0x010F] = "Telefono di prova"  # Make
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    data, width, height = process_photo(buf.getvalue())
    assert (width, height) == (1600, 800)
    assert not Image.open(io.BytesIO(data)).getexif()
    try:
        process_photo(b"x" * (5 * 1024 * 1024 + 1))
    except PhotoError as exc:
        assert str(exc) == TOO_BIG
    else:  # pragma: no cover
        raise AssertionError("una foto oltre 5 MB va rifiutata")


def test_quota_gap_over_three_percent():
    from app.routes.analyst_journal import quota_gap

    assert quota_gap(1.80, 1.80) is None
    assert quota_gap(1.85, 1.80) is None  # +2,8%: nessun avviso
    gap = quota_gap(1.90, 1.80)
    assert gap["text"] == "La quota presa è diversa da quella del tool di 6%: controlla"

def test_motivation_exam_rebuilds_the_last_rounds_of_a_season():
    from datetime import date, timedelta

    from app.services.analyst.motivation_exam import season_games, summarize

    teams = list("ABCDEFGH")
    matches, n = [], 0
    for i, h in enumerate(teams):
        for a in teams[i + 1 :]:
            n += 1
            matches.append(
                SimpleNamespace(
                    id=n,
                    match_date=date(2026, 1, 1) + timedelta(days=n // 4),
                    home_team=h,
                    away_team=a,
                    ft_home_goals=(n * 7) % 3,
                    ft_away_goals=(n * 5) % 2,
                    bet365_home=2.0,
                    bet365_away=3.5,
                )
            )
    rows = season_games(matches, "D2")
    assert len(rows) == 28  # ogni squadra gioca 7 gare: tutte nelle ultime 8 giornate
    assert all("old" in r and "new" in r for r in rows)
    out = summarize(rows)
    assert set(out) >= {"casa_motivata", "ipotesi_2", "games_last_rounds"}
    assert out["casa_motivata"]["added"]["games"] <= out["casa_motivata"]["after"]["games"]


def test_second_read_only_for_games_with_a_sign_in_range():
    from app.services.analyst.odds_reads import READ_UNTIL, has_sign_in_range

    assert READ_UNTIL is None  # fissa dal 26/11/2026
    rows = [
        {"market_key": "HOME", "quota_book": 1.20, "quota_cecchino": 1.25},
        {"market_key": "DRAW", "quota_book": 6.0, "quota_cecchino": 5.5},
        {"market_key": "AWAY", "quota_book": 12.0, "quota_cecchino": 10.0},
        {"market_key": "OVER_3_5", "quota_book": 2.0, "quota_cecchino": 2.0},
    ]
    outside = SimpleNamespace(kpi_panel_json={"rows": rows})
    assert has_sign_in_range(RULES, outside) is False
    inside = SimpleNamespace(kpi_panel_json={"rows": rows + [{"market_key": "ONE_X", "quota_book": 1.40, "quota_cecchino": 1.45}]})
    assert has_sign_in_range(RULES, inside) is True


def test_weather_uses_the_home_team_city_when_the_venue_has_none():
    from app.services.analyst.weather import home_city

    team = SimpleNamespace(raw_json={"venue": {"city": "Castellammare di Stabia, Campania"}})

    class Db:
        def get(self, _model, _id):
            return team

    cache: dict = {}
    assert home_city(Db(), 5, cache) == "Castellammare di Stabia"
    assert cache[5] == "Castellammare di Stabia"


# --- 03/12/2026, blocco A: penalita' in classifica ---------------------------------------------------


def test_official_points_and_penalty_from_the_standings():
    from app.services.analyst.zones import parse_points

    response = [
        {
            "league": {
                "standings": [
                    [
                        {"rank": 16, "team": {"id": 517}, "points": 12, "all": {"played": 13, "win": 3, "draw": 3}},
                        {"rank": 17, "team": {"id": 514}, "points": 12, "all": {"played": 14, "win": 4, "draw": 4}},
                    ]
                ]
            }
        }
    ]
    pts = parse_points(response)
    assert pts["514"]["penalty"] == -4  # Juve Stabia: 4V 4N = 16 sul campo, 12 ufficiali
    assert pts["517"]["penalty"] == 0
    assert parse_points([{"league": {"standings": [[{"team": {"id": 1}, "points": 3, "all": {}}], [{"team": {"id": 2}, "points": 3, "all": {}}]]}}]) is None


def test_standings_and_table_use_official_points():
    from app.services.analyst.table import _table, standings

    games = [(1, 2, 2, 0), (3, 4, 1, 1), (2, 3, 1, 0)]  # squadra 1: 3 punti, squadra 2: 3, squadra 3: 1, squadra 4: 1
    ranks, _ = standings(games)
    assert ranks[1] == 1
    ranks_pen, _ = standings(games, {1: -4})
    assert ranks_pen[1] == 4  # con 4 punti tolti scende in fondo
    table = _table(games, {}, "total", {1: -4})
    row = next(r for r in table if r["team_id"] == 1)
    assert (row["points"], row["points_field"], row["penalty"]) == (-1, 3, -4)
    home = _table(games, {}, "home", {1: -4})
    assert next(r for r in home if r["team_id"] == 1)["penalty"] == 0  # casa e fuori: punti del campo


# --- 03/12/2026: Report (prompt 15, 18, 21) -----------------------------------------------------------


def _entry(i, *, user=1, day="2026-11-29", created=0, kickoff_min=0, outcome="won", units=0.5, answers=None, prob=None):
    from datetime import date, timedelta

    base = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)
    return SimpleNamespace(
        id=i,
        user_id=user,
        match_date=date.fromisoformat(day),
        created_at=base + timedelta(minutes=created),
        kickoff=base + timedelta(hours=8, minutes=kickoff_min),
        outcome=outcome,
        profit_units=units if outcome == "won" else -1.0,
        answers_json=answers,
        tool_json={"probability": prob} if prob is not None else {},
    )


def test_advice_beyond_day_and_same_slot():
    from app.services.analyst.report_extras import advice_beyond

    plays = [_entry(i, created=i, kickoff_min=i * 60) for i in range(1, 6)]  # 5 giocate, orari diversi
    assert advice_beyond(plays, day_limit=3, slot_limit=2) == {4, 5}  # dalla 4ª in poi
    slot = [_entry(i, created=i, kickoff_min=i * 5) for i in range(1, 4)]  # 3 gare entro 15 minuti
    assert advice_beyond(slot, day_limit=10, slot_limit=2) == {3}


def test_answer_stats_and_probability_bands():
    from app.services.analyst.report_extras import answer_stats, prob_bands

    plays = [_entry(i, answers={"assenze": "si"}, outcome="won" if i % 2 else "lost", prob=0.72) for i in range(1, 7)]
    stats = answer_stats(plays)
    assert stats["assenze:si"]["settled"] == 6 and stats["assenze:si"]["won"] == 3
    bands = {b["band"]: b for b in prob_bands(plays)}
    assert bands["70-75"]["settled"] == 6 and bands["oltre 80"]["settled"] == 0
