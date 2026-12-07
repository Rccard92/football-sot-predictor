"""Analista AI della V5 (app/services/cecchino_v5/analyst.py, docs/v5/esami/ANALISTA_AI_PREREGISTRAZIONE.md)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base
from app.models.cecchino_v4 import V4_TABLES, CecchinoV4Fixture, CecchinoV4PlayerMinutes
from app.models.cecchino_v5 import CecchinoV5AnalystReport, CecchinoV5AnalystVerdict, CecchinoV5Play
from app.services.cecchino_v5 import analyst as a
from app.services.cecchino_v5 import scheda as s
from app.services.cecchino_v5.model import HistMatch

NOW = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)
DAY = date(2026, 12, 8)
CHECKS_CLEAN = {k: "niente" for k in a.CHECKS}


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    tables = list(V4_TABLES) + [CecchinoV5Play.__table__, CecchinoV5AnalystReport.__table__, CecchinoV5AnalystVerdict.__table__]
    Base.metadata.create_all(engine, tables=tables)
    session = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def add_fixture(db, fid: int, kickoff: datetime, home: str = "Casa", away: str = "Ospite") -> CecchinoV4Fixture:
    f = CecchinoV4Fixture(
        id=fid, api_fixture_id=1000 + fid, league_code="I1", api_league_id=135, competition="Serie A", season_label="2026/27",
        match_date=DAY, kickoff_at=kickoff, home_team_api_id=1, away_team_api_id=2, home_team=home, away_team=away,
        home_team_history=home, away_team_history=away, referee="Rossi",
    )
    db.add(f)
    db.commit()
    return f


def add_play(db, pid: int, fid: int, market: str, key: str, p: float = 0.72, status: str = "consiglio", legs: dict | None = None, result: str | None = None):
    db.add(CecchinoV5Play(
        id=pid, day=DAY, specialist=f"cons_{market}", status=status, version="t", fixture_id=fid, league_code="I1", market_key=key,
        label=key, expected=9.5, probability=p, prob_prudent=p, quota=1.46, bookmaker_id=-1, result=result, created_at=NOW,
        legs_json={"kind": "scheda", "market": market, "pick_label": f"giocata {pid}", "min_quota": 1.46, **(legs or {})},
    ))
    db.commit()


def payload(fid: int, verdicts: list[dict], checks: dict | None = None) -> dict:
    return {"fixture_id": fid, "checks": checks or CHECKS_CLEAN, "summary": "Niente da segnalare.", "sources": ["gazzetta.it"], "verdicts": verdicts}


def test_verdict_needs_reason_and_note_unless_confirmed():
    assert a.clean_verdict({"play_id": 1, "verdict": "confermo", "reason": "meteo"}) == {"play_id": 1, "verdict": "confermo", "reason": "nessuno", "note": None}
    with pytest.raises(a.AnalystError):
        a.clean_verdict({"play_id": 1, "verdict": "scarto"})
    with pytest.raises(a.AnalystError):
        a.clean_verdict({"play_id": 1, "verdict": "dubbio", "reason": "assenze"})  # manca la nota
    with pytest.raises(a.AnalystError):
        a.clean_verdict({"play_id": 1, "verdict": "forse"})
    ok = a.clean_verdict({"play_id": "7", "verdict": "Scarto", "reason": "assenze", "note": "Centravanti squalificato"})
    assert ok["play_id"] == 7 and ok["verdict"] == "scarto"


def test_checks_must_be_all_six_with_valid_values():
    assert a.clean_checks({**CHECKS_CLEAN, "meteo": "SEGNALO"})["meteo"] == "segnalo"
    with pytest.raises(a.AnalystError):
        a.clean_checks({"assenze": "niente"})
    with pytest.raises(a.AnalystError):
        a.clean_checks({**CHECKS_CLEAN, "dati": "boh"})


def test_save_only_before_kickoff_and_for_every_sealed_play(db):
    add_fixture(db, 1, NOW + timedelta(hours=3))
    add_play(db, 11, 1, "tiri_squadra", "STAT:shots:total:over:22.5")
    add_play(db, 12, 1, "angoli", "STAT:corners:total:under:10.5", status="nascosta")
    confirm = [{"play_id": 11, "verdict": "confermo"}, {"play_id": 12, "verdict": "confermo"}]

    with pytest.raises(a.AnalystError) as e:  # non si scelgono le giocate: servono tutte
        a.save_report(db, payload(1, confirm[:1]), now=NOW)
    assert e.value.status == 422 and "12" in e.value.detail
    with pytest.raises(a.AnalystError) as e:  # giocata di un'altra partita
        a.save_report(db, payload(1, confirm + [{"play_id": 99, "verdict": "confermo"}]), now=NOW)
    assert e.value.status == 422
    with pytest.raises(a.AnalystError) as e:  # a partita iniziata il server rifiuta
        a.save_report(db, payload(1, confirm), now=NOW + timedelta(hours=3))
    assert e.value.status == 409
    with pytest.raises(a.AnalystError) as e:
        a.save_report(db, payload(404, confirm), now=NOW)
    assert e.value.status == 404

    out = a.save_report(db, payload(1, confirm), now=NOW)
    assert out["saved"] and out["verdicts"] == {"confermo": 2, "dubbio": 0, "scarto": 0} and out["revision"] == 1
    assert a.verdicts_for(db, [11, 12])[11]["verdict"] == "confermo"


def test_reason_must_match_a_flagged_check_and_second_submission_replaces(db):
    add_fixture(db, 1, NOW + timedelta(hours=3))
    add_play(db, 11, 1, "tiri_squadra", "STAT:shots:total:over:22.5")
    discard = [{"play_id": 11, "verdict": "scarto", "reason": "meteo", "note": "Allerta vento forte"}]
    with pytest.raises(a.AnalystError) as e:  # il motivo meteo vuole il controllo meteo segnato
        a.save_report(db, payload(1, discard), now=NOW)
    assert e.value.status == 422
    a.save_report(db, payload(1, [{"play_id": 11, "verdict": "confermo"}]), now=NOW)
    out = a.save_report(db, payload(1, discard, {**CHECKS_CLEAN, "meteo": "segnalo"}), now=NOW + timedelta(hours=1))
    assert out["revision"] == 2
    v = db.query(CecchinoV5AnalystVerdict).one()
    assert (v.verdict, v.reason, v.revisions) == ("scarto", "meteo", 2)
    assert db.query(CecchinoV5AnalystReport).one().checks_json["meteo"] == "segnalo"
    # la giocata non viene toccata
    play = db.get(CecchinoV5Play, 11)
    assert play.probability == 0.72 and play.status == "consiglio"
    # un motivo che non e' fra i sei controlli (formazione) non chiede un controllo segnato
    bench = [{"play_id": 11, "verdict": "scarto", "reason": "formazione", "note": "In panchina nella formazione ufficiale"}]
    assert a.save_report(db, payload(1, bench), now=NOW + timedelta(hours=2))["verdicts"]["scarto"] == 1


def hist_match(day: date, home: str, away: str, shots: tuple[float, float]) -> HistMatch:
    return HistMatch(division="I1", season=2026, day=day, home=home, away=away, referee=None, values={"shots": shots}, goals=None)


def test_team_recent_is_for_against_from_the_team_side_and_flags_stale_history():
    matches = [
        hist_match(date(2026, 10, 1), "Casa", "X", (14, 9)),
        hist_match(date(2026, 11, 30), "Y", "Casa", (8, 17)),
        hist_match(date(2026, 12, 8), "Casa", "Ospite", (99, 99)),  # la partita stessa non conta
        hist_match(date(2026, 10, 20), "Ospite", "Z", (10, 10)),
    ]
    recent = a.team_recent(matches, {"Casa", "Ospite"}, DAY, ("shots",))
    assert [r["d"] for r in recent["Casa"]] == ["2026-11-30", "2026-10-01"]
    assert recent["Casa"][0] == {"d": "2026-11-30", "v": "T", "opp": "Y", "shots": "17-8"}
    f = SimpleNamespace(home_team_history="Casa", away_team_history="Ospite", match_date=DAY, referee=None)
    flags = a.data_flags(f, recent)
    assert any(x.startswith("ospite: ultima partita") for x in flags) and "arbitro non noto" in flags
    assert not any(x.startswith("casa") for x in flags)


def test_dossier_index_then_detail(db, monkeypatch):
    monkeypatch.setattr("app.services.cecchino_v5.playable.team_breakdown", lambda *args, **kwargs: None)
    add_fixture(db, 1, NOW + timedelta(hours=3))
    add_fixture(db, 2, NOW - timedelta(hours=1), "Iniziata", "Altra")
    add_fixture(db, 3, NOW + timedelta(hours=5), "Senza", "Giocate")
    add_play(db, 11, 1, "tiri_squadra", "STAT:shots:total:over:22.5")
    add_play(db, 12, 1, "tiri_giocatore", "PLAYER:shots:2:7", legs={"player_api_id": 7, "team": "Casa", "lineup_source": "probabile", "quality": ["formazione probabile"]})
    add_play(db, 21, 2, "tiri_squadra", "STAT:shots:total:over:20.5")
    old = add_fixture_for_player(db)
    db.add(CecchinoV4PlayerMinutes(fixture_id=old, team_api_id=1, player_api_id=7, player_name="Rossi", minutes=90, started=True, shots_total=3, shots_on=1, fouls_committed=2))
    db.commit()

    index = a.dossier(db, DAY, now=NOW)
    assert [r["fixture_id"] for r in index["fixtures"]] == [1]  # la 2 e' iniziata, la 3 non ha giocate
    assert index["fixtures"][0]["picks"] == 2 and index["fixtures"][0]["to_judge"] is True
    assert set(index["protocol"]["controlli"]) == set(a.CHECKS)
    assert [r["fixture_id"] for r in a.dossier(db, DAY, only_open=False, now=NOW)["fixtures"]] == [2, 1]

    hist = SimpleNamespace(matches=[hist_match(date(2026, 12, 1), "Casa", "X", (14, 9))])
    detail = a.dossier(db, DAY, fixture_ids=[1], now=NOW, hist=hist)["fixtures"][0]
    assert detail["open"] and detail["match"] == "Casa - Ospite" and detail["recent"]["home"][0]["shots"] == "14-9"
    team, player = detail["picks"]
    assert team["play_id"] == 11 and team["shown"] and "recent" not in team
    assert player["recent"] == [{"d": "2026-12-01", "min": 90, "tit": True, "val": 3}] and player["data_flags"] == ["formazione probabile"]
    assert any(x.startswith("ospite: nessuna partita") for x in detail["data_flags"])

    a.save_report(db, payload(1, [{"play_id": 11, "verdict": "confermo"}, {"play_id": 12, "verdict": "confermo"}]), now=NOW)
    again = a.dossier(db, DAY, fixture_ids=[1], now=NOW, hist=hist)["fixtures"][0]
    assert again["picks"][0]["analyst"]["verdict"] == "confermo" and again["analyst_report"]["revisions"] == 1
    assert a.dossier(db, DAY, now=NOW)["fixtures"][0]["to_judge"] is False


def add_fixture_for_player(db) -> int:
    f = CecchinoV4Fixture(
        id=90, api_fixture_id=9090, league_code="I1", api_league_id=135, competition="Serie A", season_label="2026/27",
        match_date=date(2026, 12, 1), kickoff_at=NOW - timedelta(days=7), home_team_api_id=1, away_team_api_id=3,
        home_team="Casa", away_team="X",
    )
    db.add(f)
    db.commit()
    return 90


def rows(n: int, won: int, verdict: str, p: float = 0.72, start: int = 0, reason: str = "nessuno") -> list[dict]:
    """n giocate, una per partita, le prime `won` vinte."""
    return [
        {"fixture_id": start + i, "verdict": verdict, "reason": reason, "probability": p, "result": "vinta" if i < won else "persa", "shown": True}
        for i in range(n)
    ]


def test_trial_waits_for_300_closed_and_40_discarded():
    t = a.trial_from_rows(rows(200, 144, "confermo") + rows(30, 12, "scarto", start=1000, reason="assenze"))
    assert t["summary"]["state"] == a.STATE_TRIAL and t["summary"]["closed"] == 230
    assert t["summary"]["difference"] == pytest.approx(0.72 - 0.40, abs=1e-4)
    # 300 chiuse ma solo 30 scarti: ancora in prova
    t = a.trial_from_rows(rows(280, 200, "confermo") + rows(30, 12, "scarto", start=1000, reason="assenze"))
    assert t["summary"]["state"] == a.STATE_TRIAL
    # le giocate senza esito non contano
    open_rows = [{**r, "result": None} for r in rows(50, 0, "scarto", start=5000, reason="meteo")]
    t = a.trial_from_rows(rows(280, 200, "confermo") + rows(30, 12, "scarto", start=1000, reason="assenze") + open_rows)
    assert t["summary"]["closed"] == 310 and t["summary"]["judged"] == 360 and t["summary"]["discarded_closed"] == 30


def test_trial_passes_only_if_discarded_do_worse_even_in_the_worst_case():
    good = a.trial_from_rows(rows(260, 190, "confermo") + rows(50, 24, "scarto", start=1000, reason="assenze"))
    assert good["summary"]["state"] == a.STATE_PASSED and good["summary"]["difference_low"] > 0
    assert good["discarded_by_reason"]["assenze"]["n"] == 50
    same = a.trial_from_rows(rows(260, 187, "confermo") + rows(50, 35, "scarto", start=1000, reason="assenze"))
    assert same["summary"]["state"] == a.STATE_FAILED and "non aggiunge" in same["summary"]["reason"]
    # dubbio si conta ma non entra nella misura
    with_doubt = a.trial_from_rows(rows(260, 190, "confermo") + rows(50, 24, "scarto", start=1000, reason="assenze") + rows(40, 0, "dubbio", start=2000, reason="meteo"))
    assert with_doubt["summary"]["difference"] == good["summary"]["difference"] and with_doubt["by_verdict"]["dubbio"]["n"] == 40


def test_trial_fails_as_filter_if_it_almost_never_discards():
    t = a.trial_from_rows(rows(590, 425, "confermo") + rows(10, 2, "scarto", start=1000, reason="assenze"))
    assert t["summary"]["state"] == a.STATE_FAILED and "troppo di rado" in t["summary"]["reason"]


def test_group_error_is_by_fixture():
    spread = a.group_stats([(i, 0.7, i % 2 == 0) for i in range(40)])
    same_fixture = a.group_stats([(i // 4, 0.7, (i // 4) % 2 == 0) for i in range(40)])  # 4 giocate per partita, stesso esito
    assert spread["residual"] == pytest.approx(same_fixture["residual"])
    assert same_fixture["se"] > spread["se"] * 1.8


def test_scheda_row_shows_the_verdict_without_changing_the_pick():
    play = SimpleNamespace(id=5, status="consiglio", bookmaker_id=-1, market_key="STAT:shots:total:over:22.5", label="x",
                           probability=0.72, quota=1.46, result=None, legs_json={"pick_label": "Tiri totali over 22,5", "min_quota": 1.46})
    g = s.gate_from_outcomes([], "tiri_squadra")
    verdict = {"verdict": "scarto", "reason": "meteo", "note": "Vento forte", "at": "2026-12-08 10:00"}
    row = s.sealed_row("tiri_squadra", "Tiri", "team", play, g, None, verdict)
    plain = s.sealed_row("tiri_squadra", "Tiri", "team", play, g, None)
    assert row["pick"]["analyst"] == verdict and plain["pick"]["analyst"] is None
    assert {k: v for k, v in row["pick"].items() if k != "analyst"} == {k: v for k, v in plain["pick"].items() if k != "analyst"}
    assert s.analyst_verdicts(SimpleNamespace(), [5]) == {}  # una lettura che fallisce non rompe la scheda
