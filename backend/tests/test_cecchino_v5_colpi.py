"""Colpi scelti della V5, in prova (app/services/cecchino_v5/colpi.py, docs/v5/esami/COLPI_SCELTI_PREREGISTRAZIONE.md)."""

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
from app.models.cecchino_v4 import V4_TABLES, CecchinoV4Fixture
from app.models.cecchino_v5 import (
    CecchinoV5AnalystReport,
    CecchinoV5AnalystVerdict,
    CecchinoV5FoundQuote,
    CecchinoV5MarketReport,
    CecchinoV5Play,
)
from app.services.cecchino_v5 import analyst as a
from app.services.cecchino_v5 import colpi as c
from app.services.cecchino_v5 import scheda as s
from app.services.cecchino_v5.rosa_exam import State
from tests.test_cecchino_v5_rosa import season

@compiles(JSONB, "sqlite")
def _jsonb_sqlite(_type, _compiler, **_kw):
    return "JSON"


NOW = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)
DAY = date(2026, 12, 8)


def state() -> State:
    st = State()
    fixtures, _rows = season(end=date(2026, 10, 1))
    for f in fixtures:
        st.update(f, [])
    return st


def fixture(home: int = 20, away: int = 1, fid: int = 1, hist: bool = True) -> SimpleNamespace:
    return SimpleNamespace(
        id=fid, league_code="X", match_date=DAY, home_team_api_id=home, away_team_api_id=away, home_team="Forte", away_team="Debole",
        home_team_history="forte" if hist else None, away_team_history="debole", referee=None,
    )


def breakdown(home: float, away: float, **kw) -> SimpleNamespace:
    base = dict(home=home, away=away, league_home=4.8, league_away=3.9, att_home=1.0, def_home=1.0, att_away=1.0, def_away=1.0, model="fase2")
    return SimpleNamespace(**{**base, **kw})


def test_keys_fit_the_table_and_are_recognised():
    keys = [c.specialist_key(kind, side) for kind in (c.KIND_COLPO, c.KIND_GAMBA) for side in c.SIDES]
    assert len(set(keys)) == 6 and all(len(k) <= 24 for k in keys) and len(c.STATUS_COLPO) <= 16 and len(c.STATUS_GAMBA) <= 16
    assert all(c.is_colpo(k) for k in keys) and not c.is_colpo("cons_porta_squadra") and not c.is_colpo(None)
    assert c.kind_of("colpo_porta_tot") == c.KIND_COLPO and c.kind_of("gamba_porta_osp") == c.KIND_GAMBA


def test_best_line_needs_band_and_distance():
    model = {(4.5, "over"): 0.60, (5.5, "over"): 0.45, (5.5, "under"): 0.55, (3.5, "over"): 0.74}
    plain = {(4.5, "over"): 0.50, (5.5, "over"): 0.40, (5.5, "under"): 0.60, (3.5, "over"): 0.66}
    assert c.best_line(model, plain, (0.55, 0.65), 0.08) == ((4.5, "over"), pytest.approx(0.10))
    assert c.best_line(model, plain, (0.55, 0.65), 0.12) is None  # la distanza non basta: nessun colpo
    assert c.best_line(model, plain, (0.68, 0.78), 0.05) == ((3.5, "over"), pytest.approx(0.08))
    assert c.best_line(model, model, (0.55, 0.65), 0.08) is None  # il modello dice quello che dicono le medie


def test_no_pick_is_a_valid_answer(monkeypatch):
    st = state()
    f = fixture()
    season_exp = st.season_expect(SimpleNamespace(league="X", home_id=20, away_id=1), "sot")
    monkeypatch.setattr("app.services.cecchino_v5.playable.team_breakdown", lambda *args, **kw: breakdown(*season_exp))
    assert c.fixture_colpi(None, st, f) == []  # stessa attesa delle medie: niente da giocare
    monkeypatch.setattr("app.services.cecchino_v5.playable.team_breakdown", lambda *args, **kw: None)
    assert c.fixture_colpi(None, st, f) == []
    monkeypatch.setattr("app.services.cecchino_v5.playable.team_breakdown", lambda *args, **kw: breakdown(3.0, 3.0))
    assert c.fixture_colpi(None, st, fixture(hist=False)) == []  # squadra non collegata allo storico
    assert c.fixture_colpi(None, State(), f) == []  # squadre senza partite di quest'anno


