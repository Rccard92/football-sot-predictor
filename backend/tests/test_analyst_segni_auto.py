"""Progressioni Segni automatiche (Giovanni e amministratore, 20/12/2026).

Collaudo: la X e la X PT entrano da sole e la progressione nasce sulla cassa unica dell'analista (dal 20/12/2026 entrambe
a soldi veri; senza progressione normale aperta restano sulla carta, «nessuna cassa aperta»); mai nella
progressione del mese; sotto la quota minima e a controllo non passato restano sulla carta con il motivo; la sesta X
di Cristian entra solo con il motivo; anteprima uguale al salvataggio senza scrivere; X PT nella progressione del
mese dopo il 17/12 segnate «fuori regola», quelle di prima no; rotte di apertura e aggiunta a mano chiuse.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.analyst_journal import AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystSetting
from app.models.analyst_progression import AnalystProgression, AnalystProgressionEntry, AnalystProgressionLog, AnalystProgressionMonth
from app.models.analyst_progression import AnalystCapitalMove  # 30/12/2026
from app.models.analyst_segni import AnalystPaperBank  # 30/12/2026
from app.models.analyst_segni import AnalystSegniEntry, AnalystSegniLog, AnalystSegniProgression
from app.models.app_user import AppUser
from app.services.analyst import day_limits
from app.services.analyst import progression as calc
from app.services.analyst import progression_db as pdb
from app.services.analyst import segni as S
from app.services.analyst import segni_auto as A
from app.services.analyst import segni_db as sdb

NOW = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)
TABLES = (
    AppUser, AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystSetting, AnalystProgression, AnalystProgressionEntry,
    AnalystProgressionMonth, AnalystProgressionLog, AnalystSegniProgression, AnalystSegniEntry, AnalystSegniLog, AnalystPaperBank, AnalystCapitalMove,
)


@pytest.fixture(autouse=True)
def _segni_a_soldi_veri(monkeypatch):
    """Dal 30/12/2026 le Segni nascono in prova (test_analyst_word_unico.py): qui si provano le regole a soldi veri."""
    for kind in S.KINDS.values():
        monkeypatch.setitem(kind, "start_mode", S.MODE_REAL)


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for m in TABLES:
        m.__table__.create(engine)
    s = sessionmaker(bind=engine, expire_on_commit=False)()
    s.add_all([
        AppUser(id=1, email="admin@x.it", first_name="Ada", last_name="Admin", role="admin", password_hash="x", must_change_password=False, is_active=True),
        AppUser(id=2, email="cri@x.it", first_name="Cristian", last_name="Prova", role="user", tabs_json=["diario-analisi"], password_hash="x", must_change_password=False, is_active=True),
    ])
    s.commit()
    yield s
    s.close()


_ids = iter(range(1, 100_000))


def entry(db, *, market="DRAW", quota=3.10, kickoff=NOW + timedelta(hours=8), **kw):
    gid = next(_ids)
    e = AnalystEntry(
        id=gid, user_id=2, match_date=calc.rome_day(kickoff), kickoff=kickoff, league_name="Serie B", country_name="Italy",
        home_team=f"Casa {gid}", away_team="Ospite", source="tabella", market_key=market,
        market_label={"DRAW": "X", "DRAW_PT": "X PT"}.get(market, market), quota=quota, bookmaker="Bet365", outcome="pending",
        is_exception=False, answers_json={}, provider_fixture_id=900_000 + gid, **kw,
    )
    db.add(e)
    db.commit()
    return e


def progs(db):
    return {p.kind: p for p in db.execute(select(AnalystSegniProgression)).scalars()}


def cassa(db, bank="1000"):
    """La progressione normale dell'analista: dal 20/12/2026 e' la cassa delle Segni."""
    return pdb.open_progression(db, 2, bank, 2, 1, NOW - timedelta(days=1))


def test_no_bank_stays_on_paper(db):
    out = A.place(db, entry(db), NOW)
    assert out["dest"] == "carta" and out["reason"] == "nessuna cassa aperta" and progs(db) == {}


def test_first_x_opens_real_progression_with_1000(db):
    cassa(db)
    e = entry(db)
    out = A.place(db, e, NOW)
    p = progs(db)[S.KIND_X]
    assert (out["dest"], out["stake"], out["mode"], out["opened"]) == ("segni", "4.00", S.MODE_REAL, True)
    assert str(p.initial_bank) in ("1000", "1000.00") and p.opened_by is None and p.mode == S.MODE_REAL
    db.expire_all()
    e = db.get(AnalystEntry, e.id)
    assert e.stake == 4.0 and e.segni_json["dest"] == "segni"
    log = db.execute(select(AnalystSegniLog).where(AnalystSegniLog.action == "attivata")).scalars().one()
    assert "aperta da sola" in log.detail and "1.000,00" in log.detail
    # la seconda X va nella stessa progressione, senza aprirne un\'altra
    assert A.place(db, entry(db, quota=3.4), NOW)["opened"] is False
    assert db.execute(select(func.count(AnalystSegniProgression.id))).scalar() == 1


def test_first_xpt_opens_real_progression(db):
    cassa(db)
    e = entry(db, market="DRAW_PT", quota=2.10)
    out = A.place(db, e, NOW)
    assert out["dest"] == "segni" and out["mode"] == S.MODE_REAL and progs(db)[S.KIND_XPT].mode == S.MODE_REAL
    assert db.get(AnalystEntry, e.id).stake == 4.0  # dal 20/12/2026 la X PT e' a soldi veri


def test_under_minimum_stays_on_paper_without_opening(db):
    cassa(db)
    x = A.place(db, entry(db, quota=2.95), NOW)
    xpt = A.place(db, entry(db, market="DRAW_PT", quota=2.00), NOW)
    assert x["dest"] == xpt["dest"] == "carta"
    assert x["reason"].startswith(A.UNDER_MIN) and xpt["reason"].startswith(A.UNDER_MIN)
    assert progs(db) == {}
    assert A.place(db, entry(db, market="DRAW_PT", quota=2.01), NOW)["dest"] == "segni"


def test_failed_check_goes_to_paper_with_reason(db):
    cassa(db)
    A.place(db, entry(db), NOW)
    px = progs(db)[S.KIND_X]
    sdb.set_pause(db, px, "pause", 1, NOW)
    out = A.place(db, entry(db), NOW)
    assert out["dest"] == "carta" and "pausa" in out["reason"]
    started = A.place(db, entry(db, kickoff=NOW - timedelta(minutes=3)), NOW)
    assert started["dest"] == "carta" and started["reason"] == A.STARTED_REASON


def test_never_in_month_progression(db):
    prog = pdb.open_progression(db, 2, "1000", 2, 1, NOW - timedelta(days=1))
    for market, q in (("DRAW", 3.2), ("DRAW_PT", 2.3)):
        e = entry(db, market=market, quota=q)
        assert pdb.preconditions(db, prog, e) == A.NOT_IN_MONTH
        with pytest.raises(pdb.ProgressionError):
            pdb.add_entry(db, prog, e, 2, NOW)
    other = entry(db, market="HOME", quota=1.8)
    assert pdb.preconditions(db, prog, other) is None
    x = entry(db, market="DRAW_PT", quota=2.4)
    assert pdb.combo_preconditions(db, prog, [other, x]) == A.NOT_IN_MONTH


def test_sixth_x_of_cristian_only_with_reason(db):
    cassa(db)
    day_limits.save(db, 2, 5, 1)
    db.commit()
    ko = NOW + timedelta(hours=9)
    for i in range(5):
        assert A.place(db, entry(db, kickoff=ko + timedelta(minutes=i)), NOW)["dest"] == "segni"
    sixth = A.place(db, entry(db, kickoff=ko + timedelta(minutes=30)), NOW)
    assert sixth["dest"] == "carta" and sixth["needs_cap_reason"]
    ok = A.place(db, entry(db, kickoff=ko + timedelta(minutes=40)), NOW, cap_reason="gara da non perdere")
    assert ok["dest"] == "segni" and ok["is_exception"] and "gara da non perdere" in ok["exception_reason"]
    # dal 20/12/2026 anche la X PT e' a soldi veri: conta nel tetto
    xpt = A.place(db, entry(db, market="DRAW_PT", quota=2.2, kickoff=ko + timedelta(minutes=50)), NOW)
    assert xpt["dest"] == "carta" and xpt["needs_cap_reason"]


def test_preview_same_decision_without_writing(db):
    cassa(db)
    fields = {"today_fixture_id": 7, "provider_fixture_id": 77, "match_date": calc.rome_day(NOW + timedelta(hours=5)),
              "kickoff": NOW + timedelta(hours=5), "league_name": "Serie B", "country_name": "Italy", "home_team": "A", "away_team": "B"}
    pv = A.preview(db, user_id=2, fields=fields, market_key="DRAW", quota=3.2, exception=False, exception_reason=None, cap_reason=None, now=NOW)
    assert (pv["dest"], pv["stake"], pv["opened"]) == ("segni", "4.00", True)
    low = A.preview(db, user_id=2, fields=fields, market_key="DRAW_PT", quota=1.9, exception=False, exception_reason=None, cap_reason=None, now=NOW)
    assert low["dest"] == "carta" and low["reason"].startswith(A.UNDER_MIN)
    assert A.preview(db, user_id=2, fields=fields, market_key="HOME", quota=1.9, exception=False, exception_reason=None, cap_reason=None, now=NOW) is None
    assert progs(db) == {} and db.execute(select(func.count(AnalystEntry.id))).scalar() == 0
    # l'anteprima non apre ne' scrive: progressione normale sola


def test_out_of_rule_only_after_17_dec(db):
    prog = pdb.open_progression(db, 2, "1000", 2, 1, datetime(2026, 12, 1, tzinfo=timezone.utc))
    before, after = entry(db, market="DRAW_PT", quota=2.3), entry(db, market="DRAW_PT", quota=2.5)
    for e, at in ((before, A.RULE_FROM - timedelta(days=6)), (after, A.RULE_FROM + timedelta(days=1))):
        db.add(AnalystProgressionEntry(
            progression_id=prog.id, entry_id=e.id, active_key=e.id, day=calc.rome_day(e.kickoff), kickoff=e.kickoff,
            quota=e.quota, pct=2, bank_morning=1000, stake=7.15, added_at=at,
        ))
    db.commit()
    assert not A.out_of_rule(before, A.RULE_FROM - timedelta(days=6)) and A.out_of_rule(after, A.RULE_FROM + timedelta(days=1))
    rows = A.out_of_rule_rows(db, [before, after])
    assert [r["entry_id"] for r in rows] == [after.id] and rows[0]["note"] == A.OUT_OF_RULE and rows[0]["stake"] == "7.15"


def test_entry_fields_in_paper_removed(db):
    cassa(db)
    inside, low = entry(db), entry(db, quota=2.5)
    A.place(db, inside, NOW)
    A.place(db, low, NOW)
    gone = entry(db, quota=3.3)
    A.place(db, gone, NOW)
    sdb.remove_entry(db, progs(db)[S.KIND_X], gone.id, "quota crollata", 2, NOW)
    db.expire_all()
    es = [db.get(AnalystEntry, i) for i in (inside.id, low.id, gone.id)]
    f = sdb.entry_fields(db, es, NOW)
    assert f[inside.id]["state"] == "in" and f[low.id]["state"] == "carta" and f[low.id]["reason"].startswith(A.UNDER_MIN)
    assert f[gone.id]["state"] == "tolta" and f[gone.id]["reason"] == "quota crollata"


def test_routes_open_and_manual_add_closed_preview_open(db, monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.access_control import enforce_api_access
    from app.core.database import get_db
    from app.core.user_auth import KIND_USER, Principal
    from app.main import app
    from app.models.cecchino_today_fixture import CecchinoTodayFixture
    from app.routes import analyst_segni as routes
    from app.routes.analyst_journal import journal_principal

    monkeypatch.setattr(routes, "settle_entries", lambda *a, **k: 0)
    monkeypatch.setattr(routes, "refresh_before_stake", lambda *a, **k: None)
    real_get = db.get
    fx = CecchinoTodayFixture(
        id=5, scan_date=NOW.date(), provider_source="api_football", provider_fixture_id=555, eligibility_status="eligible",
        home_team_name="A", away_team_name="B", country_name="Italy", league_name="Serie B", kickoff=datetime.now(timezone.utc) + timedelta(hours=5),
    )
    monkeypatch.setattr(db, "get", lambda model, key, *a, **k: fx if model is CecchinoTodayFixture else real_get(model, key, *a, **k))
    analyst = db.get(AppUser, 2)
    app.dependency_overrides[enforce_api_access] = lambda: None
    app.dependency_overrides[journal_principal] = lambda: Principal(kind=KIND_USER, is_admin=False, user=analyst)
    app.dependency_overrides[get_db] = lambda: db
    cassa(db)
    try:
        client = TestClient(app)
        base = "/api/analyst-journal"
        e = entry(db, kickoff=datetime.now(timezone.utc) + timedelta(hours=5))
        assert client.post(f"{base}/segni/X/entries", json={"entry_id": e.id}).status_code == 410
        pv = client.get(f"{base}/segni/preview", params={"today_fixture_id": 5, "market_key": "DRAW", "quota": 3.3}).json()["segni"]
        assert pv["dest"] == "segni" and pv["stake"] == "4.00"
        assert client.get(f"{base}/segni/preview", params={"today_fixture_id": 5, "market_key": "HOME", "quota": 1.5}).json()["segni"] is None
        app.dependency_overrides[journal_principal] = lambda: Principal(kind=KIND_USER, is_admin=True, user=db.get(AppUser, 1))
        assert client.post(f"{base}/segni/open", json={"user_id": 2, "kind": "X", "initial_bank": 1000}).status_code == 410
        assert progs(db) == {}
    finally:
        app.dependency_overrides.clear()
