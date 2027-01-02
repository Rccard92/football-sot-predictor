"""Word unico di Giovanni del 30/12/2026 e risposte dello stesso giorno: collaudo punto per punto.

1 segnali KPI; 2 formati e «fine campionato»; 3-4 scheda uguale al registro; 5 tetto del giorno solo come avviso;
6 sotto 1,45 la puntata di 1,45; 7 controlli di rilascio; 8 Segni in prova; 9 doppie; 10 fine mese e registro del
capitale; 11 percentuale al 2% e consiglio sul calo; 12 consigli del tool; 13 gare in comune.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.analyst_capitolato import AnalystEntryChange
from app.models.analyst_journal import AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystSetting
from app.models.analyst_progression import (
    PROG_STOP,
    AnalystCapitalMove,
    AnalystProgression,
    AnalystProgressionEntry,
    AnalystProgressionLog,
    AnalystProgressionMonth,
)
from app.models.analyst_segni import AnalystPaperBank, AnalystSegniEntry, AnalystSegniLog, AnalystSegniProgression
from app.models.app_user import AppUser
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.services.analyst import advice, capital, day_limits, news, release_check, report_30dic, word_unico_30dic
from app.services.analyst import paper_bank as pb
from app.services.analyst import progression as calc
from app.services.analyst import progression_db as pdb
from app.services.analyst import segni as S
from app.services.analyst import segni_auto as A
from app.services.analyst import segni_db as sdb
from app.services.analyst.formats import format_of
from app.services.analyst.motivation import below_half
from app.services.analyst.progression_db import ProgressionError

E = Decimal
NOW = datetime(2026, 12, 20, 13, 0, tzinfo=timezone.utc)
JAN = datetime(2027, 1, 1, 9, 0, tzinfo=timezone.utc)
TABLES = (
    AppUser, AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystEntryChange, AnalystSetting, AnalystProgression, AnalystProgressionEntry,
    AnalystProgressionMonth, AnalystProgressionLog, AnalystCapitalMove, AnalystSegniProgression, AnalystSegniEntry, AnalystSegniLog,
    AnalystPaperBank, CecchinoTodayFixture,
)


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(_type, _compiler, **_kw):  # noqa: ANN001
    return "JSON"


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for m in TABLES:
        m.__table__.create(engine)
    s = sessionmaker(bind=engine, expire_on_commit=False)()
    s.add_all([
        AppUser(id=1, email="g@x.it", first_name="Giovanni", last_name="Prova", role="user", tabs_json=["diario-analisi"], password_hash="x", must_change_password=False, is_active=True),
        AppUser(id=2, email="c@x.it", first_name="Cristian", last_name="Prova", role="user", tabs_json=["diario-analisi"], password_hash="x", must_change_password=False, is_active=True),
        AppUser(id=9, email="a@x.it", first_name="Ada", last_name="Admin", role="admin", password_hash="x", must_change_password=False, is_active=True),
    ])
    s.commit()
    advice._sure_cache.clear()
    yield s
    s.close()


_ids = iter(range(1, 100_000))


def entry(db, *, user=2, market="OVER_1_5", label=None, quota=1.90, kickoff=NOW + timedelta(hours=2), fid=None, **kw):
    gid = next(_ids)
    kw.setdefault("outcome", "pending")
    kw.setdefault("bookmaker", "Bet365")
    e = AnalystEntry(
        id=gid, user_id=user, match_date=calc.rome_day(kickoff), kickoff=kickoff, league_name="Premier League", country_name="Ghana",
        home_team=f"Casa {gid}", away_team="Ospite", source="tabella", market_key=market,
        market_label=label or {"DRAW": "X", "DRAW_PT": "X PT"}.get(market, market), quota=quota,
        is_exception=False, answers_json={}, provider_fixture_id=fid or 500_000 + gid, **kw,
    )
    db.add(e)
    db.commit()
    return e


def opened(db, bank="1000.00", user=2, now=NOW - timedelta(days=1)):
    return pdb.open_progression(db, user, bank, 2, 9, now)


def close(db, prog, e, outcome, at):
    e.outcome, e.settled_at = outcome, at
    db.commit()
    pdb.settle_rows(db, prog, at)
    db.commit()


def close_segni(db, e, outcome, at):
    e.outcome, e.settled_at = outcome, at
    db.commit()
    sdb.sync(db, None, at)
    db.commit()


def bank_now(db, prog, now=NOW):
    return pdb.summary(db, prog, now, pdb.load_rules(db), {})["bank_now"]


# --- 6: sotto 1,45 ------------------------------------------------------------------------------------------------


def test_under_145_same_stake_as_145():
    assert {calc.quota_stake("1000", 2, q) for q in ("1.20", "1.30", "1.40", "1.45")} == {E("18.86")}
    assert calc.quota_stake("1000", 2, "1.90") == E("13.33")


def test_examples_show_identical_amounts(db):
    prog = opened(db)
    ex = {x["quota"]: x["stake"] for x in pdb.summary(db, prog, NOW, pdb.load_rules(db), {})["next_stake_examples"]}
    assert ex["1.30"] == ex["1.40"] == ex["1.45"] == "18.86"


# --- 3 e 4: scheda = registro -----------------------------------------------------------------------------------------


def test_entry_takes_stake_and_profit_from_register(db):
    prog = opened(db)
    e = entry(db, quota=1.36, stake=20.02)  # la finestra diceva 20,02
    pdb.add_entry(db, prog, e, 2, NOW)
    assert e.stake == 18.86
    close(db, prog, e, "won", NOW + timedelta(hours=4))
    pe = db.execute(select(AnalystProgressionEntry)).scalar_one()
    assert pe.profit == E("6.79") and e.profit == 6.79  # 18,86 x 0,36 = 6,7896: al centesimo
    assert bank_now(db, prog, NOW + timedelta(hours=5)) == "1006.79"


def test_one_off_fix_aligns_december_with_change_rows(db):
    prog = opened(db)
    e1, e2, e3 = entry(db, quota=1.40), entry(db, quota=1.36), entry(db, quota=1.50)
    for e in (e1, e2, e3):
        pdb.add_entry(db, prog, e, 2, NOW)
    rows = {pe.entry_id: pe for pe in db.execute(select(AnalystProgressionEntry)).scalars()}
    # com'erano a dicembre: registro con piu' decimali, schede vuote o diverse
    rows[e1.id].stake, rows[e1.id].profit, rows[e1.id].outcome = E("19.2202"), E("6.919272"), "won"
    rows[e2.id].stake, rows[e2.id].profit, rows[e2.id].outcome = E("20.00"), E("-20.00"), "lost"
    e1.outcome, e1.stake, e1.profit = "won", 20.02, 7.21
    e2.outcome, e2.stake, e2.profit = "lost", None, None
    db.commit()
    out = word_unico_30dic.run_once(db, NOW)
    assert out["register"][str(prog.id)]["rounded"] == 1 and out["register"][str(prog.id)]["aligned"] == 2
    assert (e1.stake, e1.profit, e2.stake, e2.profit) == (19.22, 6.92, 20.0, -20.0)
    assert (rows[e1.id].stake, rows[e1.id].profit) == (E("19.22"), E("6.92"))
    ch = {(c.entry_id, c.field): c for c in db.execute(select(AnalystEntryChange)).scalars()}
    assert (ch[(e1.id, "stake")].old_value, ch[(e1.id, "stake")].new_value) == ("20.02", "19.22")
    assert ch[(e2.id, "stake")].old_value is None and all(c.reason for c in ch.values())
    assert release_check.register_mismatches(db) == []
    assert day_limits.limit_for(db, 1) == 3 and day_limits.limit_for(db, 2) is None
    n = len(ch)
    assert word_unico_30dic.run_once(db, NOW) is None  # una volta sola
    assert len(db.execute(select(AnalystEntryChange)).scalars().all()) == n


def test_one_off_fix_moves_segni_to_paper_with_real_bank(db, monkeypatch):
    monkeypatch.setitem(S.KINDS[S.KIND_XPT], "start_mode", S.MODE_REAL)
    prog = opened(db, "950.50")
    e = entry(db, market="DRAW_PT", quota=2.05)
    assert A.place(db, e, NOW)["stake"] == "3.80"
    close_segni(db, e, "lost", NOW + timedelta(hours=2))
    at = NOW + timedelta(hours=3)
    word_unico_30dic.run_once(db, at)
    sp = sdb.progression(db, 2, S.KIND_XPT)
    assert sp.mode == S.MODE_PAPER and pb.get(db, 2).start_bank == E("946.70")
    # la giocata vera resta vera; la catena continua: persa -> 5,70
    assert db.execute(select(AnalystSegniEntry.mode)).scalar_one() == S.MODE_REAL
    d = sdb.detail(db, sp, at)
    assert d["next_stake"] == "5.70" and d["cycle"]["cycle_bank"] == "190.10"
    assert bank_now(db, prog, at) == "946.70"


# --- 5: tetto del giorno ------------------------------------------------------------------------------------------------


def test_day_limit_is_only_a_warning(db):
    prog = opened(db)
    day_limits.save(db, 2, 3, 9)
    db.commit()
    for i in range(2):
        out = pdb.add_entry(db, prog, entry(db, kickoff=NOW + timedelta(hours=2, minutes=i)), 2, NOW)
        assert not [w for w in out["warnings"] if w["key"] == "day_count"]
    third = pdb.add_entry(db, prog, entry(db), 2, NOW)
    assert [w["tone"] for w in third["warnings"] if w["key"] == "day_count"] == ["yellow"]
    fourth = pdb.add_entry(db, prog, entry(db), 2, NOW)  # oltre: si salva lo stesso, senza motivo
    assert fourth["ok"] and [w for w in fourth["warnings"] if w["key"] == "day_count"]
    assert not any(pe.is_exception for pe in db.execute(select(AnalystProgressionEntry)).scalars())
    # si conta il giorno della partita: domani si riparte
    tomorrow = pdb.check_entry(db, prog, entry(db, kickoff=NOW + timedelta(days=1)), NOW)
    assert not [w for w in tomorrow["warnings"] if w["key"] == "day_count"]


# --- 8: Segni in prova ---------------------------------------------------------------------------------------------------


def test_new_segni_start_on_paper_and_share_one_bank(db):
    prog = opened(db, "950.50")
    x, xpt = entry(db, market="DRAW", quota=3.2), entry(db, market="DRAW_PT", quota=2.05)
    ox, opt = A.place(db, x, NOW), A.place(db, xpt, NOW)
    assert (ox["mode"], opt["mode"]) == (S.MODE_PAPER, S.MODE_PAPER)
    bank = pb.get(db, 2)
    assert bank.start_bank == E("950.50")
    at = NOW + timedelta(hours=3)
    close_segni(db, xpt, "lost", at)
    rules = pdb.load_rules(db)
    ps = pb.state(db, 2, rules)
    assert ps.bank == E("946.70") and ps.exposure == E("3.80")
    # la cassa vera, la sua esposizione e il tetto del giorno non si muovono
    st = pdb.state(db, prog, at, rules)
    assert calc.q2(st.bank_now) == E("950.50") and st.exposure == E("0") and day_limits.count_real(db, 2, calc.rome_day(at)) == 0
    for kind in (S.KIND_X, S.KIND_XPT):
        d = sdb.detail(db, sdb.progression(db, 2, kind), at)
        assert d["bank"] == "946.70" and d["mode"] == S.MODE_PAPER and d["real_bank"] == "950.50"
    out = report_30dic.paper_segni_rows(db, 2)
    row = next(r for r in out if r["kind"] == S.KIND_XPT)
    assert (row["played"], row["closed"], row["won"], row["profit"], row["win_pct"]) == (1, 1, 0, -3.8, 0.0)
    assert "PROVA" in row["label"]


def test_paper_stop_uses_paper_bank_not_real_one(db):
    prog = opened(db)
    A.place(db, entry(db, market="DRAW", quota=3.2), NOW)
    prog.status = PROG_STOP  # la cassa vera e' ferma: la prova va avanti
    db.commit()
    assert A.place(db, entry(db, market="DRAW", quota=3.2), NOW)["dest"] == "segni"
    pb.get(db, 2).month_start_bank = E("100.00")
    spe = db.execute(select(AnalystSegniEntry).order_by(AnalystSegniEntry.id)).scalars().first()
    spe.stake, spe.outcome, spe.profit, spe.closed_at = E("20.00"), "lost", E("-20.00"), NOW + timedelta(minutes=5)
    e = db.get(AnalystEntry, spe.entry_id)
    e.outcome, e.settled_at = "lost", NOW + timedelta(minutes=5)
    db.commit()
    assert pb.state(db, 2, pdb.load_rules(db)).stopped
    out = A.place(db, entry(db, market="DRAW", quota=3.2), NOW + timedelta(minutes=10))
    assert out["dest"] == "carta"


def test_switch_only_changes_next_plays(db):
    opened(db)
    A.place(db, entry(db, market="DRAW", quota=3.2), NOW)
    sp = sdb.progression(db, 2, S.KIND_X)
    sdb.set_mode(db, sp, S.MODE_REAL, 9, NOW + timedelta(minutes=1))
    out = A.place(db, entry(db, market="DRAW", quota=3.2), NOW + timedelta(minutes=2))
    assert out["mode"] == S.MODE_REAL
    assert [m for (m,) in db.execute(select(AnalystSegniEntry.mode).order_by(AnalystSegniEntry.id))] == [S.MODE_PAPER, S.MODE_REAL]


# --- 9: doppie -------------------------------------------------------------------------------------------------------------


def test_third_open_combo_only_warns_and_is_saved_for_real(db):
    """Giovanni, 01/01/2027: la terza doppia aperta si salva normalmente, con il solo avviso giallo."""
    prog = opened(db)
    pairs = [(entry(db, quota=1.36), entry(db, quota=1.40)) for _ in range(3)]
    outs = [pdb.add_combo(db, prog, [a.id, b.id], None, 2, NOW) for a, b in pairs]
    assert [o["mode"] for o in outs] == [pdb.MODE_REAL] * 3
    warned = [[w["text"] for w in o["warnings"] if w["key"] == "open_combos"] for o in outs]
    assert warned == [[], [], ["Hai già 2 doppie aperte"]]
    assert all(c["key"] != "paper" for c in outs[2]["checks"]) and {"exposure", "stop", "day_cap"} <= {c["key"] for c in outs[2]["checks"]}
    assert any(w["key"] == "margin" for w in outs[0]["warnings"])
    d = pdb.summary(db, prog, NOW, pdb.load_rules(db), {})["doppie"]
    assert (d["played"], d["open"], d["paper"]) == (3, 3, 0)
    before = bank_now(db, prog)
    a, b = pairs[2]
    a.outcome = "lost"
    close(db, prog, b, "won", NOW + timedelta(hours=4))
    assert E(bank_now(db, prog, NOW + timedelta(hours=4))) == E(before) - E(outs[2]["stake"])  # soldi veri
    assert day_limits.count_real(db, 2, calc.rome_day(NOW)) == 3  # una doppia vale 1


def test_combo_options_are_the_usable_saved_plays(db):
    prog = opened(db)
    single, free = entry(db, quota=1.60), entry(db, quota=1.50, bookmaker="Bet365")
    pdb.add_entry(db, prog, single, 2, NOW)
    entry(db, quota=3.2, market="DRAW")  # le Segni non entrano nelle doppie
    entry(db, kickoff=NOW - timedelta(hours=1))  # gia' iniziata
    entry(db, user=1)  # di un altro analista
    a, b = entry(db, quota=1.36), entry(db, quota=1.40)
    pdb.add_combo(db, prog, [a.id, b.id], None, 2, NOW)  # gia' in una doppia
    got = {o["entry_id"]: o for o in pdb.combo_options(db, prog, NOW)["options"]}
    assert set(got) == {single.id, free.id}
    assert got[single.id]["in_progression"] is True and got[free.id]["in_progression"] is False
    assert got[free.id]["bookmaker"] == "Bet365" and got[free.id]["match"] != got[single.id]["match"]


def test_combo_book_advice_and_admin_author(db):
    prog = opened(db)
    a = entry(db, quota=1.36, bookmaker="Bet365", tool_json={"probability": 0.80})
    b = entry(db, quota=1.40, bookmaker="Snai")
    chk = pdb.check_combo(db, prog, [a.id, b.id], None, NOW)
    assert chk["bookmaker"] is None  # due book diversi: lo scrive chi salva
    first, second = (next(x["advice"] for x in chk["legs"] if x["entry_id"] == e.id) for e in (a, b))
    assert [x["key"] for x in first["items"]] == ["too_sure"] and first["probability"]["tool_pct"] == 80
    assert second["items"] == []  # la quota sotto 1,45 di una gamba non tocca la puntata della doppia
    out = pdb.add_combo(db, prog, [a.id, b.id], None, 9, NOW, bookmaker=" Bet365 ")
    row = next(r for r in pdb.detail(db, prog, NOW)["rows"] if r["row_id"] == out["row_id"])
    assert row["kind"] == "doppia" and row["bookmaker"] == "Bet365" and len(row["legs"]) == 2
    text = db.execute(select(AnalystProgressionLog.detail).order_by(AnalystProgressionLog.id.desc())).scalars().first()
    assert text.startswith("L'amministratore Ada Admin, per Cristian Prova, mette in progressione la doppia")


def test_combo_clv_expected_and_void_leg(db):
    assert calc.combo_clv([("1.36", 0.70, "won"), ("1.40", 0.69, "won")]) == (round(1.36 * 0.70 * 1.40 * 0.69 - 1, 4), round(0.70 * 0.69, 4))
    assert calc.combo_clv([("1.36", 0.70, "won"), ("1.40", 0.69, "void")]) == (round(1.36 * 0.70 - 1, 4), 0.7)
    assert calc.combo_clv([("1.36", None, "won"), ("1.40", 0.69, "won")]) == (None, None)
    # gamba nulla: paga la quota dell'altra, anche con la quota totale scritta a mano
    assert calc.combo_result("10", "2.00", [("1.36", "void"), ("1.40", "won")]) == ("won", E("4.0000"))
    assert calc.combo_result("10", "2.00", [("1.36", "void"), ("1.40", "void")])[0] == "void"
    assert calc.combo_result("10", "2.00", [("1.36", "lost"), ("1.40", None)])[0] == "lost"


def test_combo_in_report_with_expected_wins(db):
    prog = opened(db)
    a, b = entry(db, quota=1.36, closing_prob=0.70), entry(db, quota=1.40, closing_prob=0.69)
    pdb.add_combo(db, prog, [a.id, b.id], None, 2, NOW)
    a.outcome = "won"
    close(db, prog, b, "won", NOW + timedelta(hours=4))
    (row,) = report_30dic.combo_rows(db, 2)
    assert (row["played"], row["won"], row["expected_wins"], row["won_with_closing"]) == (1, 1, 0.48, 1)
    assert row["clv_avg_pct"] == round(100 * (1.36 * 0.70 * 1.40 * 0.69 - 1), 1)


def test_single_and_combo_leg_are_two_plays_with_warning(db):
    prog = opened(db)
    a, b = entry(db, quota=1.60), entry(db, quota=1.50)
    pdb.add_entry(db, prog, a, 2, NOW)
    out = pdb.add_combo(db, prog, [a.id, b.id], None, 2, NOW)
    assert any(w["key"] == "also_single" for w in out["warnings"])
    assert day_limits.count_real(db, 2, calc.rome_day(NOW)) == 2


# --- 10: fine mese -----------------------------------------------------------------------------------------------------------


def test_bring_back_rules():
    up = capital.bring_back("1100")
    assert (up.admin_share, up.analyst_share, up.reserve_share, up.new_bank) == (E("30.00"), E("50.00"), E("20.00"), E("1000.00"))
    # prima si recuperano le ricariche dell'anno, poi si divide il resto
    up = capital.bring_back("1100", to_recover="60")
    assert (up.recovered, up.admin_share, up.analyst_share, up.reserve_share) == (E("60.00"), E("12.00"), E("20.00"), E("8.00"))
    down = capital.bring_back("918.05")
    assert (down.deposit, down.new_bank, down.withdrawal) == (E("81.95"), E("1000.00"), E("0.00"))
    part = capital.bring_back("700", deposit_left="120")
    assert (part.deposit, part.new_bank) == (E("120.00"), E("820.00"))


def _december(db, outcome, quota=1.90):
    prog = opened(db)
    e = entry(db, quota=quota)
    pdb.add_entry(db, prog, e, 2, NOW)
    close(db, prog, e, outcome, NOW + timedelta(hours=4))
    return prog


def test_buttons_wait_then_bring_back(db):
    prog = opened(db)
    late = entry(db, kickoff=datetime(2026, 12, 31, 20, 0, tzinfo=timezone.utc))
    pdb.add_entry(db, prog, late, 2, NOW)
    pdb.ensure_month_closes(db, JAN)
    st = capital.choice_state(db, prog, JAN, pdb.load_rules(db))
    assert not st["can_choose"] and st["reason"] == "aspetta: 1 giocata aperta"
    close(db, prog, late, "lost", JAN)  # -13,33
    row = capital.choose(db, prog, "riporta", 9, JAN)
    assert (row.end_bank, row.deposit, row.new_bank) == (E("986.67"), E("13.33"), E("1000.00"))
    assert prog.month_start_bank == E("1000.00") and prog.hwm == E("1000.00") and bank_now(db, prog, JAN) == "1000.00"
    # dopo il riporto il calo riparte da zero
    assert pdb.summary(db, prog, JAN, pdb.load_rules(db), {})["calo_pct"] == "0.00"
    p = capital.payload(db, 2, JAN)["analysts"][0]
    assert p["total"]["deposit"] == "13.33" and p["total"]["net_capital"] == "1013.33" and p["total"]["total_result"] == "-13.33"
    assert [r["month"] for r in p["rows"]] == ["2026-12-01", "2027-01-01"]


def test_default_is_continue_and_locks_at_first_play(db):
    prog = _december(db, "won")
    pdb.ensure_month_closes(db, JAN)
    assert prog.month_start_bank == E("1012.00")  # 13,33 x 0,90 = 12,00
    e = entry(db, kickoff=JAN + timedelta(hours=5))
    pdb.add_entry(db, prog, e, 2, JAN)
    st = capital.choice_state(db, prog, JAN, pdb.load_rules(db))
    assert st["choice"] == "continua" and not st["can_choose"]
    with pytest.raises(ProgressionError):
        capital.choose(db, prog, "riporta", 9, JAN)


def test_bring_back_in_profit_is_only_shown_until_owner_approves(db):
    prog = _december(db, "won")
    row = capital.choose(db, prog, "riporta", 9, JAN)
    assert (row.withdrawal, row.admin_share, row.analyst_share, row.reserve_share) == (E("12.00"), E("3.60"), E("6.00"), E("2.40"))
    m = db.execute(select(AnalystProgressionMonth)).scalar_one()
    assert m.status == "da_approvare" and row.approved_at is None
    pdb.approve_month(db, m.id, 9, JAN)
    assert row.approved_at is not None


def test_year_cap_and_three_in_a_row(db):
    prog = opened(db, "1000.00")
    for i, dep in enumerate(("250.00", "250.00", "100.00"), start=1):
        db.add(AnalystCapitalMove(
            user_id=2, kind="reale", month=date(2027, i, 1), start_bank=E("1000"), result=-E(dep), end_bank=E("1000") - E(dep), choice="riporta",
            deposit=E(dep), withdrawal=E("0"), new_bank=E("1000"), recovered=E("0"), admin_share=E("0"), analyst_share=E("0"), reserve_share=E("0"),
        ))
    prog.month = date(2027, 5, 1)
    capital.open_move(db, 2, "reale", date(2027, 4, 1), "1000", "900")
    prog.month_start_bank = E("900")
    db.commit()
    may = datetime(2027, 5, 1, 9, 0, tzinfo=timezone.utc)
    st = capital.choice_state(db, prog, may, pdb.load_rules(db))
    assert st["can_choose"] and not st["can_bring_back"] and st["reason"] == "tetto ricariche raggiunto"
    with pytest.raises(ProgressionError):
        capital.choose(db, prog, "riporta", 9, may)
    y = capital.year_payload(db, 2, 2027)
    assert (y["deposited"], y["left"], y["cap"]) == ("600.00", "0.00", "600.00")
    assert capital.deposits_in_a_row(capital.moves(db, 2)[:3]) == 3
    assert capital.year_payload(db, 2, 2026)["cap"] is None  # il tetto parte dal 2027


def test_paper_bank_follows_the_choice(db):
    prog = opened(db)
    e = entry(db, market="DRAW", quota=3.2)
    A.place(db, e, NOW)
    close_segni(db, e, "lost", NOW + timedelta(hours=3))  # -4,00 in prova
    pdb.ensure_month_closes(db, JAN)
    capital.choose(db, prog, "riporta", 9, JAN)
    assert pb.state(db, 2, pdb.load_rules(db)).bank == E("1000.00")
    paper = capital.payload(db, 2, JAN)["analysts"][0]["paper"]
    assert paper["rows"][0]["deposit"] == "4.00" and paper["rows"][0]["end_bank"] == "996.00"


# --- 11: percentuale e calo ------------------------------------------------------------------------------------------------------


def test_pct_back_to_two_on_first_of_month(db):
    prog = opened(db)
    pdb.set_pct(db, prog, 1, 9, NOW)
    assert pdb.check_entry(db, prog, entry(db), NOW)["stake"] == "6.67"  # vale dalla prossima giocata
    with pytest.raises(ProgressionError):
        pdb.set_pct(db, prog, 3, 9, NOW)  # sopra il 2% serve CLV positivo su 100 giocate
    pdb.ensure_month_closes(db, JAN)
    assert calc.D(prog.pct) == E("2")


def test_calo_advice_appears_at_ten_and_leaves_above_start():
    d = date(2026, 12, 10)

    def row(day, profit):
        return calc.Row(day=d + timedelta(days=day), stake=E("10"), profit=E(profit))

    assert not calc.calo_advice("1000", [row(0, "-99.99")])
    assert calc.calo_advice("1000", [row(0, "-100")])
    assert calc.calo_advice("1000", [row(0, "-100"), row(1, "60")])  # risale ma resta sotto l'inizio del mese
    assert not calc.calo_advice("1000", [row(0, "-100"), row(1, "101")])


# --- 12: consigli del tool ---------------------------------------------------------------------------------------------------------


def test_corrected_probability_needs_200_cases_and_past_games():
    t = {"from": "2026-10-01", "to": "2026-12-19", "cells": {"1X": {"75": [250, 160], "80": [199, 150]}}}
    c = advice.corrected(t, "1X", 77.3, date(2026, 12, 20))
    assert (c["pct"], c["n"], c["band"], c["to"]) == (64.0, 250, "75-80%", "2026-12-19")
    assert advice.corrected(t, "1X", 81, date(2026, 12, 20))["pct"] is None  # 199 casi: n.d.
    assert advice.corrected(t, "1X", 77.3, date(2026, 12, 19))["pct"] is None  # solo gare finite prima della giocata
    assert advice.corrected(None, "1X", 77.3)["pct"] is None and advice.corrected(t, "1X", None) is None
    assert advice.band_of(100) == 95 and advice.band_of(74.99) == 70


def test_advice_box_warnings_and_numbers(db):
    prog = opened(db, user=1)
    opened(db, user=2)
    old = NOW - timedelta(days=3)
    for i in range(5):
        entry(db, user=1, kickoff=old, quota=1.30, outcome="won" if i < 3 else "lost", tool_json={"probability": 0.8}, profit_units=0.3 if i < 3 else -1.0)
    theirs = entry(db, user=1, market="OVER_1_5", label="Over 1,5", quota=1.40, fid=777)
    pdb.add_entry(db, prog, theirs, 1, NOW)
    mine = entry(db, user=2, market="1X", quota=1.30, fid=777)
    box = advice.build(db, mine, prob_pct=78.0, now=NOW)
    by = {i["key"]: i for i in box["items"]}
    assert by["low_quota"]["tone"] == "red" and by["shared"]["text"].startswith("Già giocata da Giovanni Prova: Over 1,5 a 1,40")
    assert "si è vinto il 60%" in by["too_sure"]["text"] and "(5 giocate, resa −22%)" in by["too_sure"]["text"]
    assert box["probability"]["pct"] is None  # tabella non ancora calcolata: n.d.
    assert "too_sure" not in {i["key"] for i in advice.build(db, mine, prob_pct=74.9, now=NOW)["items"]}


# --- 13: gare in comune ---------------------------------------------------------------------------------------------------------------


def test_shared_plays_only_real_and_not_removed(db):
    p1, p2 = opened(db, user=1), opened(db, user=2)
    a, b = entry(db, user=1, quota=1.60, fid=888), entry(db, user=2, quota=1.70, fid=888)
    assert pdb.shared_plays(db, 2, b) == []  # salvata nel Diario ma non in progressione: non e' una giocata vera
    pdb.add_entry(db, p1, a, 1, NOW)
    assert len(pdb.shared_plays(db, 2, b)) == 1
    pdb.add_entry(db, p2, b, 2, NOW)
    close(db, p1, a, "lost", NOW + timedelta(hours=4))
    close(db, p2, b, "lost", NOW + timedelta(hours=4))
    (row,) = report_30dic.shared_rows(db, None)
    assert (row["games"], row["all_lost"], row["all_won"], row["open"]) == (1, 1, 0, 0)
    assert row["profit"] == float(calc.D(a.profit) + calc.D(b.profit))


# --- 7: controlli di rilascio ------------------------------------------------------------------------------------------------------------


def test_release_checks_catch_wrong_bank_and_stake(db):
    prog = opened(db)
    e = entry(db)
    pdb.add_entry(db, prog, e, 2, NOW)
    close(db, prog, e, "won", NOW + timedelta(hours=3))
    assert release_check.bank_mismatches(db, NOW) == [] and release_check.register_mismatches(db) == []
    e.stake = 20.02
    db.commit()
    assert len(release_check.register_mismatches(db)) == 1


def test_release_health_blocks_only_new_errors():
    before = {"day": "2026-12-30", "version": "vecchia", "ok": ["a", "b"]}
    checks = [{"key": "a", "label": "A", "status": "errore"}, {"key": "c", "label": "C", "status": "errore"}, {"key": "b", "label": "B", "status": "ok"}]
    assert release_check.health_regressions(before, "2026-12-30", checks) == ["A"]
    assert release_check.health_regressions(before, "2026-12-31", checks) == []  # altro giorno: nessun confronto


# --- 2 e risposta 4 ------------------------------------------------------------------------------------------------------------------------


def _left(games, season, **kw):
    side = {"games": games, "season_games": season, **kw}
    return {"home": dict(side), "away": dict(side)}


def test_no_end_of_season_before_half():
    one = SimpleNamespace(tagli=None, dopo=None, fase=None)
    assert below_half(_left(8, 14), one) and not below_half(_left(7, 14), one)
    assert not below_half(_left(8, 14), SimpleNamespace(tagli=(6,), dopo=None, fase=None))  # due fasi: «della prima fase»
    assert not below_half(None, None)


def test_formats_of_egypt_and_morocco():
    egypt, morocco = format_of("Egypt", "Premier League"), format_of("Morocco", "Botola Pro")
    assert egypt is not None and egypt.tagli and egypt.verificato
    assert morocco is not None and not morocco.tagli


def test_news_answer_is_optional():
    assert news.answer_error(None) is None and news.answer_error({}) is None and news.answer_error({"answer": "altra"}) is None
    assert news.answer_error({"answer": "boh"}) is not None
    assert news.clean_answer(None) is None and news.clean_answer({"answer": "altra", "text": ""}) == {"answer": "altra", "text": ""}


# --- 1: segnali KPI ----------------------------------------------------------------------------------------------------------------------------


def test_kpi_catch_up_only_empty_days(db, monkeypatch):
    from app.services.cecchino import cecchino_kpi_signals as kpi
    from app.services.cecchino import cecchino_kpi_signals_catchup as cu

    monkeypatch.setattr(cu, "daily_counts", lambda *_a: [
        {"day": "2026-12-07", "eligible_fixtures": 40, "signals": 0},
        {"day": "2026-12-08", "eligible_fixtures": 40, "signals": 390},
        {"day": "2026-12-09", "eligible_fixtures": 0, "signals": 0},
    ])
    seen = []
    monkeypatch.setattr(kpi, "backfill_kpi_signals", lambda _db, **kw: seen.append((kw["date_from"], kw["only_missing"])) or {"created": 380})
    assert list(cu.catch_up(db)) == ["2026-12-07"] and seen == [(date(2026, 12, 7), True)]