def test_a_pick_carries_its_numbers_and_its_reasons(monkeypatch):
    st = state()
    f = fixture()
    season_exp = st.season_expect(SimpleNamespace(league="X", home_id=20, away_id=1), "sot")
    # il modello si aspetta molto meno delle medie per la squadra di casa: attacco valutato piu' basso. Si cerca uno
    # scarto per cui una linea cade nella fascia 55-65% (dipende da dove cadono le linee, non e' garantito per ogni attesa)
    picks, home = [], None
    for pct in range(60, 92, 2):
        k = pct / 100.0
        b = breakdown(season_exp[0] * k, season_exp[1], att_home=st.attack(20, "sot") * k, def_away=st.defence(1, "sot"))
        monkeypatch.setattr("app.services.cecchino_v5.playable.team_breakdown", lambda *args, _b=b, **kw: _b)
        picks = c.fixture_colpi(None, st, f)
        home = next((p for p in picks if p.kind == c.KIND_COLPO and p.side == "home"), None)
        if home is not None:
            break
    assert home is not None
    assert home.direction == "under" and 0.55 <= home.probability <= 0.65 and home.thesis >= 0.08
    assert home.market_key == f"STAT:sot:home:under:{home.line:.1f}" and home.min_quota == round(1.05 / home.probability, 2)
    assert home.reasons[0].startswith("Il modello si aspetta") and "per Forte" in home.reasons[0]
    assert any("l'attacco del Forte meno" in r for r in home.reasons[1:])  # il motivo principale e' l'attacco
    assert not any(p.side == "away" and p.kind == c.KIND_COLPO for p in picks)  # sull'ospite modello e medie coincidono
    legs = home.legs()
    assert legs["kind"] == "colpo" and legs["reasons"] == home.reasons and legs["p_season"] == pytest.approx(home.p_season, abs=1e-4)
    gamba = next((p for p in picks if p.kind == c.KIND_GAMBA and p.side == "home"), None)
    if gamba is not None:  # la gamba e' una linea piu' sicura dello stesso verso
        assert 0.68 <= gamba.probability <= 0.78 and gamba.direction == "under" and gamba.line > home.line


def test_trial_waits_for_150_and_judges_like_the_rules():
    def rows(n: int, won: int, p: float = 0.60, plain: float = 0.50, found: float | None = None) -> list[dict]:
        return [{"won": i < won, "probability": p, "p_season": plain, "found": found} for i in range(n)]

    assert c.summarize([])["state"] == c.STATE_TRIAL and c.summarize([])["n"] == 0
    few = c.summarize(rows(40, 10))
    assert few["state"] == c.STATE_TRIAL and few["needed"] == 150  # pochi colpi: resta in prova, non bocciato
    assert c.summarize(rows(160, 98))["state"] == c.STATE_OK
    assert c.summarize(rows(160, 84))["state"] == c.STATE_BAD  # vincono come dicevano le medie
    quoted = c.summarize(rows(10, 6, found=1.80))
    assert quoted["with_found_quota"] == 10 and quoted["profit_found"] == pytest.approx((6 * 0.8 - 4) / 10)


# --- con il database ---------------------------------------------------------------------------------------------------
@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    tables = list(V4_TABLES) + [CecchinoV5Play.__table__, CecchinoV5FoundQuote.__table__, CecchinoV5AnalystReport.__table__,
                                CecchinoV5AnalystVerdict.__table__, CecchinoTodayFixture.__table__, CecchinoV5MarketReport.__table__]
    Base.metadata.create_all(engine, tables=tables)
    session = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def add_fixture(db, fid: int, kickoff: datetime) -> CecchinoV4Fixture:
    f = CecchinoV4Fixture(
        id=fid, api_fixture_id=1000 + fid, league_code="I2", api_league_id=136, competition="Serie B", season_label="2026/27",
        match_date=DAY, kickoff_at=kickoff, home_team_api_id=fid * 10 + 1, away_team_api_id=fid * 10 + 2, home_team="Monza", away_team="Como",
        home_team_history="Monza", away_team_history="Como",
    )
    db.add(f)
    db.commit()
    return f


def add_play(db, pid: int, fid: int, specialist: str, status: str, key: str, p: float, result: str | None = None, legs: dict | None = None):
    db.add(CecchinoV5Play(
        id=pid, day=DAY, specialist=specialist, status=status, version="t", fixture_id=fid, league_code="I2", market_key=key, label=key,
        expected=6.1, probability=p, prob_prudent=p, quota=round(1.05 / p, 2), bookmaker_id=-1, result=result, created_at=NOW, legs_json=legs,
    ))
    db.commit()


COLPO_LEGS = {"kind": "colpo", "p_season": 0.47, "thesis": 0.12, "min_quota": 1.78, "expected_season": 6.95,
              "reasons": ["Il modello si aspetta 6,1 tiri in porta per Como, le medie di stagione 7,0."]}


