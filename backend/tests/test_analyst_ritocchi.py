"""Ritocchi del Diario del 17/12/2026 (versione 2 del 18/12): scarto e storico, Tabelle A e B, dati da verificare,
chiusura di tutte le gare. Controlli dell'ultimo capitolo del documento di Giovanni."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import BigInteger, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.analyst_extra import AnalystOddsRead
from app.models.analyst_journal import AnalystEntry, AnalystSetting
from app.models.analyst_sign_daily import AnalystSignDaily
from app.models.app_user import AppUser
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.services.analyst import storico as S


@compiles(BigInteger, "sqlite")
def _bigint_on_sqlite(_type, _compiler, **_kw):  # noqa: ANN001 - id BigInteger: su sqlite si numera da solo solo se INTEGER
    return "INTEGER"


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(_type, _compiler, **_kw):  # noqa: ANN001 - le colonne JSONB di Today su sqlite di prova
    return "JSON"


NOW = datetime(2026, 12, 18, 5, 0, tzinfo=timezone.utc)  # 6:00 ora italiana
D1, D2 = date(2026, 12, 10), date(2026, 12, 11)


# --- fasce e gruppi -------------------------------------------------------------------------------------------------


def test_scarto_and_quota_bands_and_groups():
    assert [S.scarto_band(v) for v in (-0.0001, 0.0, 0.0499, 0.05, 0.0999, 0.10, 0.1499, 0.15, 0.6)] == [
        "lt0", "0_5", "0_5", "5_10", "5_10", "10_15", "10_15", "15p", "15p"
    ]
    assert S.scarto_band(None) == "nd"
    assert [S.quota_band(q) for q in (1.44, 1.45, 1.59, 1.60, 1.99, 2.00, 3.4)] == ["lt145", "145_159", "145_159", "160_199", "160_199", "200p", "200p"]
    groups = {k: S.market_group(k) for k in (
        "HOME", "AWAY", "DRAW", "ONE_X", "X_TWO", "ONE_TWO", "UNDER_2_5", "OVER_1_5", "HOME_PT", "DRAW_PT", "UNDER_PT_1_5", "OVER_PT_0_5"
    )}
    assert groups == {
        "HOME": "secchi", "AWAY": "secchi", "DRAW": "x", "ONE_X": "doppie", "X_TWO": "doppie", "ONE_TWO": "doppie",
        "UNDER_2_5": "under", "OVER_1_5": "over", "HOME_PT": "pt", "DRAW_PT": "pt", "UNDER_PT_1_5": "pt", "OVER_PT_0_5": "pt",
    }


def _cell(wins: int, losses: int, quota: float) -> dict:
    a = S.Acc()
    for i in range(wins + losses):
        won = i < wins
        a.add(won, quota - 1 if won else -1.0)
    return S.storico_cell(a.n, a.profit_sum, a.profit_sq)


def test_green_only_when_whole_interval_above_zero():
    # 400 segni a 2,00: 220 vinti -> resa +10%, intervallo da +0,2% a +19,8%: verde
    c = _cell(220, 180, 2.0)
    assert c["n"] == 400 and c["roi"] == pytest.approx(0.10) and c["ci_low"] > 0 and c["green"] and not c["few"]
    half = 1.96 * math.sqrt((400 - 400 * 0.01) / 399) / 20
    assert c["ci_low"] == pytest.approx(0.10 - half, abs=1e-4)
    # 210 vinti: resa +5% ma l'intervallo tocca lo zero -> grigio (la regola vecchia, positivo e 300 gare, lo farebbe verde)
    c = _cell(210, 190, 2.0)
    assert c["roi"] > 0 and c["ci_low"] < 0 and not c["green"]
    # sotto 100 gare: «pochi dati», mai verde anche se tutte vinte
    c = _cell(64, 0, 1.5)
    assert c["few"] and not c["green"] and c["n"] == 64


# --- archivio, storico e Tabella B ----------------------------------------------------------------------------------


@pytest.fixture()
def db(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for m in (AppUser, CecchinoTodayFixture, AnalystEntry, AnalystOddsRead, AnalystSignDaily, AnalystSetting):
        m.__table__.create(engine)
    s = sessionmaker(bind=engine, expire_on_commit=False)()
    monkeypatch.setattr(S, "_diario_fixture", lambda f: f.league_name != "Fuori")
    S.clear_cache()
    yield s
    s.close()


def _kpi(**quotes) -> dict:
    return {"rows": [{"market_key": k, "quota_book": q, "quota_cecchino": qc} for k, (q, qc) in quotes.items()]}


def add_fx(db, fid, day, pid, ft=(2, 1), ht=(1, 0), status="FT", league="Serie A", **quotes):
    db.add(
        CecchinoTodayFixture(
            id=fid, scan_date=day, provider_source="api_football", provider_fixture_id=pid, local_fixture_id=pid, eligibility_status="eligible",
            home_team_name=f"Casa{fid}", away_team_name=f"Ospite{fid}", country_name="Italy", league_name=league,
            kickoff=datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=18), fixture_status=status,
            score_fulltime_home=ft[0], score_fulltime_away=ft[1], score_halftime_home=ht[0], score_halftime_away=ht[1],
            kpi_panel_json=_kpi(**quotes),
        )
    )


def archive(db):
    # gara 1 (10/12): 2-1, PT 1-0. HOME 2,00 / Cecchino 1,80 -> scarto +11,1% (10-15), vinto
    add_fx(db, 1, D1, 101, HOME=(2.0, 1.8), DRAW=(3.4, 3.6), OVER_2_5=(1.9, 2.0))
    # gara 2 (10/12): 0-0. HOME 2,10 / 1,90 -> +10,5% (10-15), perso; DRAW 3,2 senza Cecchino (nd)
    add_fx(db, 2, D1, 102, ft=(0, 0), ht=(0, 0), HOME=(2.1, 1.9), DRAW=(3.2, None), OVER_2_5=(2.0, 1.7))
    # gara 3: spostata dal 10 all'11 -> conta solo la riga dell'11 (1-1)
    add_fx(db, 3, D1, 103, ft=(None, None), ht=(None, None), status="PST", HOME=(1.4, 1.3))
    add_fx(db, 4, D2, 103, ft=(1, 1), ht=(0, 1), HOME=(1.5, 1.35), DRAW=(4.0, 3.0))
    # gara 5: non finita; gara 6: campionato fuori dal Diario -> non contano
    add_fx(db, 5, D2, 105, ft=(None, None), status="NS", HOME=(2.0, 1.8))
    add_fx(db, 6, D2, 106, league="Fuori", HOME=(2.0, 1.8))
    # chiusura letta per la gara 4 (Bet365): 1-X-2 2,5 / 3,0 / 3,0
    db.add(AnalystOddsRead(today_fixture_id=4, provider_fixture_id=103, kind="close", status="ok", read_at=NOW, bookmaker_id=8,
                           markets_json={"HOME": 2.5, "DRAW": 3.0, "AWAY": 3.0}))
    db.commit()


def test_archive_storico_recounted_by_hand(db):
    archive(db)
    out = S.build_archive(db, now=NOW, days=[D1, D2])
    assert out["signs"] == 8  # g1: 3, g2: 3, g4: 2 (g3 PST, g5 aperta, g6 fuori)
    smap = S.storico_map(db)
    home = smap["cells"][("HOME", "10_15")]
    # ricontato a mano, segno 1 con scarto 10-15%: g1 +1,00 (vinta a 2,00), g2 -1 (persa), g4 -1 (1-1, HOME 1,50 / 1,35
    # = +11,1%) -> 3 segni, resa -33,3%
    assert home["n"] == 3 and home["roi"] == pytest.approx(-1 / 3, abs=1e-4) and home["few"] and not home["green"]
    assert smap["cells"][("HOME", "10_15")] and ("DRAW", "nd") not in smap["cells"]  # senza Cecchino: fuori dallo storico
    # g4 (11/12): HOME 1,50 / 1,35 = +11,1% persa (1-1); DRAW 4,0 / 3,0 = +33% vinta
    assert smap["cells"][("DRAW", "15p")]["roi"] == pytest.approx(3.0)
    # attaccato alla scheda: scarto, fascia, «pochi dati»
    ev = S.attach_storico({"signs": [{"key": "HOME", "value": 0.1111}, {"key": "AWAY", "value": None}]}, smap)
    s0, s1 = ev["signs"]
    assert s0["scarto"] == 0.1111 and s0["scarto_band"] == "10_15" and s0["storico"]["n"] == 3 and s0["storico"]["few"]
    assert s0["storico"]["band_label"] == "da 10% a 15%" and s1["storico"] is None and s1["scarto_band"] is None
    saved = S.storico_to_save(smap, {"key": "HOME", "value": 0.1111})
    assert saved["scarto"] == 0.1111 and saved["n"] == 3 and saved["version"] == S.VERSION


def test_archive_rebuild_same_numbers_no_duplicates(db):
    archive(db)
    S.build_archive(db, now=NOW, days=[D1, D2])
    first = sorted((r.day, r.market_key, r.scarto_band, r.quota_band, r.n, r.won) for r in db.query(AnalystSignDaily))
    S.build_archive(db, now=NOW + timedelta(days=1), days=[D1, D2])
    again = sorted((r.day, r.market_key, r.scarto_band, r.quota_band, r.n, r.won) for r in db.query(AnalystSignDaily))
    assert first == again
    # una casella che sparisce (gara diventata non finita) resta con zero segni, la riga non si cancella
    db.get(CecchinoTodayFixture, 2).fixture_status = "NS"
    db.commit()
    S.build_archive(db, now=NOW, days=[D1])
    rows = db.query(AnalystSignDaily).filter_by(day=D1, market_key="DRAW", scarto_band="nd").all()
    assert len(rows) == 1 and rows[0].n == 0


def test_table_b_week_recount_and_clv_from(db):
    archive(db)
    S.build_archive(db, now=NOW, days=[D1, D2])
    b = S.table_b(db)
    assert b["total"] == 8 and b["clv_from"] == D2.isoformat()
    secchi = {r["band"]: r for r in b["rows"] if r["group"] == "secchi"}
    # 1 e 2 secchi: g1 HOME 2,00 vinto, g2 HOME 2,10 perso (2,00 e oltre); g4 HOME 1,50 perso (1,45-1,59)
    assert secchi["200p"]["n"] == 2 and secchi["200p"]["won"] == 1 and secchi["200p"]["roi"] == pytest.approx(0.0)
    low = secchi["145_159"]
    # chiusura g4: probabilita' senza margine di HOME = (1/2,5) / (1/2,5 + 1/3 + 1/3) = 0,375; CLV = 1,50 x 0,375 - 1
    assert low["clv_n"] == 1 and low["clv"] == pytest.approx(1.5 * 0.375 - 1, abs=1e-3) and low["expected"] == pytest.approx(0.375, abs=0.006)  # attese scritte a 2 decimali (0,38)
    assert low["small"] and low["n"] == 1
    # solo il 10/12 (filtro del periodo): niente CLV
    only = S.table_b(db, date_from=D1, date_to=D1)
    assert only["total"] == 6 and only["clv_from"] is None


# --- Tabella A ------------------------------------------------------------------------------------------------------


def _e(outcome, key, quota, units=None, clv=None, prob=None):
    return SimpleNamespace(outcome=outcome, market_key=key, quota=quota, profit_units=units, clv=clv, closing_prob=prob)


def test_table_a_sum_equals_closed_plays_of_thermometer():
    entries = [
        _e("won", "ONE_X", 1.40, 0.40, 0.02, 0.73),
        _e("lost", "ONE_X", 1.42, -1.0, -0.05, 0.70),
        _e("won", "UNDER_PT_1_5", 1.30, 0.30, None, None),
        _e("won", "HOME", 2.10, 1.10, 0.04, 0.50),
        _e("void", "HOME", 2.00, 0.0),
        _e("pending", "DRAW", 3.20),
    ]
    a = S.table_a(entries)
    settled = sum(1 for e in entries if e.outcome in ("won", "lost"))
    assert a["total"] == settled == 4
    rows = {(r["group"], r["band"]): r for r in a["rows"]}
    dc = rows[("doppie", "lt145")]
    assert dc["n"] == 2 and dc["won"] == 1 and dc["roi"] == pytest.approx(-0.30) and dc["clv"] == pytest.approx(-0.015)
    assert dc["expected"] == pytest.approx(1.43) and dc["small"] and dc["ci_low"] < dc["roi"] < dc["ci_high"]
    assert rows[("pt", "lt145")]["n"] == 1 and rows[("secchi", "200p")]["group_label"] == "1 e 2 secchi"
    assert [r["group"] for r in a["rows"]] == ["secchi", "doppie", "pt"]  # ordine dei gruppi del documento


# --- dati da verificare ---------------------------------------------------------------------------------------------


def test_data_check_reasons(monkeypatch):
    row = {
        "country": "Nowhere", "league": "Liga Fantasma",
        "reliability": {"level": "red", "red": ["Dati della squadra"], "yellow": ["2ª lettura mancante (prevista 17:15)"]},
        "penalties": {"home": -3, "away": None},
    }
    out = S.data_check(row)
    assert out == {"flag": True, "reasons": [S.REASON_NO_FORMAT, S.REASON_SECOND_READ, S.REASON_PENALTY]}
    # Serie A ha la riga controllata; l'affidabilita' rossa non conta
    ok = S.data_check({"country": "Italy", "league": "Serie A", "reliability": {"level": "red", "red": ["x"], "yellow": []}})
    assert ok == {"flag": False, "reasons": []}
    # gara fuori dalla Tabella: paese e campionato della partita
    assert S.data_check(None, "Nowhere", "X")["reasons"] == [S.REASON_NO_FORMAT]
    # riga ancora da controllare: dal 19/12 la tabella e' tutta verificata, la si finge non controllata
    from dataclasses import replace

    real = S.format_of
    monkeypatch.setattr(S, "format_of", lambda c, lg: replace(real(c, lg), verificato=False) if real(c, lg) else None)
    assert S.data_check(None, "Bulgaria", "First League") == {"flag": True, "reasons": [S.REASON_ROW_TO_CHECK]}


def test_formats_after_cf_check_18dic():
    """Risposte del CF del 18/12 sera: 88 righe, 9 da controllare, 7 corrette o compilate, note di Colombia ed Ecuador."""
    from app.services.analyst.formats import DA_CONTROLLARE, all_formats, format_of

    rows = all_formats()
    assert len(rows) == 143  # 55 righe in piu' dal 30/12/2026
    left = {(r["country"], r["league"]) for r in rows if not r["verificato"]}
    assert left == set(DA_CONTROLLARE) and len(left) == 3  # 9 il 18/12 sera, 0 dal 19/12, 3 delle 55 nuove
    be = format_of("Belgium", "Jupiler Pro League")
    assert (be.squadre, be.giornate, be.tagli, be.dimezzati) == (18, 34, (), False)
    assert be.zone == ((1, 1, "titolo"), (17, 18, "retrocessione")) and be.verificato
    l3 = format_of("France", "Ligue 3")
    assert (3, 6, "playoff") in l3.zone and (16, 18, "retrocessione") in l3.zone and l3.note is None
    rs = format_of("Serbia", "Super Liga")
    assert (rs.squadre, rs.giornate, rs.tagli) == (14, 26, (6,)) and (11, 14, "retrocessione") in rs.zone
    uy = format_of("Uruguay", "Primera División")
    assert uy.squadre == 16 and uy.giornate is None  # Intermedio 7 e Clausura 15 sulla stessa riga: dal calendario
    assert (format_of("Argentina", "Liga Profesional Argentina").giornate, format_of("Argentina", "Primera Nacional").giornate) == (16, 34)
    mls = format_of("USA", "Major League Soccer")
    assert (mls.squadre, mls.giornate, mls.gironi) == (30, 14, 2) and "sprint" in mls.note
    assert format_of("Ecuador", "Liga Pro").note is None and format_of("Ecuador", "Liga Pro").punti_fase == "interi"
    assert "non confermato" in format_of("Colombia", "Primera A").note and format_of("Colombia", "Primera A").verificato
    assert format_of("Kosovo", "Superliga").verificato and format_of("Bolivia", "Primera División").verificato is True


# --- chiusura di tutte le gare --------------------------------------------------------------------------------------


class FakeApi:
    def __init__(self):
        self.calls = []

    def get_fixture_odds_by_fixture(self, fid):
        self.calls.append(fid)
        return [{"fixture": {"id": fid}}]


def test_close_read_for_every_diario_game(db, monkeypatch):
    import app.services.analyst.odds_reads as OR

    add_fx(db, 7, D2, 107, HOME=(2.0, 1.8))
    db.commit()
    seen = {}

    def due(db_, now, *, kind, before):
        seen.update(kind=kind, before=before)
        return [(db_.get(CecchinoTodayFixture, 7), NOW + timedelta(minutes=58))]

    monkeypatch.setattr(OR, "due_reads", due)
    monkeypatch.setattr(OR, "book_quotes", lambda items, *a: {"HOME": 2.05, "DRAW": 3.3, "AWAY": 3.6})
    api = FakeApi()
    out = OR.run_close_read(db, api, NOW)
    assert seen == {"kind": "close", "before": timedelta(minutes=60)} and api.calls == [107] and out["ok"] == 1
    r = db.query(AnalystOddsRead).filter_by(today_fixture_id=7, kind="close").one()
    assert r.status == "ok" and r.markets_json["HOME"] == 2.05 and r.bookmaker_id == 8


def test_nightly_schedule(db):
    archive(db)
    # archivio vuoto: si costruisce subito, anche di giorno
    assert S.run_nightly(db, now=datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)) is not None
    # gia' fatto oggi: niente; il giorno dopo alle 4:30 niente (le gare del giorno prima sono «finite» solo dalle 6);
    # dalle 7 (ora italiana, 6 UTC d'inverno): si'
    assert S.run_nightly(db, now=datetime(2026, 12, 18, 20, 0, tzinfo=timezone.utc)) is None
    assert S.run_nightly(db, now=datetime(2026, 12, 19, 3, 30, tzinfo=timezone.utc)) is None
    assert S.run_nightly(db, now=datetime(2026, 12, 19, 5, 59, tzinfo=timezone.utc)) is None
    assert S.run_nightly(db, now=datetime(2026, 12, 19, 6, 0, tzinfo=timezone.utc)) is not None


# --- rotte: salvataggio con storico e dati da verificare, formati in GET --------------------------------------------


def test_routes_save_storico_and_data_check_and_formats(db, monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.access_control import enforce_api_access
    from app.core.database import get_db
    from app.core.user_auth import KIND_USER, Principal
    from app.main import app
    from app.routes import analyst_journal as routes
    from app.routes.analyst_journal import journal_principal

    analyst = AppUser(id=2, email="cri@x.it", first_name="Cristian", last_name="Prova", role="user", password_hash="x",
                      must_change_password=False, is_active=True)
    db.add(analyst)
    db.add(
        CecchinoTodayFixture(
            id=50, scan_date=date.today(), provider_source="api_football", provider_fixture_id=500, local_fixture_id=500,
            eligibility_status="eligible", home_team_name="A", away_team_name="B", country_name="Nowhere", league_name="Liga Fantasma",
            kickoff=datetime.now(timezone.utc) + timedelta(hours=4), kpi_panel_json=_kpi(UNDER_3_5=(1.62, 1.38)),
        )
    )
    db.commit()
    row = {"country": "Nowhere", "league": "Liga Fantasma", "reliability": {"level": "yellow", "red": [], "yellow": []}, "penalties": None,
           "quotes": [], "match_type": "Equilibrio"}
    sign = {"key": "UNDER_3_5", "label": "Under 3.5", "state": "playable", "value": 0.1739, "reasons": [], "q": 1.62}
    smap = {"cells": {("UNDER_3_5", "15p"): S.storico_cell(356, 14.24, 500.0)}, "computed_at": "2026-12-18T03:00:00+00:00"}
    monkeypatch.setattr(routes, "_sign_context", lambda *a, **k: (row, dict(sign), []))
    monkeypatch.setattr(routes, "row_for", lambda *a, **k: row)
    monkeypatch.setattr(routes, "_entry_check", lambda *a, **k: {"warnings": []})
    monkeypatch.setattr(routes, "news_for_save", lambda *a, **k: {"answer": "no"})
    monkeypatch.setattr(routes, "news_quota_now", lambda *a, **k: {"quota": 1.6, "source": "bet365", "at": "2026-12-20T10:00:00+00:00"})
    monkeypatch.setattr(routes, "league_admitted", lambda *a, **k: True)
    monkeypatch.setattr(routes, "storico_map", lambda db_: smap)
    app.dependency_overrides[enforce_api_access] = lambda: None
    app.dependency_overrides[journal_principal] = lambda: Principal(kind=KIND_USER, is_admin=False, user=analyst)
    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app)
        base = "/api/analyst-journal"
        info = client.get(f"{base}/fixture/50").json()
        assert info["data_verify"] == {"flag": True, "reasons": [S.REASON_NO_FORMAT]}
        body = {"today_fixture_id": 50, "market_key": "UNDER_3_5", "quota": 1.62, "bookmaker": "Bet365",
                "risk_note": "gol presto di una delle due squadre", "news": {"answer": "no"}, "data_checked": True}
        res = client.post(f"{base}/entries", json=body)
        assert res.status_code == 200, res.text
        entry = res.json()["entry"]
        assert entry["data_check"] == {"flag": True, "reasons": [S.REASON_NO_FORMAT], "confirmed": True}
        st = entry["storico"]
        assert st["scarto"] == 0.1739 and st["band"] == "15p" and st["n"] == 356 and st["version"] == S.VERSION
        # salvato una volta: un nuovo storico notturno non lo cambia
        smap["cells"][("UNDER_3_5", "15p")] = S.storico_cell(900, -50.0, 900.0)
        db.expire_all()
        assert db.get(AnalystEntry, entry["id"]).storico_json["n"] == 356
        fm = client.get(f"{base}/formats").json()
        assert fm["total"] >= 80 and fm["to_check"] == 3 and {"country", "league", "verificato"} <= set(fm["formats"][0])
    finally:
        app.dependency_overrides.clear()
