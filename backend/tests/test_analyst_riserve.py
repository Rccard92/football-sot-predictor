"""Risposte del CF del 19/12/2026: le 7 righe chiuse della tabella dei formati, le squadre riserva fuori dalle zone di
promozione e play-off, i gironi della stagione regolare chiamati «Group» dal fornitore."""

from __future__ import annotations

from app.services.analyst.form import phase_group_of
from app.services.analyst.formats import DA_CONTROLLARE, all_formats, format_of
from app.services.analyst.motivation import (
    RESERVE_TEXT,
    STATUS_GOAL,
    ZONE_DANGER,
    ZONE_GOAL,
    ZONE_MIDDLE,
    end_of_season,
    fasce_from_format,
    reserve_slide,
)
from app.services.reserve_teams import is_reserve_team

# classifica vera della 1ª RFEF gruppo 1 al 18/12/2026 (prime 7, dalle gare finite), poi 13 squadre inventate
G1_TOP = [("Lugo", 36), ("UD Logroñés", 29), ("Athletic Club II", 28), ("Mérida AD", 24), ("Real Avilés", 24), ("Real Unión", 24), ("Mirandes", 24)]


def _table(top):
    rows = list(top) + [(f"Squadra {i}", 23 - i) for i in range(1, 21 - len(top))]
    return [{"rank": i + 1, "team_id": 100 + i, "team": name, "points": pts, "won": pts // 3} for i, (name, pts) in enumerate(rows)]


def test_formats_after_cf_19dic():
    rows = all_formats()
    assert len(rows) == 143  # 88 chiuse il 19/12 piu' le 55 cercate il 30/12/2026 (risposta 6 di Giovanni)
    left = {(r["country"], r["league"]) for r in rows if not r["verificato"]}
    assert left == set(DA_CONTROLLARE) == {("Israel", "Liga Leumit"), ("Mongolia", "Premier League"), ("South-Korea", "K League 2")}
    for g in ("1", "2"):
        es = format_of("Spain", f"Primera División RFEF - Group {g}")
        assert es.verificato and es.note == "le squadre riserva non possono salire"
        assert es.zone == ((1, 1, "promozione"), (2, 5, "playoff"), (16, 20, "retrocessione"))
    at = format_of("Austria", "2. Liga")
    assert (14, 16, "retrocessione") in at.zone and "licenza" in at.note and at.verificato
    gr = format_of("Greece", "Super League 2")
    assert (gr.squadre, gr.giornate, gr.zone) == (16, 30, ()) and "non pubblicate" in gr.note and gr.verificato
    sk = format_of("Slovakia", "2. liga")
    assert sk.zone == ((1, 1, "promozione"), (2, 2, "playoff"), (15, 16, "retrocessione")) and sk.verificato
    bo = format_of("Bolivia", "Primera División")
    assert (2, 6, "coppe") in bo.zone and (15, 15, "playout") in bo.zone and bo.ricontrollo and bo.verificato
    br = format_of("Brazil", "Serie B")
    assert br.zone == ((1, 2, "promozione"), (3, 6, "playoff"), (17, 20, "retrocessione")) and "marzo 2027" in br.ricontrollo
    tr = format_of("Turkey", "2. Lig")
    assert tr.giornate is None and tr.gironi == 2 and tr.verificato
    assert tr.zone == ((1, 1, "promozione"), (2, 5, "playoff"), (16, 18, "retrocessione"))
    # una sola zona per i due gironi: nel Rosso (17) diventa 16ª-17ª, nel Bianco (18) 16ª-18ª
    from app.services.analyst.formats import zone_ranks

    assert [r for r, (k, _) in zone_ranks(tr.zone, 17).items() if k == "retrocessione"] == [16, 17]
    assert [r for r, (k, _) in zone_ranks(tr.zone, 18).items() if k == "retrocessione"] == [16, 17, 18]
    bg = format_of("Bulgaria", "First League")
    assert bg.squadre == 14 and bg.giornate is None and bg.verificato
    assert bg.zone == ((11, 11, "playout"), (12, 14, "retrocessione")) and "febbraio 2027" in bg.ricontrollo
    assert "luglio 2027" in format_of("USA", "Major League Soccer").ricontrollo
    nuove = [r for r in rows if "30/12/2026" in (r["note"] or "")]  # le 55 cercate il 30/12: fonte e data in ogni riga
    assert len(nuove) == 55 and all("fonte" in r["note"].lower() for r in nuove)
    # dal 1/1/2027 il campionato finlandese cambia nome: vale la stessa riga
    assert format_of("Finland", "Jalkapalloliiga") == format_of("Finland", "Veikkausliiga") is not None
    assert {r["ricontrollo"] for r in rows if r["ricontrollo"] and r not in nuove} == {bo.ricontrollo, br.ricontrollo, bg.ricontrollo, format_of("USA", "Major League Soccer").ricontrollo}


def test_reserve_names():
    # nomi del fornitore nelle quattro leghe (controllati sul calendario del 18/12)
    for name in ("Athletic Club II", "Real Madrid II", "Deportivo La Coruña II", "Austria Vienna (Am)", "FC Liefering",
                 "Rapid Wien II", "PAOK II", "Žilina II", "Bilbao Athletic", "Real Madrid Castilla", "Young Violets"):
        assert is_reserve_team(name), name
    # il club brasiliano «Athletic Club» non e' una riserva
    assert not is_reserve_team("Athletic Club") and not is_reserve_team("Lugo")


def test_regular_season_groups_are_not_second_phase():
    assert phase_group_of("Group 1 - 17") is None and phase_group_of("Group 2 - 3") is None
    assert phase_group_of("2. Lig Red Group - 17") is None and phase_group_of("2. Lig White Group - 1") is None
    assert phase_group_of("Group A - 4") is None and phase_group_of("Group II - 4") is None
    # i gruppi della seconda fase restano
    assert phase_group_of("Championship Group - 3") == "Championship Group"
    assert phase_group_of("Relegation Group - 1") == "Relegation Group"
    assert phase_group_of("Clausura - Quadrangular - 5") == "Clausura - Quadrangular"


def test_promotion_zones_skip_the_reserve():
    """Controllo del CF: con una riserva tra le prime la zona promozione/play-off la salta."""
    table = _table(G1_TOP)
    zones, desc = fasce_from_format(format_of("Spain", "Primera División RFEF - Group 1").zone, 20, europe=True)
    assert zones[2] == ZONE_GOAL and zones[5] == ZONE_MIDDLE  # senza la regola: play-off 2ª-5ª
    out, words, reserves = reserve_slide(zones, desc, table)
    assert reserves == {102}  # Athletic Club II, 3ª
    assert out[:7] == [ZONE_GOAL, ZONE_GOAL, ZONE_MIDDLE, ZONE_GOAL, ZONE_GOAL, ZONE_GOAL, ZONE_MIDDLE]
    assert words["1"] == "=la promozione" and words["6"] == "=i play-off" and "3" not in words
    # la retrocessione non si sposta
    assert out[15:] == [ZONE_DANGER] * 5 and words["16"] == "=la salvezza"
    # senza riserve non cambia niente
    plain = _table([("Lugo", 36), ("UD Logroñés", 29), ("Mérida AD", 24)])
    assert reserve_slide(zones, desc, plain) == (zones, desc, set())


def test_reserve_in_the_danger_zone_stays():
    rows = _table(G1_TOP)
    rows[17] = {**rows[17], "team": "Deportivo La Coruña II"}  # 18ª: resta in retrocessione
    zones, desc = fasce_from_format(format_of("Spain", "Primera División RFEF - Group 1").zone, 20, europe=True)
    out, _, reserves = reserve_slide(zones, desc, rows)
    assert 117 in reserves and out[17] == ZONE_DANGER and out[15:] == [ZONE_DANGER] * 5


def test_end_of_season_with_a_reserve_near_the_top():
    table = _table(G1_TOP)
    left = {int(r["team_id"]): 2 for r in table}
    remaining = {"home": {"games": 2, "exact": True}, "away": {"games": 2, "exact": True}}
    fmt = format_of("Spain", "Primera División RFEF - Group 1")
    out = end_of_season(
        home_id=105, away_id=102, home="Real Unión", away="Athletic Club II", remaining=remaining, table=table, left=left,
        zones_row=None, country="Spain", favorite=None, schedule=None, fmt=fmt, top=False,
    )
    # Real Unión 6ª: con la riserva 3ª e' dentro i play-off, quindi in lotta
    assert out["home"]["status"] == STATUS_GOAL and "play-off" in out["home"]["text"]
    # la riserva: niente promozione ne' play-off
    assert out["away"]["reserve"] is True and out["away"]["text"].startswith(RESERVE_TEXT)
    assert "promozione" not in out["away"]["text"] and "play-off" not in out["away"]["text"]
    assert "Athletic Club II: squadra riserva: non può salire" in out["text"]
