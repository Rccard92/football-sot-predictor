"""Lettura della partita (19/12/2026, docs/v5/LETTURA_PARTITA_PIANO.md): fatti pesa / racconto, lettura dell'analista,
consigli «giocherei» con la loro prova, canone di esposizione «arbitro»."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.models.cecchino_v4 import V4_TABLES, CecchinoV4Fixture, CecchinoV4PlayerMinutes, CecchinoV4ProbableLineup
from app.models.cecchino_v5 import (
    CecchinoV5AnalystProposal,
    CecchinoV5AnalystReport,
    CecchinoV5AnalystVerdict,
    CecchinoV5Play,
)
from app.services.cecchino_v5 import analyst as a
from app.services.cecchino_v5 import analyst_exposure as x
from app.services.cecchino_v5 import lettura as le
from app.services.cecchino_v5.model import HistMatch

NOW = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)
DAY = date(2026, 12, 19)
CHECKS_CLEAN = {k: "niente" for k in a.CHECKS}


@compiles(JSONB, "sqlite")
def _jsonb_sqlite(_type, _compiler, **_kw):
    return "JSON"


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    tables = list(V4_TABLES) + [
        CecchinoV5Play.__table__, CecchinoV5AnalystReport.__table__, CecchinoV5AnalystVerdict.__table__,
        CecchinoV5AnalystProposal.__table__, CecchinoTodayFixture.__table__,
    ]
    Base.metadata.create_all(engine, tables=tables)
    session = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def hm(day: date, home: str, away: str, cards: tuple[float, float], *, referee: str | None = None, goals=(1, 0),
       season: int | None = None, division: str = "I1", sot=(4.0, 3.0)) -> HistMatch:
    return HistMatch(division=division, season=season if season is not None else (day.year if day.month >= 7 else day.year - 1),
                     day=day, home=home, away=away, referee=referee, values={"cards": cards, "sot": sot}, goals=goals)


def add_fixture(db, fid: int = 1, kickoff: datetime = NOW + timedelta(hours=10), **kw) -> CecchinoV4Fixture:
    f = CecchinoV4Fixture(
        id=fid, api_fixture_id=1000 + fid, league_code="I1", api_league_id=135, competition="Serie A", season_label="2026/2027",
        match_date=DAY, kickoff_at=kickoff, home_team_api_id=10, away_team_api_id=20, home_team="AS Roma", away_team="Juventus",
        home_team_history="Roma", away_team_history="Juventus", referee="Andrea Colombo", **kw,
    )
    db.add(f)
    db.commit()
    return f


def add_play(db, pid: int, fid: int, market: str, key: str, p: float = 0.75, status: str = "consiglio", result: str | None = None):
    db.add(CecchinoV5Play(
        id=pid, day=DAY, specialist=f"cons_{market}", status=status, version="t", fixture_id=fid, league_code="I1", market_key=key,
        label=key, expected=1.75, probability=p, prob_prudent=p, quota=1.62, bookmaker_id=-1, result=result, created_at=NOW,
        legs_json={"kind": "scheda", "market": market, "pick_label": f"giocata {pid}", "min_quota": 1.39, "model": "v5.3"},
    ))
    db.commit()


# --- fatti ---------------------------------------------------------------------------------------------------------------
def test_referee_severity_pesa_and_home_away_split_is_only_story():
    league = [hm(date(2025, 9, d), f"H{d}", f"A{d}", (2.0, 2.0)) for d in range(1, 21)]  # lega: 4 a partita
    ref = [hm(date(2025, 10, d), f"H{d}", f"A{d}", (2.0, 3.0), referee="A. Colombo") for d in range(1, 13)]
    ref.append(hm(date(2025, 11, 1), "Fiorentina", "Juventus", (1.0, 3.0), referee="Andrea Colombo"))
    out = le.referee_facts(league + ref, division="I1", referee="Andrea Colombo", day=DAY, home="Roma", away="Juventus",
                           home_label="AS Roma", away_label="Juventus", v5_factor=1.081)
    assert out["matches"] == 13 and out["ratio"] > 1.08
    first = out["points"][0]
    assert first["weight"] == le.PESA and "tra i più severi" in first["text"] and "+8%" in first["text"]
    assert out["with_teams"][0]["team"] == "Juventus" and out["with_teams"][0]["last"]["cards"] == 3.0
    story = [p for p in out["points"] if p["weight"] == le.RACCONTO]
    assert any("Juventus" in p["text"] for p in story)
    assert any("agli ospiti" in p["text"] and "0,08" in p["text"] for p in story)


def test_referee_unknown_or_without_history():
    assert le.referee_facts([], division="I1", referee=None, day=DAY, home="Roma", away="Juventus", home_label="R", away_label="J") is None
    out = le.referee_facts([], division="I1", referee="Nuovo Arbitro", day=DAY, home="Roma", away="Juventus", home_label="R", away_label="J")
    assert out["matches"] == 0 and "nessuna partita" in out["points"][0]["text"]


def test_team_facts_rank_discipline_and_form_is_story():
    ms = []
    teams = ["Juventus", "Roma", "Lazio", "Milan", "Inter", "Napoli"]
    d = date(2026, 9, 1)
    for i in range(6):  # ogni squadra gioca contro le altre; la Juventus prende pochi cartellini
        for j in range(6):
            if i == j:
                continue
            h, aw = teams[i], teams[j]
            ms.append(hm(d, h, aw, (0.5 if h == "Juventus" else 2.0, 0.5 if aw == "Juventus" else 2.0), goals=(2, 0) if h == "Juventus" else (1, 1)))
            d += timedelta(days=1)
    out = le.team_facts(ms, division="I1", day=DAY, team="Juventus", label="Juventus")
    assert out["cards_rank"]["pos"] == 1 and out["cards_rank"]["three_plus"] == 0
    weights = [p["weight"] for p in out["points"]]
    assert weights[0] == le.PESA and "1ª più corretta" in out["points"][0]["text"]
    assert out["points"][-1]["weight"] == le.RACCONTO and "in classifica" in out["points"][-1]["text"]
    assert le.team_facts(ms, division="I1", day=DAY, team="Sconosciuta", label="X") is None


def test_h2h_is_story_with_max_cards():
    ms = [hm(date(2024 + i // 2, 3 if i % 2 else 10, 5), "Roma" if i % 2 else "Juventus", "Juventus" if i % 2 else "Roma",
             (1.0, 2.0), goals=(2, 1)) for i in range(4)]
    out = le.h2h_facts(ms, day=DAY, home="Roma", away="Juventus", home_label="AS Roma", away_label="Juventus")
    assert len(out["games"]) == 4 and all(p["weight"] == le.RACCONTO for p in out["points"])
    assert any("al massimo" in p["text"] for p in out["points"])
    assert le.h2h_facts(ms, day=DAY, home="Roma", away="Lazio", home_label="R", away_label="L") is None


def test_player_points_weights():
    p = le._Player(1, "Bryan Cristante", "AS Roma")
    for k in range(10):  # ammonito 4 volte su 10, un tiro in porta a partita, gol nelle ultime 3
        p.apps.append((DAY - timedelta(days=7 * (k + 1)), 90, True, 1 if k < 4 else 0, 0, 1, 100 + k))
    p.goals = {100: 1, 101: 1, 102: 1}
    q = le._Player(2, "Jhon Lucumí", "Juventus")
    q.apps = [(DAY - timedelta(days=7 * (k + 1)), 90, True, 0, 0, 0, 200 + k) for k in range(8)]
    out = le.player_points({1: p, 2: q}, {1: (12, 5), 2: (6, 0)}, "Andrea Colombo")
    kinds = {(o["player"], o["kind"]): o["weight"] for o in out}
    assert kinds[("Bryan Cristante", "ammonizioni")] == le.PESA
    assert kinds[("Bryan Cristante", "tiri_porta")] == le.PESA
    assert kinds[("Bryan Cristante", "gol")] == le.RACCONTO
    assert kinds[("Bryan Cristante", "contro_arbitro")] == le.RACCONTO
    assert not any(o["player"] == "Jhon Lucumí" for o in out)  # niente da dire: non si inventa


def test_build_facts_reads_lineup_minutes_and_goals(db):
    add_fixture(db)
    db.add(CecchinoV4ProbableLineup(fixture_id=1, taken_at=NOW, checked_at=NOW, lineups_json={
        "home": {"starters": [{"id": 778, "name": "Bryan Cristante"}]}, "away": {"starters": [{"id": 1929, "name": "Jhon Lucumí"}]},
    }, event_id=1))
    for k in range(6):
        fid = 50 + k
        db.add(CecchinoV4Fixture(
            id=fid, api_fixture_id=5000 + fid, league_code="I1", api_league_id=135, competition="Serie A", season_label="2026/2027",
            match_date=DAY - timedelta(days=7 * (k + 1)), kickoff_at=NOW - timedelta(days=7 * (k + 1)), home_team_api_id=10,
            away_team_api_id=30 + k, home_team="AS Roma", away_team=f"Rivale {k}", referee="A. Colombo" if k < 3 else "Altro Arbitro",
            status="FT", events_json=[{"type": "goal", "detail": "Normal Goal", "player_id": 778}] if k < 3 else [],
        ))
        db.add(CecchinoV4PlayerMinutes(fixture_id=fid, team_api_id=10, player_api_id=778, player_name="B. Cristante", minutes=90,
                                       started=True, yellow=1 if k < 3 else 0, red=0, shots_on=1))
    db.commit()
    f = db.get(CecchinoV4Fixture, 1)
    hist = SimpleNamespace(matches=[hm(date(2026, 10, 1), "Roma", "Juventus", (2.0, 1.0), referee="A. Colombo")])
    facts = le.safe_facts(db, hist, f)
    assert facts is not None and facts["lineup_source"] == "probabile"
    texts = [p["text"] for p in facts["points"]]
    assert any("Bryan Cristante" in t and "ammonito in 3 partite su 6" in t for t in texts)
    assert any("ha segnato in 3 delle ultime 5" in t for t in texts)
    assert any("ha ammonito Bryan Cristante 3 volte in 3 partite" in t for t in texts)
    # prima quello che pesa
    weights = [p["weight"] for p in facts["points"]]
    assert weights == sorted(weights, key=lambda w: 0 if w == le.PESA else 1)


# --- lettura dell'analista e consigli -------------------------------------------------------------------------------------
def test_clean_lettura_rules():
    assert a.clean_lettura(None) is None
    ok = a.clean_lettura({"punti": [{"testo": "Juve corretta", "peso": "PESA"}], "giocherei": [], "niente": "Linee già prezzate"})
    assert ok == {"punti": [{"testo": "Juve corretta", "peso": "pesa"}], "giocherei": [], "niente": "Linee già prezzate"}
    for bad in (
        {"punti": [], "niente": "x"},
        {"punti": [{"testo": "x", "peso": "forse"}], "niente": "x"},
        {"punti": [{"testo": "x", "peso": "pesa"}]},  # senza giocate serve il motivo
        {"punti": [{"testo": "x", "peso": "pesa"}], "giocherei": [{"perche": "x"}]},
        {"punti": [{"testo": "x", "peso": "pesa"}], "giocherei": [{"play_id": 1}, {"play_id": 1}]},
        {"punti": [{"testo": "x", "peso": "pesa"}] * 11, "niente": "x"},
    ):
        with pytest.raises(a.AnalystError):
            a.clean_lettura(bad)


def test_checks_now_include_referee_and_reason():
    assert "arbitro" in a.CHECKS and "arbitro" in a.REASONS
    with pytest.raises(a.AnalystError):
        a.clean_checks({k: "niente" for k in a.CHECKS if k != "arbitro"})


def test_save_with_lettura_stores_proposals_and_resave_keeps_old_ones_inactive(db, monkeypatch):
    add_fixture(db)
    add_play(db, 11, 1, "cartellini", "STAT:cards:away:under:2.5")
    monkeypatch.setattr(a, "proposal_line", lambda hist, f, key: {
        "market_key": "STAT:cards:total:over:4.5", "label": "Cartellini totali over 4,5", "probability": 0.55, "model": "v5.3", "expected": 4.9})
    body = {
        "fixture_id": 1, "checks": CHECKS_CLEAN, "summary": "Colombo severo, Juve corretta.", "verdicts": [{"play_id": 11, "verdict": "confermo"}],
        "lettura": {"punti": [{"testo": "Colombo tra i più severi", "peso": "pesa"}, {"testo": "Cristante 5 gialli con lui", "peso": "racconto"}],
                    "giocherei": [{"play_id": 11, "perche": "Juve la più corretta"}, {"market_key": "STAT:cards:total:over:4.5", "perche": "arbitro"}]},
    }
    out = a.save_report(db, body, now=NOW, hist_of=lambda _db: object())
    assert out["lettura"]["punti"] == 2 and [g["probability"] for g in out["lettura"]["giocherei"]] == [0.75, 0.55]
    props = db.query(CecchinoV5AnalystProposal).order_by(CecchinoV5AnalystProposal.id).all()
    assert [(p.play_id, p.active) for p in props] == [(11, True), (None, True)]
    rep = db.query(CecchinoV5AnalystReport).one()
    assert rep.lettura_json["giocherei"][0]["label"] == "giocata 11"
    # nuovo invio: oggi niente; i consigli di prima restano ma non attivi
    body2 = {**body, "lettura": {"punti": [{"testo": "Ci ho ripensato", "peso": "racconto"}], "niente": "Linea già al prezzo giusto"}}
    a.save_report(db, body2, now=NOW + timedelta(hours=1))
    props = db.query(CecchinoV5AnalystProposal).all()
    assert len(props) == 2 and not any(p.active for p in props)
    assert a.lettura_for(db, 1)["niente"] == "Linea già al prezzo giusto"
    # un invio senza lettura non cancella quella di prima
    a.save_report(db, {k: v for k, v in body.items() if k != "lettura"}, now=NOW + timedelta(hours=2))
    assert a.lettura_for(db, 1)["punti"][0]["testo"] == "Ci ho ripensato"
    # una giocata di un'altra partita non si consiglia
    with pytest.raises(a.AnalystError):
        a.save_report(db, {**body, "lettura": {"punti": [{"testo": "x", "peso": "pesa"}], "giocherei": [{"play_id": 999}]}}, now=NOW)


def test_proposal_line_rejects_bad_keys():
    f = SimpleNamespace(home_team_history="Roma", away_team_history="Juventus", league_code="I1", match_date=DAY, referee=None,
                        home_team="AS Roma", away_team="Juventus")
    for key in ("STAT:goals:total:over:2.5", "STAT:cards:total:over:4", "STAT:cards:total:over:30.5", "1X2:HOME"):
        with pytest.raises(a.AnalystError):
            a.proposal_line(object(), f, key)


def test_proposals_trial_settles_from_play_or_stats_and_judges_at_150(db):
    add_fixture(db, 1, kickoff=NOW - timedelta(hours=3), status="FT", ft_home=1, ft_away=1,
                stats_json={"home": {"yellow": 3, "red": 0}, "away": {"yellow": 2, "red": 1}})
    add_play(db, 11, 1, "cartellini", "STAT:cards:away:under:2.5", result="persa")
    for pid, key, p in ((11, "STAT:cards:away:under:2.5", 0.75), (None, "STAT:cards:total:over:4.5", 0.55), (None, "STAT:cards:home:under:2.5", 0.6)):
        db.add(CecchinoV5AnalystProposal(fixture_id=1, day=DAY, play_id=pid, market_key=key, label=key, probability=p, author="t",
                                         active=True, created_at=NOW, updated_at=NOW))
    db.add(CecchinoV5AnalystProposal(fixture_id=1, day=DAY, play_id=None, market_key="STAT:cards:total:under:4.5", label="x",
                                     probability=0.5, author="t", active=False, created_at=NOW, updated_at=NOW))
    db.commit()
    t = a.proposals_trial(db, DAY)
    assert t["summary"]["proposals"] == 3 and t["summary"]["closed"] == 3 and t["summary"]["state"] == a.STATE_TRIAL
    results = {r["market_key"]: r["result"] for r in t["proposals"]}
    assert results == {"STAT:cards:away:under:2.5": "persa", "STAT:cards:total:over:4.5": "vinta", "STAT:cards:home:under:2.5": "persa"}
    assert t["by_source"]["giocate_della_v5"]["n"] == 1 and t["by_source"]["linee_scelte"]["n"] == 2


def test_judge_proposals():
    few = a.group_stats([(i, 0.7, True) for i in range(100)])
    assert a.judge_proposals(few)[0] == a.STATE_TRIAL
    good = a.group_stats([(i, 0.6, i % 10 < 8) for i in range(150)])  # vincono l'80% contro il 60% stimato
    assert a.judge_proposals(good)[0] == a.STATE_PASSED
    flat = a.group_stats([(i, 0.7, i % 10 < 7) for i in range(150)])  # vincono quanto stima la V5
    assert a.judge_proposals(flat)[0] == a.STATE_FAILED


# --- canone di esposizione «arbitro» ------------------------------------------------------------------------------------
def _play(spec: str, status: str = "consiglio", key: str = "STAT:cards:away:under:2.5"):
    return SimpleNamespace(specialist=spec, status=status, market_key=key, label="Juventus under 2,5 cartellini", probability=0.755,
                           legs_json={"pick_label": "Juventus under 2,5 cartellini"})


def test_referee_canon_needs_a_shown_cards_pick_and_a_strong_referee():
    f = SimpleNamespace(id=1, home_team_api_id=10, away_team_api_id=20, home_team_history="Roma", away_team_history="Juventus",
                        match_date=DAY, referee="Andrea Colombo")
    strong = x.Context(referee={1: 1.081})
    keys = lambda plays, ctx: [r["key"] for r in x.fixture_reasons(f, plays, ctx)]  # noqa: E731
    assert keys([_play("cons_cartellini")], strong) == ["arbitro"]
    assert "severo" in x.fixture_reasons(f, [_play("cons_cartellini")], strong)[0]["text"]
    assert keys([_play("cons_cartellini")], x.Context(referee={1: 1.03})) == []
    assert "permissivo" in x.fixture_reasons(f, [_play("cons_cartellini")], x.Context(referee={1: 0.9}))[0]["text"]
    assert keys([_play("cons_cartellini", status="nascosta")], strong) == []  # non mostrata: nessun canone
    assert keys([_play("cons_angoli", key="STAT:corners:home:under:6.5")], strong) == []
    assert "arbitro" in x.EXPOSURE_KEYS and "arbitro" in a.PROTOCOL["canoni_di_esposizione"]


def test_referee_factors_skip_errors():
    f = SimpleNamespace(id=1, referee="X", home_team_history="A", away_team_history="B", league_code="I1", match_date=DAY)
    assert x.referee_factors(SimpleNamespace(), [f]) == {}  # storico finto: errore assorbito


def test_referee_matches_from_lab_with_v4_referees(db):
    """Arbitro dal database: cartellini del Lab, arbitro dalle partite V4, piu' le partite V4 che il Lab non ha."""
    from sqlalchemy import text

    db.execute(text(
        "CREATE TABLE cecchino_lab_matches (id INTEGER PRIMARY KEY, division_code TEXT, match_date DATE, home_team TEXT, "
        "away_team TEXT, referee TEXT, home_yellow_cards INT, away_yellow_cards INT, home_red_cards INT, away_red_cards INT, "
        "ft_home_goals INT, ft_away_goals INT)"
    ))
    add_fixture(db)
    old = date(2025, 10, 5)
    db.add(CecchinoV4Fixture(
        id=70, api_fixture_id=7070, league_code="I1", api_league_id=135, competition="Serie A", season_label="2025/2026",
        match_date=old, kickoff_at=NOW - timedelta(days=400), home_team_api_id=10, away_team_api_id=20, home_team="AS Roma",
        away_team="Juventus", home_team_history="Roma", away_team_history="Juventus", referee="A. Colombo", status="FT",
    ))
    db.add(CecchinoV4Fixture(  # stagione in corso, non ancora nel Lab: statistiche V4
        id=71, api_fixture_id=7071, league_code="I1", api_league_id=135, competition="Serie A", season_label="2026/2027",
        match_date=date(2026, 11, 8), kickoff_at=NOW - timedelta(days=40), home_team_api_id=30, away_team_api_id=20,
        home_team="Fiorentina", away_team="Juventus", home_team_history="Fiorentina", away_team_history="Juventus",
        referee="Andrea Colombo", status="FT", stats_json={"home": {"yellow": 1, "red": 0}, "away": {"yellow": 3, "red": 0}},
    ))
    db.commit()
    rows = [(1, old, "Roma", "Juventus", None, 2, 3, 0, 0), (2, date(2025, 10, 6), "Lazio", "Milan", None, 1, 1, 0, 0),
            (3, date(2024, 10, 6), "Lazio", "Milan", None, 9, 9, 0, 0)]  # 2024/25: stagione senza Colombo, fuori
    for r in rows:
        db.execute(text("INSERT INTO cecchino_lab_matches VALUES (:id, 'I1', :d, :h, :a, :ref, :yh, :ya, :rh, :ra, 1, 0)"),
                   dict(zip(("id", "d", "h", "a", "ref", "yh", "ya", "rh", "ra"), r)))
    db.commit()
    got = le.referee_matches_db(db, "I1", "Andrea Colombo", DAY)
    assert sorted((m.day, m.home, m.referee, m.values["cards"]) for m in got) == [
        (old, "Roma", "A. Colombo", (2.0, 3.0)),
        (date(2025, 10, 6), "Lazio", None, (1.0, 1.0)),
        (date(2026, 11, 8), "Fiorentina", "Andrea Colombo", (1.0, 3.0)),
    ]
    out = le.referee_facts(got, division="I1", referee="Andrea Colombo", day=DAY, home="Roma", away="Juventus",
                           home_label="AS Roma", away_label="Juventus")
    assert out["matches"] == 2
    assert le.referee_matches_db(db, "I1", "Mario Rossi", DAY) == []