def test_place_colpi_seals_once_and_never_forces_a_pick(monkeypatch):
    from app.services.cecchino_v5 import pipeline

    added = []
    fake_db = SimpleNamespace(add=added.append)
    # campionato dove Bet365 ha i tiri in porta di squadra, «piu' di» (fuori dai 5 maggiori, o con l'under, i colpi restano
    # osservati: test_cecchino_v5_bet365.py)
    f1 = SimpleNamespace(id=1, match_date=DAY, league_code="I1", home_team="Monza", away_team="Como", home_team_history="a", away_team_history="b")
    f2 = SimpleNamespace(id=2, match_date=DAY, league_code="I1", home_team="Bari", away_team="Pisa", home_team_history="c", away_team_history="d")
    f3 = SimpleNamespace(id=3, match_date=DAY, league_code="I1", home_team="X", away_team="Y", home_team_history=None, away_team_history="d")
    pick = c.Colpo(c.KIND_COLPO, "away", 6.5, "over", 0.59, 0.45, 6.12, 6.95, ["motivo"])
    leg = c.Colpo(c.KIND_GAMBA, "away", 7.5, "over", 0.74, 0.64, 6.12, 6.95, ["motivo"])
    weak = c.Colpo(c.KIND_COLPO, "home", 3.5, "over", 0.60, 0.51, 4.1, 3.7, ["motivo"])  # 9 punti: solo osservato
    assert pick.shown and leg.shown and not weak.shown
    monkeypatch.setattr(c, "season_state", lambda db, before: State())
    monkeypatch.setattr(c, "fixture_colpi", lambda hist, st, f: [pick, leg] if f.id == 1 else [weak] if f.id == 2 else [])
    report = SimpleNamespace(created={}, errors=[])
    taken: set = set()
    pipeline._place_colpi(fake_db, [f1, f2, f3], None, taken, report, NOW)
    assert [(p.specialist, p.status, p.market_key, p.bookmaker_id) for p in added] == [
        ("colpo_porta_osp", "colpo_prova", "STAT:sot:away:over:6.5", -1), ("gamba_porta_osp", "gamba_prova", "STAT:sot:away:over:7.5", -1),
        ("colpo_porta_casa", "colpo_oss", "STAT:sot:home:over:3.5", -1),  # sotto la soglia: sigillato per misurare, non mostrato
    ]
    assert added[0].legs_json["shown"] is True and added[2].legs_json["shown"] is False
    assert added[0].quota == round(1.05 / 0.59, 2) and added[0].legs_json["reasons"] == ["motivo"] and added[0].fixture_id == 1
    assert report.created == {"colpo_porta_osp": 1, "gamba_porta_osp": 1, "colpo_porta_casa": 1}  # la partita 3 non ha niente
    pipeline._place_colpi(fake_db, [f1, f2, f3], None, taken, report, NOW)
    assert len(added) == 3  # gia' sigillati: non si ripetono


def test_colpi_stay_out_of_the_scheda_trial_but_have_their_own(db):
    add_fixture(db, 1, NOW - timedelta(hours=5))
    add_play(db, 11, 1, "colpo_porta_osp", "colpo_prova", "STAT:sot:away:under:6.5", 0.59, "vinta", COLPO_LEGS)
    add_play(db, 12, 1, "gamba_porta_osp", "gamba_prova", "STAT:sot:away:under:7.5", 0.74, "vinta", {**COLPO_LEGS, "kind": "gamba", "p_season": 0.66})
    add_play(db, 13, 1, "prob_tiri_porta_osp", "osservazione", "STAT:sot:away:under:7.5", 0.72, "vinta", None)
    add_play(db, 14, 1, "colpo_porta_casa", "colpo_oss", "STAT:sot:home:over:3.5", 0.60, "persa", {**COLPO_LEGS, "p_season": 0.51})
    rows = s.load_rows(db)
    assert {r["specialist"] for r in rows} == {"prob_tiri_porta_osp"}  # colpi e gambe non entrano nella prova della scheda
    t = c.trial(db)
    assert t["colpi"]["n"] == 1 and t["colpi"]["won"] == 1 and t["colpi"]["state"] == c.STATE_TRIAL and t["gambe"]["n"] == 1
    assert t["colpi"]["p_season"] == 0.47 and t["gambe"]["p_model"] == 0.74
    assert t["tutti"]["colpi"]["n"] == 2 and t["tutti"]["colpi"]["won"] == 1  # con l'osservato sotto soglia


