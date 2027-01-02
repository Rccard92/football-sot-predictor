"""Cassa in tempo reale e schedine (richiesta di Giovanni e risposte del 12/12/2026).

Cassa disponibile, «se vincono tutte», blocco dello stop sul caso peggiore, controllo condiviso ogni 2 minuti, schedine
da 2 gare (esito, gamba nulla, stessa partita anche da singola, ricontrollo del mattino) e le loro rotte.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models.analyst_journal import AnalystEntry
from app.models.analyst_progression import AnalystProgressionEntry, AnalystProgressionLog
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.services.analyst import live_settle as ls
from app.services.analyst import progression as calc
from app.services.analyst import progression_combo as combo
from app.services.analyst import progression_db as pdb
from app.services.analyst import progression_refresh as pr
from tests.test_analyst_live_settle import NOW, FakeClient, _ids, add_entry, db, goal, item, no_cap  # noqa: F401

D = Decimal
MORNING = NOW - timedelta(hours=5)


def opened(db, pct=2, bank="1000.00"):
    return pdb.open_progression(db, 2, bank, pct, 1, NOW - timedelta(days=1))


def diary(db, *, home="Casa", market="OVER_PT_0_5", kickoff=NOW - timedelta(minutes=30), quota=1.40, fid=None, outcome="pending"):
    """Giocata del Diario non ancora in progressione (senza fid: ogni giocata e' una partita diversa)."""
    eid = next(_ids)
    fid = fid or 50_000 + eid
    e = AnalystEntry(
        id=eid, user_id=2, match_date=calc.rome_day(kickoff), kickoff=kickoff, league_name="Serie A",
        country_name="Italy", home_team=home, away_team="Ospite", source="today", market_key=market, market_label=market,
        quota=quota, outcome=outcome, provider_fixture_id=fid, is_exception=False, answers_json={},
    )
    db.add(e)
    db.commit()
    return e


def two(db, **kw):
    return diary(db, home="Roma", fid=1001, quota=1.36, **kw), diary(db, home="Lazio", fid=1002, quota=1.40, **kw)


def rows(db):
    return list(db.execute(select(AnalystProgressionEntry).order_by(AnalystProgressionEntry.id)).scalars())


# --- cassa in tempo reale -------------------------------------------------------------------------------------


def test_stake_leaves_the_bank_at_purchase_and_next_one_is_smaller(db):
    prog = opened(db)
    first = pdb.add_entry(db, prog, diary(db, home="A"), 2, MORNING)
    assert first["reference_bank"] == "1000.00" and first["stake"] == "18.86" and first["bank_after_stake"] == "981.14"
    chk = pdb.check_entry(db, prog, diary(db, home="B"), MORNING)
    assert chk["reference_bank"] == "981.14" and chk["stake"] == "18.50"
    s = pdb.detail(db, prog, MORNING)["progression"]
    assert (s["bank_now"], s["bank_available"], s["exposure"]) == ("1000.00", "981.14", "18.86")
    assert s["bank_if_all_won"] == "1007.54"  # 981,14 + 18,86 x 1,40
    assert s["stop_worst_blocked"] is False
    row = pdb.detail(db, prog, MORNING)["rows"][0]
    assert row["added_at"].startswith("2026-12-06T09:00") and row["quota"] == "1.40" and row["kind"] == "singola"


def test_saved_stakes_are_never_recalculated_and_calo_stays_on_closed_bank(db):
    prog = opened(db)
    plays = [diary(db, home=h) for h in ("A", "B", "C")]
    for e in plays:
        pdb.add_entry(db, prog, e, 2, MORNING)
    saved = [pe.stake for pe in rows(db)]
    assert saved == [D("18.86"), D("18.50"), D("18.15")]
    s = pdb.detail(db, prog, MORNING)["progression"]
    assert s["calo_pct"] == "0.00" and s["stake_coef_calo"] == "1.00"  # 55,51 in gioco non sono un calo
    plays[0].outcome = "lost"
    db.commit()
    pdb.settle_rows(db, prog, NOW)
    assert [pe.stake for pe in rows(db)] == saved
    assert pdb.detail(db, prog, NOW)["progression"]["bank_available"] == "944.49"


def _raw_rules(db, **kw):
    """Regole scritte direttamente (senza i limiti dell'amministratore), per isolare un controllo nei test."""
    from app.models.analyst_journal import AnalystSetting

    row = db.get(AnalystSetting, calc.RULES_KEY)
    value = {**pdb.load_rules(db), **kw}
    if row is None:
        db.add(AnalystSetting(key=calc.RULES_KEY, value_json=value, updated_by=None))
    else:
        row.value_json = value
    db.commit()


def test_stop_is_checked_on_worst_case_and_unlocks(db):
    prog = opened(db)
    _raw_rules(db, exposure_cap_pct="100", day_cap_pct="100")  # fuori dal 10-20% dell'amministratore: solo nel test
    big = diary(db, home="A")
    pdb.add_entry(db, prog, big, 2, MORNING)
    pe = rows(db)[0]
    pe.stake = D("190.00")  # in gioco 190: restano 810, lo stop e' a 800
    db.commit()
    nxt = diary(db, home="B")
    chk = pdb.check_entry(db, prog, nxt, MORNING)  # 810 x 2% x 0,943 = 15,27 -> 794,73
    stop = {c["key"]: c for c in chk["checks"]}["stop"]
    assert not chk["ok"] and not stop["ok"] and "794,73" in stop["reason"] and "Si sblocca" in stop["reason"]
    assert pdb.detail(db, prog, MORNING)["progression"]["stop_worst_blocked"] is True
    with pytest.raises(pdb.ProgressionError):
        pdb.add_entry(db, prog, nxt, 2, MORNING)
    assert prog.status == "attiva"  # non e' lo stop del mese
    big.outcome = "won"
    db.commit()
    pdb.settle_rows(db, prog, MORNING)
    assert pdb.check_entry(db, prog, nxt, MORNING)["ok"]


# --- controllo condiviso ----------------------------------------------------------------------------------------


def test_one_check_every_two_minutes_for_everybody(db, no_cap):
    prog = opened(db)
    add_entry(db, prog)
    client = FakeClient([item("1H", 20, (0, 0))])
    first = pr.refresh(db, NOW, client=client)
    assert first["checked"] and first["in_play"] == 1 and first["last_check"] == NOW.isoformat()
    again = pr.refresh(db, NOW + timedelta(seconds=90), client=client)
    assert not again["checked"] and again["reason"] == "controllato da poco" and again["last_check"] == NOW.isoformat()
    # «Aggiorna ora» puo' anticipare, ma mai sotto il minuto
    assert not pr.refresh(db, NOW + timedelta(seconds=30), manual=True, client=client)["checked"]
    assert pr.refresh(db, NOW + timedelta(seconds=90), manual=True, client=client)["checked"]
    assert len(client.calls) == 2


def test_no_calls_when_nothing_can_be_decided(db, no_cap):
    prog = opened(db)
    client = FakeClient([])
    assert pr.refresh(db, NOW, client=client)["reason"] == "nessuna partita da controllare adesso"
    add_entry(db, prog, market="HOME")  # 1X2: si decide solo a fine partita
    assert not pr.refresh(db, NOW, client=client)["checked"]
    assert client.calls == [] and pr.last_check(db) is None


def test_cron_keeps_its_reserve_and_errors_do_not_break(db, monkeypatch):
    prog = opened(db)
    add_entry(db, prog)
    monkeypatch.setattr(ls, "calls_today", lambda db, now: 300)  # 400 - 100 del cron
    client = FakeClient([item("1H", 20, (0, 0))])
    out = pr.refresh(db, NOW, client=client)
    assert not out["checked"] and "tetto di chiamate" in out["reason"] and client.calls == []

    class Broken:
        def get_fixtures_by_ids(self, ids):
            raise RuntimeError("giu'")

    monkeypatch.setattr(ls, "calls_today", lambda db, now: 0)
    out = pr.refresh(db, NOW + timedelta(minutes=5), client=Broken())
    assert out["settled"] == 0 and out["in_play"] == 1


# --- schedine ---------------------------------------------------------------------------------------------------


def test_combo_pure_results():
    legs = lambda a, b: [(D("1.36"), a), (D("1.40"), b)]  # noqa: E731
    assert calc.combo_quota(["1.36", "1.40"]) == D("1.90")
    assert calc.combo_result("10", "1.90", legs("won", None)) == (None, None)
    assert calc.combo_result("10", "1.90", legs(None, "lost")) == ("lost", D("-10.00"))
    assert calc.combo_result("10", "1.90", legs("won", "won")) == ("won", D("9.00"))
    assert calc.combo_result("10", "1.90", legs("void", "void"))[0] == "void"
    outcome, profit = calc.combo_result("10", "1.904", legs("void", "won"))  # la nulla vale 1: resta 1,40
    assert outcome == "won" and profit == D("4.00")


def test_combo_uses_total_quota_and_same_formula(db):
    prog = opened(db)
    a, b = two(db)
    chk = pdb.check_combo(db, prog, [b.id, a.id], None, MORNING)
    assert chk["ok"], chk["checks"]
    assert chk["quota"] == "1.90" and chk["stake"] == str(calc.quota_stake("1000", 2, "1.90")) == "13.33"
    out = pdb.add_combo(db, prog, [a.id, b.id], "1,88", 2, MORNING)
    pe = rows(db)[0]
    assert out["row_id"] == pe.id and pe.quota == D("1.88") and combo.is_combo(pe) and pe.active_key is None
    assert pe.stake == calc.quota_stake("1000", 2, "1.88")
    row = pdb.detail(db, prog, MORNING)["rows"][0]
    assert row["kind"] == "doppia" and len(row["legs"]) == 2 and "Roma" in row["title"] and "Lazio" in row["title"]
    text = db.execute(select(AnalystProgressionLog.detail).order_by(AnalystProgressionLog.id.desc())).scalars().first()
    assert "doppia" in text and "1,88" in text


def test_combo_refusals(db):
    prog = opened(db)
    a, b = two(db)
    c = diary(db, home="Napoli", fid=1003)
    for ids, quota in (([a.id], None), ([a.id, a.id], None), ([a.id, b.id, c.id], None), ([a.id, b.id], "3.00"), ([a.id, b.id], "x")):
        with pytest.raises(pdb.ProgressionError):
            pdb.add_combo(db, prog, ids, quota, 2, MORNING)
    same = diary(db, home="Roma", market="OVER_2_5", fid=1001)
    assert not pdb.check_combo(db, prog, [a.id, same.id], None, MORNING)["ok"]  # stessa partita
    assert not pdb.check_combo(db, prog, [a.id, b.id], None, NOW)["ok"]  # gare iniziate
    pdb.add_combo(db, prog, [a.id, b.id], None, 2, MORNING)
    assert pdb.check_combo(db, prog, [a.id, b.id], None, MORNING)["blocked"]  # gia' in progressione
    other = {x["key"]: x for x in pdb.check_combo(db, prog, [a.id, c.id], None, MORNING)["checks"]}
    assert not other["one_combo"]["ok"]
    assert len(rows(db)) == 1


def test_same_match_can_be_single_and_leg(db):
    prog = opened(db)
    a, b = two(db)
    pdb.add_entry(db, prog, a, 2, MORNING)
    pdb.add_combo(db, prog, [a.id, b.id], None, 2, MORNING)
    assert pdb.check_entry(db, prog, b, MORNING)["ok"]  # la gamba della schedina entra anche da singola
    state = pdb.entry_fields(db, [a, b], MORNING)
    assert len(state[a.id]["combos"]) == 1 and "Lazio" in state[a.id]["combos"][0]["with"]
    assert state[a.id]["can_combo"] is False


def test_combo_lost_at_first_lost_leg_and_single_still_open(db, no_cap):
    prog = opened(db)
    a, b = two(db)
    pdb.add_entry(db, prog, b, 2, MORNING)
    pdb.add_combo(db, prog, [a.id, b.id], None, 2, MORNING)
    client = FakeClient([item("HT", 45, (0, 0), ht=(0, 0), fid=1001), item("1H", 20, (0, 0), fid=1002)])
    ls.run_live_settle(db, client, NOW)
    single, schedina = rows(db)
    assert schedina.outcome == "lost" and schedina.profit == -schedina.stake
    assert single.profit is None
    assert pdb.detail(db, prog, NOW)["progression"]["exposure"] == f"{single.stake:.2f}"


def test_combo_won_at_last_leg_even_if_not_single(db, no_cap):
    prog = opened(db)
    a, b = two(db)
    pdb.add_combo(db, prog, [a.id, b.id], None, 2, MORNING)
    won = lambda fid: item("1H", 30, (1, 0), events=[goal(10)], fid=fid)  # noqa: E731
    ls.run_live_settle(db, FakeClient([won(1001), item("1H", 30, (0, 0), fid=1002)]), NOW)
    assert rows(db)[0].profit is None and db.get(AnalystEntry, a.id).outcome == "won"
    client = FakeClient([won(1002)])
    ls.run_live_settle(db, client, NOW + timedelta(minutes=10))
    pe = rows(db)[0]
    assert client.calls == [[1002]] and pe.outcome == "won" and pe.profit == D("12.00")  # 13,33 x 0,90 al centesimo


def test_combo_void_leg_counts_one(db):
    prog = opened(db)
    a, b = two(db)
    pdb.add_combo(db, prog, [a.id, b.id], "1.90", 2, MORNING)
    a.outcome = "void"
    db.commit()
    ls.settle_from_journal(db, NOW)
    pe = rows(db)[0]
    assert pe.profit is None
    assert pdb.detail(db, prog, NOW)["rows"][0]["paying_quota"] == "1.40"
    b.outcome = "won"
    db.commit()
    ls.settle_from_journal(db, NOW)
    db.refresh(pe)
    assert pe.outcome == "won" and pe.profit == D("5.33")  # resta la quota dell'altra gara: 13,33 x 0,40


def test_morning_check_reopens_a_combo_closed_by_mistake(db, no_cap):
    prog = opened(db)
    a, b = two(db)
    pdb.add_combo(db, prog, [a.id, b.id], None, 2, MORNING)
    ls.run_live_settle(db, FakeClient([item("HT", 45, (0, 0), ht=(0, 0), fid=1001), item("1H", 44, (0, 0), fid=1002)]), NOW)
    assert rows(db)[0].outcome == "lost"
    fx = CecchinoTodayFixture(
        id=7001, scan_date=NOW.date(), provider_source="api_football", provider_fixture_id=1001, eligibility_status="eligible",
        fixture_status="FT", score_fulltime_home=2, score_fulltime_away=0, score_halftime_home=1, score_halftime_away=0,
    )
    db.add(fx)
    db.flush()
    a.today_fixture_id = fx.id
    db.commit()
    assert ls.reconcile_live_settled(db, NOW + timedelta(hours=16))["corrected"] == 1
    pe = rows(db)[0]
    db.refresh(pe)
    assert pe.outcome is None and pe.profit is None and pe.settled_at is None


def test_remove_combo_before_kickoff_frees_the_stake(db):
    prog = opened(db)
    a, b = two(db)
    row_id = pdb.add_combo(db, prog, [a.id, b.id], None, 2, MORNING)["row_id"]
    with pytest.raises(pdb.ProgressionError):
        pdb.remove_entry(db, prog, None, "troppo tardi", 2, NOW, row_id=row_id)
    pdb.remove_entry(db, prog, None, "cambio idea", 2, MORNING, row_id=row_id)
    assert pdb.detail(db, prog, MORNING)["progression"]["bank_available"] == "1000.00"
    assert pdb.check_combo(db, prog, [a.id, b.id], None, MORNING)["ok"]  # si puo' rifare


def test_board_and_push_know_the_combo(db):
    from app.services.analyst import push_notify
    from app.services.analyst.progression_board import board

    prog = opened(db)
    a, b = two(db, kickoff=NOW + timedelta(hours=1))
    pdb.add_combo(db, prog, [a.id, b.id], None, 2, NOW)
    events = push_notify.collect(db, NOW)
    added = [e for e in events if e["kind"] == "added"]
    assert len(added) == 1 and "doppia" in added[0]["title"] and "Lazio" in added[0]["body"]
    items = board(db, 2, NOW)["upcoming"]
    assert len(items) == 1 and items[0]["kind"] == "doppia" and len(items[0]["legs"]) == 2 and "watch" in items[0]["legs"][0]


def test_combo_routes_and_delete_guard(db, monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.access_control import enforce_api_access
    from app.core.database import get_db
    from app.core.user_auth import KIND_EMERGENCY_ADMIN, KIND_USER, Principal
    from app.main import app
    from app.models.app_user import AppUser
    from app.routes import analyst_progression as routes
    from app.routes import analyst_progression_live as live_routes
    from app.routes.analyst_journal import _in_combo, journal_principal

    seen = []
    monkeypatch.setattr(routes.pdb, "check_combo", lambda db, prog, ids, quota, now, cap_reason=None: seen.append(ids) or {"ok": True})
    monkeypatch.setattr(routes, "refresh_before_stake", lambda db, now: None)
    monkeypatch.setattr(routes, "_refresh", lambda *a, **k: None)
    monkeypatch.setattr(live_routes, "refresh", lambda db, now, manual=False: {"manual": manual})
    prog = opened(db)
    a, b = two(db)
    pdb.add_combo(db, prog, [a.id, b.id], None, 2, MORNING)
    assert _in_combo(db, a.id) and _in_combo(db, b.id) and not _in_combo(db, 999_999)
    app.dependency_overrides[enforce_api_access] = lambda: None
    app.dependency_overrides[journal_principal] = lambda: Principal(kind=KIND_EMERGENCY_ADMIN, is_admin=True)
    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app)
        base = "/api/analyst-journal/progressions"
        assert client.post(f"{base}/refresh?manual=true").json() == {"manual": True}
        assert client.post(f"{base}/{prog.id}/combos/check", json={"entry_ids": [a.id, b.id]}).json() == {"ok": True}
        assert seen == [[a.id, b.id]]
        # 02/01/2027: l'amministratore crea e toglie le doppie dell'analista; un altro analista no
        c, d = diary(db, home="Napoli", fid=1003), diary(db, home="Como", fid=1004)
        monkeypatch.setattr(routes, "settle_entries", lambda *a, **k: None)
        monkeypatch.setattr(routes, "_now", lambda: MORNING)
        monkeypatch.setattr(routes.pdb, "_now", lambda: MORNING)
        options = client.get(f"{base}/{prog.id}/combo-options").json()["options"]
        assert {o["entry_id"] for o in options} == {c.id, d.id}
        app.dependency_overrides[journal_principal] = lambda: Principal(kind=KIND_USER, is_admin=False, user=db.get(AppUser, 1))
        assert client.post(f"{base}/{prog.id}/combos", json={"entry_ids": [c.id, d.id]}).status_code == 403
        app.dependency_overrides[journal_principal] = lambda: Principal(kind=KIND_EMERGENCY_ADMIN, is_admin=True)
        added = client.post(f"{base}/{prog.id}/combos", json={"entry_ids": [c.id, d.id], "bookmaker": "Snai"})
        assert added.status_code == 200, added.text
        row_id = added.json()["added"]["row_id"]
        assert db.get(AnalystProgressionEntry, row_id).bookmaker == "Snai"
        assert client.post(f"{base}/{prog.id}/combos/{row_id}/remove", json={"reason": "era una prova"}).json() == {"removed": True}
    finally:
        app.dependency_overrides.clear()
