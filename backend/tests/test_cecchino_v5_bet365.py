"""Mercati che su Bet365 non ci sono e segnalazioni «non c'è su Bet365» (app/services/cecchino_v5/bet365_markets.py)."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.models.cecchino_v5 import CecchinoV5MarketReport, CecchinoV5Play
from app.services.cecchino_v5 import bet365_markets as b
from app.services.cecchino_v5 import colpi as c
from app.services.cecchino_v5 import giornata as g
from app.services.cecchino_v5 import scheda as s
from tests.test_cecchino_v5_colpi import COLPO_LEGS, DAY, NOW, add_fixture, add_play, db  # noqa: F401

USER = SimpleNamespace(user=SimpleNamespace(id=7, first_name="Antonio", last_name="Riccardi"))
OTHER = SimpleNamespace(user=SimpleNamespace(id=9, first_name="Giovanni", last_name="Verdi"))


def test_only_verified_markets_are_excluded():
    # Serie B, letta sul sito il 08/12/2026: niente tiri e tiri in porta di squadra, falli, parate
    assert b.missing("I2", "porta_squadra") and b.missing("I2", "tiri_squadra") and b.missing("I2", "falli_giocatore") and b.missing("I2", "parate")
    assert not b.missing("I2", "angoli") and not b.missing("I2", "cartellini") and not b.missing("I2", "tiri_giocatore") and not b.missing("I2", "porta_giocatore")
    # nei cinque campionati maggiori ci sono tutti i mercati
    for league in ("I1", "E0", "SP1", "D1", "F1"):
        assert not any(b.missing(league, market) for market in b.MARKET_LABELS), league
    # 11/12/2026, decisione dell'utente: fuori dai cinque maggiori niente tiri e tiri in porta di squadra; il resto resta
    for league in ("E2", "E3", "SP2", "D2", "F2", "N1", "B1", "P1", "T1"):
        assert b.missing(league, "tiri_squadra") and b.missing(league, "porta_squadra"), league
        assert not any(b.missing(league, m) for m in b.MARKET_LABELS if m not in b.SHOT_MARKETS), league
    assert not b.missing(None, "angoli") and not b.missing("I2", None) and not b.missing(None, "porta_squadra")
    for markets in b.MISSING.values():
        assert set(markets) <= set(b.MARKET_LABELS)  # solo mercati che la scheda conosce


def test_shots_only_over_in_the_big_five():
    assert b.direction_of("STAT:sot:home:under:5.5") == "under" and b.direction_of("STAT:shots:total:over:25.5") == "over"
    assert b.direction_of("PLAYER:fouls:1:99") is None and b.direction_of(None) is None
    for league in ("I1", "E0", "SP1", "D1", "F1"):
        assert b.direction_ok(league, "porta_squadra", "STAT:sot:home:over:5.5")
        assert not b.direction_ok(league, "porta_squadra", "STAT:sot:total:under:10.5")
        assert not b.direction_ok(league, "tiri_squadra", "STAT:shots:away:under:12.5")
        # angoli e cartellini: anche l'under
        assert b.direction_ok(league, "angoli", "STAT:corners:total:under:11.5")
        assert b.direction_ok(league, "cartellini", "STAT:cards:total:under:5.5")
    cands = [s.Cand("STAT:sot:home:under:7.5", "u", 0.70, None, -1), s.Cand("STAT:sot:home:over:3.5", "o", 0.68, None, -1)]
    assert [x.market_key for x in b.playable_cands("I1", "porta_squadra", cands)] == ["STAT:sot:home:over:3.5"]
    assert len(b.playable_cands("I1", "angoli", cands)) == 2 and b.playable_cands("I1", "porta_squadra", None) is None
    # la scheda sceglie fra le linee giocabili: l'over al 68%, non l'under al 70% che senza la regola vincerebbe
    assert s.pick(cands).market_key == "STAT:sot:home:under:7.5"
    assert s.pick(b.playable_cands("I1", "porta_squadra", cands)).market_key == "STAT:sot:home:over:3.5"


def test_championship_after_the_first_reports():
    # 08/12/2026: falli del giocatore segnalati 3 volte e assenti dal sito, come le parate (tre partite lette)
    assert b.missing("E1", "falli_giocatore") and b.missing("E1", "parate")
    # i tiri in porta di squadra erano dentro Bet Builder Max (la riga resta per le giocate gia' sigillate), ma dal
    # 11/12/2026 la regola dei tiri li esclude fuori dai cinque maggiori
    assert b.missing("E1", "porta_squadra") and "Bet Builder Max" in b.present("E1", "porta_squadra")
    assert b.missing("E1", "tiri_squadra") and b.present("E1", "tiri_squadra") is None
    for market in ("angoli", "cartellini", "tiri_giocatore", "porta_giocatore"):
        assert not b.missing("E1", market) and b.present("E1", market) is None
    assert b.present(None, "porta_squadra") is None and b.present("E1", None) is None and b.present("I2", "porta_squadra") is None
    # un mercato non puo' essere insieme assente e presente
    for league, markets in b.PRESENT.items():
        assert not set(markets) & set(b.MISSING.get(league, ())) and set(markets) <= set(b.MARKET_LABELS)


def test_summary_tells_reviewed_reports_from_new_ones(db):  # noqa: F811
    fixture = add_fixture(db, 2, NOW + timedelta(hours=4))
    fixture.league_code, fixture.competition = "E1", "Championship"
    db.commit()
    add_play(db, 21, 2, "cons_porta_squadra", "consiglio", "STAT:sot:home:under:5.5", 0.73, None, {"kind": "scheda"})
    add_play(db, 22, 2, "cons_falli_giocatore", "consiglio", "PLAYER:fouls:1:99", 0.73, None, {"kind": "scheda"})
    add_play(db, 23, 2, "cons_angoli", "consiglio", "STAT:corners:total:over:8.5", 0.71, None, {"kind": "scheda"})
    db.query(CecchinoV5Play).filter(CecchinoV5Play.fixture_id == 2).update({"league_code": "E1"})  # come al sigillo
    db.commit()
    for play_id in (21, 22, 23):
        b.save_report(db, USER, play_id, now=NOW)
    summary = b.summary(db)
    rows = {(r["league_code"], r["market"]): r for r in summary["reports"]}
    assert rows[("E1", "porta_squadra")]["already_excluded"] is True and "Bet Builder Max" in rows[("E1", "porta_squadra")]["verified_present"]
    assert rows[("E1", "falli_giocatore")]["already_excluded"] is True and rows[("E1", "falli_giocatore")]["verified_present"] is None
    assert rows[("E1", "angoli")]["already_excluded"] is False and rows[("E1", "angoli")]["verified_present"] is None
    assert summary["to_review"] == 1 and summary["reports"][0]["market"] == "angoli"  # da guardare resta solo il nuovo
    # la riga «dove si trova su Bet365» arriva alla pagina del giorno e alla scheda solo per il mercato verificato
    board = {p["play_id"]: p["bet365_where"] for p in g.day_board(db, DAY)["fixtures"][0]["plays"]}
    team_line = "Bet Builder Max › Totale tiri in porta › scegli la squadra dal menu"  # la 21 e' una linea di squadra
    assert board == {21: team_line, 22: None, 23: None}
    plays = {p.id: p for p in db.query(CecchinoV5Play).filter(CecchinoV5Play.fixture_id == 2)}
    track = {"state": s.STATE_TRIAL, "reason": None}
    assert s.sealed_row("porta_squadra", "Tiri in porta di squadra", "team", plays[21], track)["pick"]["bet365_where"] == team_line
    assert s.sealed_row("angoli", "Angoli", "team", plays[23], track)["pick"]["bet365_where"] is None
    assert c.play_dict(plays[21])["bet365_where"] == team_line and c.play_dict(plays[22])["bet365_where"] is None
    # sul totale della partita non serve scegliere la squadra
    total = SimpleNamespace(market_key="STAT:sot:total:over:5.5", league_code="E1")
    assert b.where_of_play(total) == "Bet Builder Max › Totale tiri in porta" and b.where_of_play(total, "I1") is None
    assert [x["league_code"] for x in summary["excluded"]] == ["E1", "I2"]
    assert summary["present"] == [{"league_code": "E1", "competition": "Championship", "markets": [
        {"market": "porta_squadra", "label": "Tiri in porta di squadra", "where": b.PRESENT["E1"]["porta_squadra"]}]}]
    assert summary["shots_rule"]["leagues"] == ["D1", "E0", "F1", "I1", "SP1"] and summary["shots_rule"]["only"] == "over"


def test_scheda_row_is_blocked_where_bet365_has_no_market():
    cand = s.Cand("STAT:sot:home:over:2.5", "Casa over 2,5 tiri in porta", 0.72, None, -1)
    gate_ok = {"state": s.STATE_TRIAL, "reason": None}
    open_row = s.live_row("porta_squadra", "Tiri in porta di squadra", "team", [cand], gate_ok)
    assert open_row["pick"] is not None and open_row["reason"] is None
    blocked = s.live_row("porta_squadra", "Tiri in porta di squadra", "team", [cand], gate_ok, b.REASON)
    assert blocked["pick"] is None and blocked["reason"] == b.REASON
    # senza una giocata che passa la regola il motivo resta quello di sempre
    assert s.live_row("porta_squadra", "Tiri in porta di squadra", "team", [], gate_ok, b.REASON)["reason"] != b.REASON


def test_colpi_stay_observed_where_bet365_has_no_team_shots(monkeypatch):
    from app.services.cecchino_v5 import pipeline
    from app.services.cecchino_v5.rosa_exam import State

    added = []
    fake_db = SimpleNamespace(add=added.append)
    serie_b = SimpleNamespace(id=1, match_date=DAY, league_code="I2", home_team="Monza", away_team="Como", home_team_history="a", away_team_history="b")
    champ = SimpleNamespace(id=2, match_date=DAY, league_code="E1", home_team="Leeds", away_team="Hull", home_team_history="c", away_team_history="d")
    serie_a = SimpleNamespace(id=3, match_date=DAY, league_code="I1", home_team="Udinese", away_team="Frosinone", home_team_history="e", away_team_history="f")
    serie_a_under = SimpleNamespace(id=4, match_date=DAY, league_code="I1", home_team="Lecce", away_team="Pisa", home_team_history="g", away_team_history="h")
    under = c.Colpo(c.KIND_COLPO, "away", 6.5, "under", 0.59, 0.45, 6.12, 6.95, ["motivo"])
    over = c.Colpo(c.KIND_COLPO, "home", 5.5, "over", 0.59, 0.45, 6.12, 5.2, ["motivo"])
    assert under.shown and over.shown
    monkeypatch.setattr(c, "season_state", lambda db, before: State())
    monkeypatch.setattr(c, "fixture_colpi", lambda hist, st, f: [over if f.id == 3 else under])
    pipeline._place_colpi(fake_db, [serie_b, champ, serie_a, serie_a_under], None, set(), SimpleNamespace(created={}, errors=[]), NOW)
    by_fixture = {p.fixture_id: p for p in added}
    for fid in (1, 2):  # Serie B e, dal 11/12/2026, Championship: fuori dai cinque maggiori
        assert by_fixture[fid].status == "colpo_oss" and by_fixture[fid].legs_json["shown"] is False and by_fixture[fid].legs_json["reason"] == b.REASON
    assert by_fixture[3].status == "colpo_prova" and by_fixture[3].legs_json["shown"] is True  # Serie A, «piu' di»: si gioca
    assert by_fixture[4].status == "colpo_oss" and by_fixture[4].legs_json["reason"] == b.REASON_UNDER  # Serie A, under: no


def test_report_is_saved_listed_and_cancelled_without_deleting(db):  # noqa: F811
    add_fixture(db, 1, NOW + timedelta(hours=4))
    add_play(db, 11, 1, "colpo_porta_osp", "colpo_prova", "STAT:sot:away:under:6.5", 0.59, None, COLPO_LEGS)
    add_play(db, 12, 1, "cons_angoli", "consiglio", "STAT:corners:total:over:8.5", 0.71, None, {"kind": "scheda"})
    add_play(db, 13, 1, "cons_falli_giocatore", "nascosta", "PLAYER:fouls:1:99", 0.70, None, {"kind": "scheda"})
    add_play(db, 14, 1, "colpo_porta_casa", "colpo_oss", "STAT:sot:home:over:3.5", 0.60, None, COLPO_LEGS)

    out = b.save_report(db, USER, 11, now=NOW)
    assert out["play_id"] == 11 and out["report"]["by"] == "Antonio Riccardi" and out["report"]["at"].startswith("2026-12-08T09:00:00")
    b.save_report(db, OTHER, 11, now=NOW + timedelta(minutes=5))
    b.save_report(db, USER, 12, now=NOW + timedelta(minutes=6))
    # solo le giocate mostrate si possono segnalare
    for hidden in (13, 14, 999):
        with pytest.raises(b.ReportError) as e:
            b.save_report(db, USER, hidden, now=NOW)
        assert e.value.status == 404
    with pytest.raises(b.ReportError):
        b.save_report(db, OTHER, 12, cancel=True, now=NOW)  # niente da annullare

    summary = b.summary(db)
    assert summary["to_review"] == 1 and summary["cancelled"] == 0
    rows = {(r["league_code"], r["market"]): r for r in summary["reports"]}
    sot = rows[("I2", "porta_squadra")]  # singole e multiple sono tiri in porta di squadra
    assert sot["reports"] == 2 and sot["fixtures"] == 1 and sot["users"] == ["Antonio Riccardi", "Giovanni Verdi"]
    assert sot["already_excluded"] is True and sot["competition"] == "Serie B" and sot["market_label"] == "Tiri in porta di squadra"
    corners = rows[("I2", "angoli")]
    assert corners["already_excluded"] is False and corners["reports"] == 1 and corners["examples"] == ["STAT:corners:total:over:8.5"]
    serie_b = next(x for x in summary["excluded"] if x["league_code"] == "I2")
    assert len(serie_b["markets"]) == 4

    # la segnalazione arriva alla scheda partita, alla card dei colpi e alla pagina del giorno
    plays = list(db.query(CecchinoV5Play).filter(CecchinoV5Play.fixture_id == 1))
    assert c.fixture_block(db, plays)["colpi"][0]["bet365_report"]["by"] == "Giovanni Verdi"  # l'ultima
    board = g.day_board(db, DAY)["fixtures"][0]["plays"]
    assert {p["play_id"]: bool(p["bet365_report"]) for p in board} == {11: True, 12: True}

    # annullare non cancella la riga; rifarla la riattiva
    assert b.save_report(db, USER, 12, cancel=True, now=NOW + timedelta(minutes=9))["report"] is None
    assert db.query(CecchinoV5MarketReport).count() == 3 and b.summary(db)["cancelled"] == 1 and b.summary(db)["to_review"] == 0
    assert b.save_report(db, USER, 12, now=NOW + timedelta(minutes=10))["report"]["by"] == "Antonio Riccardi"
    assert db.query(CecchinoV5MarketReport).count() == 3 and b.reports_for(db, []) == {}


def test_reading_reports_never_breaks_the_card():
    class Broken:
        def begin_nested(self):
            raise RuntimeError("tabella assente")

    assert b.safe_reports(Broken(), [1, 2]) == {} and b.safe_reports(Broken(), []) == {}


def test_tabs_may_report_and_read():
    from app.core.access_control import is_path_allowed

    for tab in ("cecchino-today", "cecchino-v5"):
        tabs = frozenset({tab})
        assert is_path_allowed(tabs, "POST", "/api/cecchino/v5/scheda/mercato-assente")
        assert is_path_allowed(tabs, "GET", "/api/cecchino/v5/mercati-assenti")
        assert not is_path_allowed(tabs, "POST", "/api/cecchino/v5/mercati-assenti")
    assert not is_path_allowed(frozenset({"diario-analisi"}), "POST", "/api/cecchino/v5/scheda/mercato-assente")