def test_day_list_card_block_found_quota_and_analyst(db, monkeypatch):
    monkeypatch.setattr("app.services.cecchino_v5.playable.team_breakdown", lambda *args, **kwargs: None)
    add_fixture(db, 1, NOW + timedelta(hours=4))
    add_fixture(db, 2, NOW + timedelta(hours=6))
    add_play(db, 11, 1, "colpo_porta_osp", "colpo_prova", "STAT:sot:away:under:6.5", 0.59, None, COLPO_LEGS)
    add_play(db, 12, 1, "gamba_porta_osp", "gamba_prova", "STAT:sot:away:under:7.5", 0.74, None, {**COLPO_LEGS, "kind": "gamba", "p_season": 0.66})
    add_play(db, 13, 1, "gamba_porta_tot", "gamba_prova", "STAT:sot:total:under:11.5", 0.71, None, {**COLPO_LEGS, "kind": "gamba", "p_season": 0.64})
    add_play(db, 21, 2, "cons_tiri_squadra", "consiglio", "STAT:shots:total:over:22.5", 0.72, None, {"kind": "scheda"})
    # osservati sotto soglia: non si vedono, non espongono la partita, l'analista non li giudica, niente quota trovata
    add_play(db, 14, 1, "colpo_porta_casa", "colpo_oss", "STAT:sot:home:over:3.5", 0.60, None, {**COLPO_LEGS, "p_season": 0.51})
    add_play(db, 22, 2, "colpo_porta_tot", "colpo_oss", "STAT:sot:total:over:8.5", 0.58, None, {**COLPO_LEGS, "p_season": 0.49})
    with pytest.raises(s.FoundQuoteError):
        s.save_found_quota(db, SimpleNamespace(user=None), 14, 1.80, now=NOW)

    day = c.day_list(db, DAY)
    assert day["colpi"] == 1 and day["gambe"] == 2 and day["fixtures_with_two_or_more_gambe"] == 1 and day["osservati_non_mostrati"] == 2
    assert [f["fixture_id"] for f in day["fixtures"]] == [1]  # la partita senza colpi non compare
    colpo = day["fixtures"][0]["colpi"][0]
    assert colpo["play_id"] == 11 and colpo["p_season"] == 0.47 and colpo["reasons"] == COLPO_LEGS["reasons"] and colpo["min_quota"] == 1.78
    assert c.day_list(db, DAY + timedelta(days=1))["fixtures"] == []  # un giorno senza colpi e' normale

    plays = list(db.query(CecchinoV5Play).filter(CecchinoV5Play.fixture_id == 1))
    block = c.fixture_block(db, plays)
    assert len(block["colpi"]) == 1 and len(block["gambe"]) == 2 and block["trial"]["colpi"]["state"] == c.STATE_TRIAL
    assert c.fixture_block(db, list(db.query(CecchinoV5Play).filter(CecchinoV5Play.fixture_id == 2))) is None

    # quota trovata anche sui colpi, solo prima del calcio d'inizio
    out = s.save_found_quota(db, SimpleNamespace(user=None), 11, 1.85, now=NOW)
    assert out["found"]["quota"] == 1.85
    assert c.day_list(db, DAY)["fixtures"][0]["colpi"][0]["found"]["quota"] == 1.85
    with pytest.raises(s.FoundQuoteError):
        s.save_found_quota(db, SimpleNamespace(user=None), 11, 1.85, now=NOW + timedelta(hours=5))

    # l'analista giudica colpi e gambe come le altre giocate della partita: servono tutti
    checks = {k: "niente" for k in a.CHECKS}
    body = {"fixture_id": 1, "checks": checks, "summary": "Niente da segnalare.", "verdicts": [{"play_id": 11, "verdict": "confermo"}]}
    with pytest.raises(a.AnalystError) as e:
        a.save_report(db, body, now=NOW)
    assert e.value.status == 422 and "12" in e.value.detail
    body["verdicts"] = [{"play_id": i, "verdict": "confermo"} for i in (11, 12, 13)]
    assert a.save_report(db, body, now=NOW)["verdicts"]["confermo"] == 3
    assert c.day_list(db, DAY)["fixtures"][0]["colpi"][0]["analyst"]["verdict"] == "confermo"
    listed = a.dossier(db, DAY, fixture_ids=[1], now=NOW, hist=SimpleNamespace(matches=[]))["fixtures"][0]
    assert listed["picks"][0]["market"] == "Singola (tiri in porta)" and listed["exposure"][0]["key"] == "colpo"
    # la partita ancora non giudicata: esposta all'analista grazie al colpo (qui la 2 ha solo un consiglio senza canoni)
    index = a.dossier(db, DAY, include_all=True, now=NOW, hist=SimpleNamespace(matches=[]))["fixtures"]
    assert [(r["fixture_id"], r["exposed"]) for r in index] == [(1, True), (2, False)]
