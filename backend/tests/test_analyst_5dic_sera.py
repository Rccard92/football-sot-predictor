"""Prompt di Giovanni del 05/12/2026 sera (A-L + M): ogni errore chiuso con un controllo che fallisce se torna."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/test")

SIGNS_19 = (
    "HOME", "DRAW", "AWAY", "ONE_X", "X_TWO", "ONE_TWO", "OVER_1_5", "UNDER_1_5", "OVER_2_5", "UNDER_2_5",
    "OVER_3_5", "UNDER_3_5", "HOME_PT", "DRAW_PT", "AWAY_PT", "OVER_PT_0_5", "UNDER_PT_0_5", "OVER_PT_1_5", "UNDER_PT_1_5",
)


def test_f_second_read_updates_every_sign_not_only_the_nine_of_the_movement():
    # prompt F: dopo la 2ª lettura tutti i segni usano la quota delle 17:54, non solo i 9 mercati del movimento
    from app.services.analyst.signs import used_quotes

    quotes = [{"key": k, "quota": 2.0} for k in SIGNS_19]
    move = {
        "status": "ok",
        "read_at": "2026-12-05T16:54:00+00:00",
        "markets": [{"key": "HOME", "later_quota": 1.9}],
        "quotes": {k: 1.8 for k in SIGNS_19},
    }
    used = used_quotes(quotes, move, "2026-12-05T05:17:00+00:00")
    assert all(used[k]["source"] == "t75" for k in SIGNS_19)
    assert used["HOME"]["q"] == 1.9  # il movimento resta la fonte per i suoi mercati
    assert used["ONE_X"]["q"] == 1.8 and used["ONE_X"]["morning"] == 2.0


def test_f_sign_missing_in_the_second_read_stays_on_the_morning_quote():
    from app.services.analyst.signs import used_quotes

    quotes = [{"key": "HOME", "quota": 2.0}, {"key": "OVER_PT_1_5", "quota": 3.1}]
    move = {"status": "ok", "read_at": "x", "markets": [], "quotes": {"HOME": 1.95}}
    used = used_quotes(quotes, move, "m")
    assert used["HOME"]["source"] == "t75"
    assert used["OVER_PT_1_5"] == {"q": 3.1, "at": "m", "source": "morning", "morning": 3.1, "change": None}


def _table(points: list[int]) -> list[dict]:
    return [{"team_id": i + 1, "rank": i + 1, "points": p, "won": p // 3} for i, p in enumerate(points)]


def test_b_first_phase_rounds_come_from_the_format_table_when_the_calendar_is_partial():
    # Svizzera: il fornitore ha pubblicato 22 giornate, la prima fase e' di 33 (+5 nei gruppi)
    from app.services.analyst.form import LeagueSeason
    from app.services.analyst.formats import format_of

    s = LeagueSeason([])
    s.format = format_of("Switzerland", "Super League")
    out = s._with_format({"games": 7, "season_games": 22, "round": 16, "exact": True, "source": "calendario"})
    assert (out["season_games"], out["games"], out["exact"]) == (33, 18, True)
    assert out["after"].startswith("poi 5 nei gruppi") and out["first_phase"] is True
    for country, league in (("Switzerland", "Challenge League"), ("Albania", "Superliga"), ("Montenegro", "First League")):
        s.format = format_of(country, league)
        assert s._with_format({"games": 1, "season_games": 18, "round": 18, "exact": True, "source": "calendario"})["season_games"] == 36
    # un calendario completo resta la fonte (Ecuador 40 con la seconda fase, Austria 22)
    s.format = format_of("Ecuador", "Liga Pro")
    assert s._with_format({"games": 2, "season_games": 40, "round": 39, "exact": True, "source": "calendario"})["season_games"] == 40
    s.format = format_of("Austria", "Bundesliga")
    aut = s._with_format({"games": 7, "season_games": 22, "round": 16, "exact": True, "source": "calendario"})
    assert aut["season_games"] == 22 and aut["first_phase"] is True


def test_b_format_table_is_consistent_and_keeps_the_rounds_already_right():
    # controllo permanente della tabella: zone dentro il numero di squadre, tipi noti, giornate di Prompt 0 punto 11
    from app.services.analyst.formats import FORMATS, ZONE_KINDS, format_of, zone_ranks

    for f in FORMATS:
        assert f.livello in (1, 2, 3), f.league
        for z in f.zone + tuple(z for v in f.gruppi.values() for z in v):
            assert z[2] in ZONE_KINDS, (f.league, z)
        if f.squadre:
            assert all(1 <= r <= f.squadre for r in zone_ranks(f.zone, f.squadre)), f.league
            if f.giornate:
                assert f.giornate >= f.squadre // f.gironi - 1, f.league  # zone o conference: il girone (19/12)
        assert all(0 < c < (f.squadre or 99) for c in f.tagli), f.league
    right = {
        ("Italy", "Serie A"): 38, ("Italy", "Serie B"): 38, ("Italy", "Serie C - Girone A"): 38, ("Slovenia", "1. SNL"): 36,
        ("Bosnia", "Premijer Liga"): 36, ("Croatia", "HNL"): 36, ("Japan", "J1 League"): 38, ("Hungary", "NB I"): 33,
        ("Scotland", "Premiership"): 33, ("Northern-Ireland", "Premiership"): 33, ("Israel", "Ligat Ha'al"): 26,
        ("Austria", "Bundesliga"): 22, ("Denmark", "Superliga"): 22, ("Romania", "Liga II"): 21, ("Wales", "Premier League"): 30,
    }
    for (country, league), rounds in right.items():
        assert format_of(country, league).giornate == rounds, league


def test_c_no_promotion_words_in_top_divisions():
    from app.services.analyst.formats import is_top_division
    from app.services.analyst.motivation import fasce, goal_words, team_status

    assert goal_words("Promotion - Champions League (Qualification)", top=True) == "la zona coppe europee"
    assert goal_words("Promotion - Conference League (Qualification)") == "la zona coppe europee"
    assert goal_words("Promotion - Bundesliga (Championship Group)", top=True) == "la zona coppe europee"
    assert goal_words("Promotion", top=False) == "la promozione"
    assert is_top_division("Norway", "Eliteserien") and is_top_division("Austria", "Bundesliga")
    assert not is_top_division("England", "Championship") and not is_top_division("Germany", "2. Bundesliga")
    # Eliteserien: «Brann ... sotto la promozione» non deve piu' uscire
    desc = {str(r): ("Promotion - Champions League (Qualification)" if r <= 2 else "Promotion - Conference League (Qualification)" if r <= 4 else "Relegation - OBOS-ligaen" if r >= 15 else None) for r in range(1, 17)}
    zones = fasce(desc, 16)
    table = _table([60 - 3 * i for i in range(16)])
    left = {i + 1: 3 for i in range(16)}
    for team in range(1, 17):
        st = team_status(team, table, left, zones, descriptions=desc, top=True)
        assert "promozione" not in st["text"], st["text"]


def test_h_status_on_the_cut_until_the_end_of_the_first_phase():
    from app.services.analyst.motivation import cut_status

    table = _table([40, 38, 36, 30, 28, 25, 23, 20, 12, 10, 9, 5])
    left = {i + 1: 3 for i in range(12)}
    assert cut_status(1, table, left, (6,))["text"] == "già nelle prime 6"
    assert cut_status(12, table, left, (6,))["text"] == "fuori dalle prime 6"
    six = cut_status(6, table, left, (6,))
    assert six["text"] == "in lotta per le prime 6 (2 punti sopra la 7ª)" and six["status"] == "lotta"
    assert cut_status(8, table, left, (6,))["text"] == "in lotta per le prime 6 (5 punti sotto la 6ª)"
    # due tagli (Galles 6 e 10): fuori dalle prime 6 ma gia' nelle prime 10
    assert cut_status(9, _table([60, 58, 56, 54, 52, 50, 30, 29, 28, 27, 10, 9, 8, 7, 6, 5]), {i + 1: 2 for i in range(16)}, (6, 10))["text"] == "fuori dalle prime 6, già nelle prime 10"


def _end(**kw):
    from app.services.analyst.motivation import end_of_season

    base = dict(home_id=1, away_id=2, home="Casa", away="Ospite", zones_row=None, country="Chile", favorite=None, schedule=None)
    return end_of_season(**{**base, **kw})


def test_a_motivation_at_the_last_round_from_the_format_zones_chile():
    from app.services.analyst.formats import format_of

    rem = {"home": {"games": 1, "exact": True, "season_games": 30}, "away": {"games": 1, "exact": True, "season_games": 30}}
    table = _table([65, 57, 52, 50, 48, 46, 45, 44, 40, 38, 36, 35, 30, 28, 26, 20])
    out = _end(remaining=rem, table=table, left={i + 1: 1 for i in range(16)}, fmt=format_of("Chile", "Primera División"), top=True)
    assert out["label"] == "⚑ ultima giornata · 30 di 30"
    assert "motivazione n.d." not in out["text"] and out["home"] and out["away"]
    assert "(1ª" in out["text"] and "(2ª" in out["text"]


def test_a_never_nd_without_the_reason():
    from app.services.analyst.formats import format_of

    rem = {"home": {"games": 2, "exact": True}, "away": {"games": 2, "exact": True}}
    table = _table([30, 28, 26, 20])
    left = {i + 1: 2 for i in range(4)}
    nd = _end(remaining=rem, table=table, left=left, country="Nowhere")
    assert nd["text"].startswith("motivazione n.d.: ") and len(nd["text"]) > len("motivazione n.d.: ") + 10
    annual = _end(remaining=rem, table=table, left=left, fmt=format_of("Uruguay", "Primera División"))
    assert "tabella annuale" in annual["text"]
    no_left = _end(remaining=rem, table=table, left={})
    assert no_left["text"].startswith("motivazione n.d.: ")


def test_a_second_phase_group_zones_korea():
    from app.services.analyst.form import phase_group_of
    from app.services.analyst.formats import format_of, phase_group_zones

    assert phase_group_of("Championship Group - 38") == "Championship Group"
    assert phase_group_of("Clausura - Quadrangular - 5") == "Clausura - Quadrangular"
    assert phase_group_of("Regular Season - 30") is None and phase_group_of("Semi-finals") is None
    fmt = format_of("South-Korea", "K League 1")
    zone = phase_group_zones(fmt, "Relegation Group")
    rem = {"home": {"games": 1, "exact": True}, "away": {"games": 1, "exact": True}}
    out = _end(remaining=rem, table=_table([45, 44, 40, 38, 37, 30]), left={i + 1: 1 for i in range(6)}, fmt=fmt, phase="Relegation Group", phase_zone=zone, country="South-Korea")
    assert "motivazione n.d." not in out["text"]
    assert phase_group_zones(format_of("Colombia", "Primera A"), "Clausura - Quadrangular") == ((1, 1, "finale"),)


def test_h_first_phase_label_and_halved_points_austria():
    from app.services.analyst.formats import format_of

    rem = {"home": {"games": 3, "exact": True, "season_games": 22, "first_phase": True}, "away": {"games": 3, "exact": True, "first_phase": True}}
    out = _end(remaining=rem, table=_table([40, 38, 36, 30, 28, 25, 23, 20, 12, 10, 9, 5]), left={i + 1: 3 for i in range(12)}, fmt=format_of("Austria", "Bundesliga"), country="Austria")
    assert out["label"] == "⚑ ultime 3 giornate della prima fase"
    assert "prime 6" in out["text"] and out["text"].endswith("punti dimezzati alla divisione")
    assert out["alerts"] == []


def test_i_knockout_says_first_leg_second_leg_or_single_game():
    from datetime import datetime, timezone

    from app.services.analyst.form import LeagueSeason

    ko = datetime(2026, 12, 6, 18, tzinfo=timezone.utc)
    games = [
        {"id": 1, "kickoff": ko, "home": 10, "away": 20, "gh": None, "ga": None, "round": "Semi-finals"},
        {"id": 2, "kickoff": ko.replace(day=10), "home": 20, "away": 10, "gh": None, "ga": None, "round": "Semi-finals"},
        {"id": 3, "kickoff": ko, "home": 30, "away": 40, "gh": None, "ga": None, "round": "Final"},
    ]
    s = LeagueSeason(games)
    now = ko.replace(hour=6)
    first = s.remaining(10, {"id": 1, "kickoff": ko}, now=now)
    assert first["phase"] == "knockout" and first["text"] == "fase finale (playoff): andata"
    assert s.remaining(20, {"id": 2, "kickoff": ko.replace(day=10)}, now=now)["leg"] == "ritorno"
    assert s.remaining(30, {"id": 3, "kickoff": ko}, now=now)["text"] == "fase finale (playoff): gara secca"


def test_l_reserve_teams_and_false_positives():
    from app.services.reserve_teams import is_reserve_team, reserve_in

    reserves = (
        "Austria Vienna (Am)", "Real Madrid II", "Deportivo La Coruña II", "Olympiakos Piraeus II", "PAOK II", "Juventus U23",
        "Atalanta II", "Jong Ajax", "Benfica B", "Sporting CP B", "Inter U23", "Wolves U21", "Jong PSV U21",
    )
    for name in reserves:
        assert is_reserve_team(name), name
    for name in ("Willem II", "Boca Juniors", "Junior", "Club Brugge KV", "Real Jaén", "Lusitânia Lourosa", "B36 Tórshavn", "Bod", None, ""):
        assert not is_reserve_team(name), name
    assert reserve_in("Den Bosch", "Jong Ajax") == "Jong Ajax"
    assert reserve_in("Willem II", "Den Bosch") is None


def test_d_second_read_planned_for_every_diario_game():
    from types import SimpleNamespace

    from app.services.analyst.table import _second_read_planned

    no_sign = SimpleNamespace(kpi_panel_json={"rows": [{"market_key": "HOME", "quota_book": 1.10, "quota_cecchino": 1.12}]})
    assert _second_read_planned({}, no_sign) is True


def _sign(key: str, q: float | None, qc: float | None, codes: tuple[str, ...] = (), source: str = "t75") -> dict:
    return {"key": key, "label": key, "q": q, "quota_cecchino": qc, "q_source": source, "reasons": [{"code": c, "text": c} for c in codes]}


def test_e_coverage_pineto_vis_pesaro_and_the_real_bans():
    # prompt E: Pineto-Vis Pesaro 9/11, Under 3,5 a 1,36 (sotto il minimo) con Under 2,5 a 2,00 >= Cecchino 1,93
    from app.services.analyst.report_extras import sign_coverage

    signs = [_sign("UNDER_3_5", 1.36, 1.30, ("sotto_minimo",)), {**_sign("UNDER_2_5", 2.00, 1.93), "label": "Under 2.5"}]
    sign_coverage(signs)
    cov = signs[0]["coverage"]
    assert cov["key"] == "UNDER_2_5" and cov["text"] == "copertura possibile: Under 2,5 a 2,00 ≥ Cecchino 1,93"
    assert "coverage" not in signs[1]
    # divieti veri sul segno largo: mai copertura
    for bans in (("sotto_minimo", "r1"), ("sotto_minimo", "under_squilibrio"), ("sotto_minimo", "segno_da_evitare"), ("sopra_massimo",)):
        signs = [_sign("UNDER_3_5", 1.36, 1.30, bans), _sign("UNDER_2_5", 2.00, 1.93)]
        sign_coverage(signs)
        assert "coverage" not in signs[0], bans
    # segno stretto sotto il Cecchino (niente x1,15) o di un'altra lettura: niente copertura
    for narrow in (_sign("UNDER_2_5", 1.90, 1.93), _sign("UNDER_2_5", 2.00, 1.93, source="morning")):
        signs = [_sign("UNDER_3_5", 1.36, 1.30, ("sotto_minimo",)), narrow]
        sign_coverage(signs)
        assert "coverage" not in signs[0]


def test_e_coverage_pairs_of_the_cf():
    # le 8 coppie del CF: U3,5<-U2,5, O1,5<-O2,5, 1X<-1, X2<-2, OPT0,5<-OPT1,5, UPT1,5<-UPT0,5, 1X/X2<-X, U2,5<-U1,5
    from app.services.analyst.report_extras import COVER_FROM, narrow_cover

    pairs = [("UNDER_3_5", "UNDER_2_5"), ("OVER_1_5", "OVER_2_5"), ("ONE_X", "HOME"), ("X_TWO", "AWAY"), ("OVER_PT_0_5", "OVER_PT_1_5"),
             ("UNDER_PT_1_5", "UNDER_PT_0_5"), ("ONE_X", "DRAW"), ("X_TWO", "DRAW"), ("UNDER_2_5", "UNDER_1_5")]
    for wide, narrow in pairs:
        assert narrow in COVER_FROM[wide]
        kpi = {narrow: {"quota_book": 2.0, "quota_cecchino": 1.9}}
        assert narrow_cover(wide, kpi, {})["key"] == narrow
        assert narrow_cover(wide, kpi, {narrow: 1.85}) is None  # seconda lettura sotto il Cecchino


def test_j_expected_goals_from_cecchino_probabilities():
    # prompt J: gol attesi dalle probabilita' Under/Over del Cecchino (Poisson), altrimenti n.d. con il motivo
    import math

    from app.routes.analyst_journal import _expected_from_probs
    from app.services.analyst.report_extras import XG_ESTIMATED, XG_MISSING, expected_goals_from_probs

    def cdf(lam: float, k: int) -> float:
        return sum(math.exp(-lam) * lam**i / math.factorial(i) for i in range(k + 1))

    probs = {"UNDER_1_5": cdf(2.6, 1), "UNDER_2_5": cdf(2.6, 2), "OVER_3_5": 1 - cdf(2.6, 3)}
    assert abs(expected_goals_from_probs(probs) - 2.6) < 0.02
    assert expected_goals_from_probs({"UNDER_2_5": 0.5}) is None  # una sola linea: non si stima
    signs = [{"key": k, "prob_cecchino": round(p, 4)} for k, p in probs.items()]
    est = _expected_from_probs({"signs": signs})
    assert est["note"] == XG_ESTIMATED and abs(est["total"] - 2.6) < 0.05
    assert _expected_from_probs({"signs": []}) == {"total": None, "home": None, "away": None, "source": None, "note": XG_MISSING}


def test_m_open_balance_class_note_and_never_scala():
    # prompt M: rapporto fra 1 e 2 sotto 1,5 e X sopra 3,60 = "Equilibrio aperto" (St. Truiden-Genk 2,35 · 3,75 · 2,70)
    from app.services.analyst.rules import MATCH_TYPES, OPEN_BALANCE, match_type
    from app.services.analyst.signs import sign_state

    assert match_type(2.35, 3.75, 2.70) == OPEN_BALANCE and OPEN_BALANCE in MATCH_TYPES
    assert match_type(2.55, 3.30, 2.38) == "Equilibrio" and match_type(2.35, 3.60, 2.70) == "Equilibrio"
    assert match_type(1.67, 4.00, 5.00) == "Squilibrio" and match_type(1.75, 3.80, 4.50) == "Scala 1X"
    # controllo automatico: nessuna gara con rapporto < 1,5 e X > 3,60 etichettata Scala
    for h in (1.8, 2.0, 2.35, 2.6, 3.0):
        for a in (1.8, 2.1, 2.7, 3.2):
            for d in (3.61, 3.75, 4.2, 5.0):
                if max(h, a) < 1.5 * min(h, a):
                    assert match_type(h, d, a) == OPEN_BALANCE, (h, d, a)
    rules = {"markets": {}, "r1_block": False}
    under = sign_state(rules, "UNDER_2_5", 2.10, 2.00, OPEN_BALANCE, None)
    assert [n["text"] for n in under["notes"]] == ["P30 · Under 2,5 in equilibrio aperto: −19,6% nello storico"]
    assert under["state"] == "playable"  # solo un avviso, non un blocco
    assert sign_state(rules, "UNDER_2_5", 2.10, 2.00, "Equilibrio", None)["notes"] == []
    assert sign_state(rules, "OVER_2_5", 1.80, 1.75, OPEN_BALANCE, None)["notes"] == []


def test_d_missing_second_read_says_the_planned_time():
    # prompt D: «2ª lettura mancante (prevista 17:15)» (Villarreal, via 18:30 italiane)
    from app.services.analyst.table import SECOND_READ_BEFORE, _reliability

    ko = datetime(2026, 12, 5, 17, 30, tzinfo=timezone.utc)
    due = ko - SECOND_READ_BEFORE
    cards = {"home": {"available": True}, "away": {"available": True}}
    out = _reliability(problems=[], future_games=[], standings_complete=True, kickoff=ko, cards=cards, odds_at=ko - timedelta(hours=3),
                       second_read={"planned": True, "done": False, "due": due}, now=due + timedelta(minutes=11))
    assert "2ª lettura mancante (prevista 17:15)" in out["yellow"]


def test_salute_dei_dati_finds_every_broken_rule():
    # risposta 5: i controlli permanenti, uno per ogni errore corretto il 5/12 sera
    from app.services.analyst.data_health import ERROR, OK, TO_CHECK, data_health

    good = {
        "today_fixture_id": 1, "home_team": "FC Basel 1893", "away_team": "FC Thun", "country": "Switzerland", "league": "Super League",
        "remaining": {"home": {"season_games": 33, "games": 20}}, "season_end": {"text": "Basel: in lotta per le prime 6"},
        "reliability": {"yellow": []}, "match_type": "Equilibrio aperto",
        "quotes": [{"key": "HOME", "quota": 2.35}, {"key": "DRAW", "quota": 3.75}, {"key": "AWAY", "quota": 2.70}],
    }
    bad = {
        **good, "today_fixture_id": 2, "home_team": "Basel II", "remaining": {"home": {"season_games": 22, "games": 9}},
        "season_end": {"text": "motivazione n.d."}, "reliability": {"yellow": ["2ª lettura mancante (prevista 17:15)"]}, "match_type": "Scala X2",
    }
    evals = {
        1: {"second_read": {"done": True}, "signs": [{"key": "HOME", "q": 2.3, "q_source": "t75"}]},
        2: {"second_read": {"done": True}, "signs": [{"key": "ONE_X", "label": "1X", "q": 1.4, "q_source": "morning"}]},
    }
    by = {c["key"]: c for c in data_health([good], {1: evals[1]})}
    for key in ("giornate_formato", "motivazione_nd", "segni_seconda_lettura", "seconda_lettura_mancante", "squadre_riserva", "equilibrio_aperto_scala"):
        assert by[key]["status"] == OK, key
    by = {c["key"]: c for c in data_health([good, bad], evals)}
    for key in ("giornate_formato", "motivazione_nd", "seconda_lettura_mancante", "squadre_riserva", "equilibrio_aperto_scala"):
        assert by[key]["status"] == ERROR and by[key]["count"] == 1, key
    assert by["segni_seconda_lettura"]["status"] == TO_CHECK


def test_salute_dei_dati_full_calendar_longer_than_the_format_is_fine():
    # Prompt 0 punto 11: un calendario completo piu' lungo (seconda fase) resta giusto, niente falso errore
    from app.services.analyst.data_health import OK, data_health

    r = {"today_fixture_id": 1, "home_team": "A", "away_team": "B", "country": "Switzerland", "league": "Super League",
         "remaining": {"home": {"season_games": 38}}, "season_end": None, "reliability": {"yellow": []}, "quotes": []}
    assert {c["key"]: c for c in data_health([r], {})}["giornate_formato"]["status"] == OK


def test_salute_dei_dati_format_row_without_rounds_and_third_teams():
    # 05/12/2026 sera, dopo la pubblicazione: riga del formato senza giornate (Turchia 2. Lig, "da compilare") = niente
    # errore 500; le terze squadre (Real Madrid III) sono riserve
    from app.services.analyst.data_health import OK, data_health
    from app.services.reserve_teams import is_reserve_team

    r = {"today_fixture_id": 1, "home_team": "A", "away_team": "B", "country": "Turkey", "league": "2. Lig",
         "remaining": {"home": {"season_games": 32}}, "season_end": None, "reliability": {"yellow": []}, "quotes": []}
    assert {c["key"]: c for c in data_health([r], {})}["giornate_formato"]["status"] == OK
    assert is_reserve_team("Real Madrid III") and is_reserve_team("A Madrid III") and not is_reserve_team("Willem II")
