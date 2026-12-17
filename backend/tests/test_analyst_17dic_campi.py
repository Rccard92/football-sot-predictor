"""Segnalazione di Giovanni del 17/12/2026: «Il controllo "tutti superati" non può passare con campi vuoti».

I campi del blocco giornate che vengono dalla tabella dei formati (calendar_games, first_phase, after, phase_name)
si controllano gara per gara: se servono e sono vuoti, la Salute dei dati da' errore e il confronto prima/dopo non
e' «superato». Un giorno senza gare di quei campionati (17/12) non e' una perdita.
"""

from __future__ import annotations

import os

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/test")

# 16/12/2026, Saudi Division 1 (calendario pubblicato 19 giornate su 34) e Grecia Super League 1 (26 + gruppi finali)
SAUDI_D1 = {"games": 20, "season_games": 34, "round": 15, "exact": True, "group_teams": 18, "source": "calendario+formato", "calendar_games": 19}
GREECE = {"games": 13, "season_games": 26, "round": 14, "exact": True, "group_teams": 14, "source": "calendario", "first_phase": True,
          "after": "poi gruppi finali (prime 4, 5ª-8ª, ultime 6)"}
SAUDI_PRO = {"games": 19, "season_games": 34, "round": 16, "exact": True, "group_teams": 18, "source": "calendario"}


def _row(fid: int, country: str, league: str, home: dict, away: dict | None = None) -> dict:
    return {
        "today_fixture_id": fid, "home_team": f"H{fid}", "away_team": f"A{fid}", "country": country, "league": league,
        "remaining": {"home": dict(home), "away": dict(away if away is not None else home)},
        "season_end": None, "reliability": {"yellow": []}, "quotes": [],
    }


def test_expected_fields_follow_the_format_table():
    from app.services.analyst.field_counts import remaining_expected

    assert remaining_expected("Saudi-Arabia", "Division 1", SAUDI_D1) == {"calendar_games"}
    assert remaining_expected("Greece", "Super League 1", GREECE) == {"first_phase", "after"}
    assert remaining_expected("Saudi-Arabia", "Pro League", SAUDI_PRO) == set()
    swiss = {"games": 17, "season_games": 33, "round": 17, "source": "calendario+formato", "calendar_games": 22}
    assert remaining_expected("Switzerland", "Super League", swiss) == {"calendar_games", "first_phase", "after"}
    malta = {"games": 3, "season_games": 16, "round": 14, "source": "calendario"}
    assert remaining_expected("Malta", "Premier League", malta) == {"first_phase", "phase_name"}
    # calendario completo piu' lungo del formato (Ecuador 39 su 30): resta la fonte, nessun campo dal formato
    assert remaining_expected("Ecuador", "Liga Pro", {"season_games": 39, "round": 20, "source": "calendario"}) == set()
    # dopo la prima fase, fase finale, campionato senza riga, senza calendario: niente
    assert remaining_expected("Switzerland", "Super League", {**swiss, "round": 34}) == set()
    assert remaining_expected("Switzerland", "Super League", {"phase": "knockout", "games": 0}) == set()
    assert remaining_expected("Azerbaijan", "Premyer Liqa", SAUDI_PRO) == set()
    assert remaining_expected("Saudi-Arabia", "Division 1", {**SAUDI_D1, "source": "stima+formato", "calendar_games": None}) == set()


def test_salute_dei_dati_fails_when_a_needed_field_is_empty():
    from app.services.analyst.data_health import ERROR, OK, data_health

    good = [_row(1, "Saudi-Arabia", "Division 1", SAUDI_D1), _row(2, "Greece", "Super League 1", GREECE), _row(3, "Saudi-Arabia", "Pro League", SAUDI_PRO)]
    check = {c["key"]: c for c in data_health(good, {})}["campi_giornate"]
    assert check["status"] == OK and check["count"] == 0
    assert check["fields"]["calendar_games"] == {"attesi": 2, "presenti": 2}
    assert check["fields"]["first_phase"] == {"attesi": 2, "presenti": 2} and check["fields"]["after"] == {"attesi": 2, "presenti": 2}

    away_lost = {k: v for k, v in SAUDI_D1.items() if k != "calendar_games"}
    no_phase = {k: v for k, v in GREECE.items() if k not in ("first_phase", "after")}
    bad = [_row(1, "Saudi-Arabia", "Division 1", SAUDI_D1, away_lost), _row(2, "Greece", "Super League 1", {**GREECE, "after": ""}, no_phase)]
    check = {c["key"]: c for c in data_health(bad, {})}["campi_giornate"]
    assert check["status"] == ERROR and check["count"] == 4
    assert any("remaining.away.calendar_games" in i for i in check["items"])
    assert any("remaining.home.after" in i for i in check["items"])
    assert check["fields"]["calendar_games"] == {"attesi": 2, "presenti": 1}


def test_a_day_without_those_leagues_is_not_a_loss():
    # 17/12/2026: nessuna gara di Saudi Division 1, Svizzera, Grecia... campi attesi 0, controllo superato
    from app.services.analyst.data_health import OK, data_health
    from app.services.analyst.field_counts import field_counts

    today = [_row(1, "Saudi-Arabia", "Pro League", SAUDI_PRO), _row(2, "Azerbaijan", "Premyer Liqa", SAUDI_PRO)]
    check = {c["key"]: c for c in data_health(today, {})}["campi_giornate"]
    assert check["status"] == OK and check["fields"]["calendar_games"] == {"attesi": 0, "presenti": 0}
    counts = field_counts(today)
    assert counts["giornate_calendar_games_fuori_attesi"] == 0 and counts["giornate_calendar_games_fuori_mancanti"] == 0


def test_compare_is_not_passed_with_empty_fields():
    from app.services.analyst.field_counts import compare, field_counts

    day = [_row(1, "Saudi-Arabia", "Division 1", SAUDI_D1), _row(2, "Greece", "Super League 1", GREECE)]
    before = field_counts(day)
    assert before["giornate_calendar_games_fuori"] == 1 and before["giornate_calendar_games_fuori_attesi"] == 1
    assert before["giornate_first_phase_casa"] == 1 and before["giornate_after_fuori"] == 1
    assert compare(before, field_counts(day))["superato"] is True

    # stesso giorno, la modifica toglie calendar_games da una parte e first_phase/after dall'altra
    lost = [
        _row(1, "Saudi-Arabia", "Division 1", SAUDI_D1, {k: v for k, v in SAUDI_D1.items() if k != "calendar_games"}),
        _row(2, "Greece", "Super League 1", {**GREECE, "first_phase": None, "after": None}),
    ]
    diff = compare(before, field_counts(lost))
    assert diff["superato"] is False
    assert diff["mancanti"]["giornate_calendar_games_fuori_mancanti"] == 1
    assert diff["mancanti"]["giornate_first_phase_casa_mancanti"] == 1 and diff["mancanti"]["giornate_after_fuori_mancanti"] == 1
    assert "giornate_calendar_games_fuori" in diff["scese"]
