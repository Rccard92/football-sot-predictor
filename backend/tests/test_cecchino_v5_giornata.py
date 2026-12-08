"""Giornata della V5 per la scheda «Cecchino V5» (app/services/cecchino_v5/giornata.py)."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

from app.services.cecchino_v5 import giornata as g
from app.services.cecchino_v5 import scheda as s
from app.services.cecchino_v5.fixture_view import fixture_view_v4
from tests.test_cecchino_v5_colpi import COLPO_LEGS, DAY, NOW, add_fixture, add_play, db  # noqa: F401


def test_day_board_lists_every_fixture_with_its_shown_plays(db):  # noqa: F811
    for fid, hours in ((1, 4), (2, 6), (3, 8)):
        add_fixture(db, fid, NOW + timedelta(hours=hours))
    add_play(db, 13, 1, "cons_tiri_squadra", "consiglio", "STAT:shots:total:over:22.5", 0.72, None, {"pick_label": "Over 22,5 tiri"})
    add_play(db, 12, 1, "gamba_porta_osp", "gamba_prova", "STAT:sot:away:under:7.5", 0.74, None, {**COLPO_LEGS, "kind": "gamba", "p_season": 0.66, "min_quota": 1.42})
    add_play(db, 11, 1, "colpo_porta_osp", "colpo_prova", "STAT:sot:away:under:6.5", 0.59, None, COLPO_LEGS)
    add_play(db, 14, 1, "colpo_porta_casa", "colpo_oss", "STAT:sot:home:over:3.5", 0.60, None, COLPO_LEGS)  # osservato: non si vede
    add_play(db, 21, 2, "cons_tiri_squadra", "consiglio", "STAT:shots:total:over:22.5", 0.73, "vinta", None)
    add_play(db, 22, 2, "cons_angoli_squadra", "nascosta", "STAT:corners:total:over:8.5", 0.71, None, None)  # nascosta: non si vede

    board = g.day_board(db, DAY)
    assert board["day"] == DAY.isoformat() and board["leagues_total"] == 16
    assert board["summary"] == {
        "fixtures": 3, "with_play": 2, "singola": {"fixtures": 1, "plays": 1}, "multipla": {"fixtures": 1, "plays": 1},
        "scheda": {"fixtures": 2, "plays": 2},
    }
    assert board["leagues"] == [{"code": "I2", "name": "Serie B", "fixtures": 3}]
    assert board["days"] == [{"day": DAY.isoformat(), "fixtures": 3}]
    first, second, third = board["fixtures"]  # in ordine di orario
    assert [r["fixture_id"] for r in board["fixtures"]] == [1, 2, 3]
    # prima la singola, poi la multipla, poi la scheda; la giocata in evidenza e' la prima
    assert [(p["play_id"], p["kind"]) for p in first["plays"]] == [(11, "singola"), (12, "multipla"), (13, "scheda")]
    assert first["top"]["play_id"] == 11 and first["top"]["p_season"] == 0.47 and first["top"]["min_quota"] == 1.78
    assert first["counts"] == {"singola": 1, "multipla": 1, "scheda": 1}
    assert first["max_quota"] == 1.78 and first["max_probability"] == 0.74
    scheda = first["plays"][2]
    assert scheda["label"] == "STAT:shots:total:over:22.5" and scheda["quota"] is None and scheda["min_quota"] == round(1.05 / 0.72, 2)
    assert isinstance(scheda["market"], str) and scheda["market"]
    # icona del mercato, livello di rischio e stemmi (08/12/2026)
    assert [(p["stat"], p["scope"], p["level"]) for p in first["plays"]] == [
        ("sot", "team", "rischiosa"), ("sot", "team", "prudente"), ("shots", "team", "prudente"),
    ]
    assert first["home_logo"] == "https://media.api-sports.io/football/teams/11.png" and first["away_logo"].endswith("/teams/12.png")
    assert first["league_logo"].endswith("/leagues/136.png") and board["levels"] == {"prudente": 0.70, "media": 0.62}
    assert g.level_of(0.70) == "prudente" and g.level_of(0.62) == "media" and g.level_of(0.6199) == "rischiosa" and g.level_of(None) is None
    assert g.stat_of("PLAYER:fouls:1:32118") == "fouls" and g.stat_of("PLAYER:saves:2:5") == "saves" and g.stat_of("STAT:corners:total:over:8.5") == "corners"
    assert g.stat_of("1X2:HOME") is None and g.stat_of(None) is None
    assert second["top"]["result"] == "vinta" and second["counts"] == {"singola": 0, "multipla": 0, "scheda": 1}
    # una partita senza giocate resta in elenco: niente e' obbligatorio
    assert third["plays"] == [] and third["top"] is None and third["max_quota"] is None and third["max_probability"] is None
    assert third["score"] is None and third["home_team"] == "Monza"

    # la quota trovata dall'utente diventa quella con cui si ordina
    s.save_found_quota(db, SimpleNamespace(user=None), 13, 2.10, now=NOW)
    again = g.day_board(db, DAY)["fixtures"][0]
    assert again["max_quota"] == 2.10 and again["plays"][2]["found"]["quota"] == 2.10 and again["plays"][2]["best_quota"] == 2.10

    empty = g.day_board(db, DAY + timedelta(days=1))
    assert empty["fixtures"] == [] and empty["summary"]["fixtures"] == 0 and empty["summary"]["with_play"] == 0
    assert empty["days"] == [{"day": DAY.isoformat(), "fixtures": 3}]  # il giorno vicino con partite, per le frecce


def test_fixture_view_by_v4_id_needs_an_existing_fixture(db):  # noqa: F811
    assert fixture_view_v4(db, 999)["status"] == "not_found"


def test_the_v5_tab_reads_only_its_own_pages():
    """Il permesso della scheda «Cecchino V5» (lo stesso controllo e' in test_access_control.py, che qui non gira)."""
    from app.core.access_control import TAB_KEYS, TAB_RULES, is_path_allowed

    assert "cecchino-v5" in TAB_KEYS and set(TAB_RULES) == set(TAB_KEYS)
    tabs = frozenset({"cecchino-v5"})
    assert is_path_allowed(tabs, "GET", "/api/cecchino/v5/giornata")
    assert is_path_allowed(tabs, "GET", "/api/cecchino/v5/fixture/12")
    assert is_path_allowed(tabs, "GET", "/api/cecchino/v5/colpi")
    assert is_path_allowed(tabs, "POST", "/api/cecchino/v5/scheda/quota")
    assert not is_path_allowed(tabs, "GET", "/api/cecchino/today")
    assert not is_path_allowed(tabs, "GET", "/api/cecchino/v5/rosa-exam")
    assert not is_path_allowed(tabs, "POST", "/api/cecchino/v5/giornata")
    assert not is_path_allowed(frozenset({"cecchino-today"}), "GET", "/api/cecchino/v5/giornata")
