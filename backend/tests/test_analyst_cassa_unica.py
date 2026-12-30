"""Cassa unica: Segni X e Segni X PT dentro la cassa della progressione normale (prompt di Giovanni del 20/12/2026).

Collaudo con i numeri di Giovanni: cassa 950,50 € -> ciclo 1 con cassa del ciclo 190,10 €, base 3,80 €, stop +38,02 /
-57,03; la puntata gia' salvata resta 4,00 €; prossima 3,80 € se vinta e 5,70 € se persa (regola della catena: la
prossima della catena, non la puntata fissata); stessa cassa in progressione e nelle due Segni; una persa Segni
abbassa la cassa; esposizione e tetto del giorno contano normali + Segni; stop del mese ferma anche le Segni; senza
progressione normale la X resta sulla carta («nessuna cassa aperta»); niente stop generale a 700; esposizione Segni non
piu' modificabile a parte; «Tutte le casse»: riga Segni sotto l'analista e registro con l'etichetta.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.analyst_journal import AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystSetting
from app.models.analyst_progression import (
    PROG_STOP,
    AnalystProgression,
    AnalystProgressionEntry,
    AnalystProgressionLog,
    AnalystProgressionMonth,
)
from app.models.analyst_progression import AnalystCapitalMove  # 30/12/2026
from app.models.analyst_segni import AnalystPaperBank  # 30/12/2026
from app.models.analyst_segni import AnalystSegniEntry, AnalystSegniLog, AnalystSegniProgression
from app.models.app_user import AppUser
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.services.analyst import cassa_unica as cu
from app.services.analyst import progression as calc
from app.services.analyst import progression_db as pdb
from app.services.analyst import segni as S
from app.services.analyst import segni_auto as A
from app.services.analyst import segni_db as sdb
from app.services.analyst.progression_db import ProgressionError

E = Decimal
NOW = datetime(2026, 12, 20, 13, 0, tzinfo=timezone.utc)
TABLES = (
    AppUser, AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystSetting, AnalystProgression, AnalystProgressionEntry,
    AnalystProgressionMonth, AnalystProgressionLog, AnalystSegniProgression, AnalystSegniEntry, AnalystSegniLog, AnalystPaperBank, AnalystCapitalMove,
    CecchinoTodayFixture,  # loghi della dashboard di casa
)


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(_type, _compiler, **_kw):  # noqa: ANN001
    return "JSON"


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
        AppUser(id=2, email="gio@x.it", first_name="Giovanni", last_name="Prova", role="user", tabs_json=["diario-analisi"], password_hash="x", must_change_password=False, is_active=True),
    ])
    s.commit()
    yield s
    s.close()


_ids = iter(range(1, 100_000))


def entry(db, *, market="DRAW_PT", quota=2.05, kickoff=NOW + timedelta(hours=2), **kw):
    gid = next(_ids)
    e = AnalystEntry(
        id=gid, user_id=2, match_date=calc.rome_day(kickoff), kickoff=kickoff, league_name="Premier League", country_name="Ghana",
        home_team=f"Casa {gid}", away_team="Ospite", source="tabella", market_key=market,
        market_label={"DRAW": "X", "DRAW_PT": "X PT"}.get(market, market), quota=quota, bookmaker="Bet365", outcome="pending",
        is_exception=False, answers_json={}, provider_fixture_id=500_000 + gid, **kw,
    )
    db.add(e)
    db.commit()
    return e


def cassa(db, bank="950.50"):
    return pdb.open_progression(db, 2, bank, 2, 1, NOW - timedelta(days=1))


def settle(db, e, outcome, at):
    e.outcome = outcome
    e.settled_at = at
    db.commit()
    sdb.sync(db, None, at)
    db.commit()


def test_giovanni_cycle_one_on_unified_bank(db):
    cassa(db)
    pv = sdb.preview(db, 2, S.KIND_XPT, NOW)
    assert (pv["bank"], pv["cycle_bank"], pv["base"], pv["stop_win"], pv["stop_loss"]) == ("950.50", "190.10", "3.80", "38.02", "-57.03")
    out = A.place(db, entry(db), NOW)
    assert (out["dest"], out["mode"], out["stake"]) == ("segni", S.MODE_REAL, "3.80")
    d = sdb.detail(db, sdb.progression(db, 2, S.KIND_XPT), NOW)
    c = d["cycle"]
    assert (c["cycle_bank"], c["base"], c["stop_win"], c["stop_loss"]) == ("190.10", "3.80", "38.02", "-57.03")
    assert (c["next_if_won"], c["next_if_lost"], c["open"], c["open_stake"], c["pnl"]) == ("3.80", "5.70", 1, "3.80", "0.00")
    assert d["general_stop"] is None and d["initial_bank"] is None and d["cassa_unica"] and "general_stop_pct" not in d["rules"]


def test_saved_stake_stays_cycle_recomputed_on_unified_bank(db):
    """Il caso della X PT di Giovanni: aperta con la cassa propria (1.000 -> puntata 4,00), poi cassa unica 950,50:
    la puntata salvata resta 4,00, il ciclo 1 diventa 190,10 / 3,80."""
    sp = AnalystSegniProgression(
        user_id=2, kind=S.KIND_XPT, initial_bank=E("1000"), mode=S.MODE_REAL, exposure_pct=E("10"), manual_pause=False,
        opened_at=NOW - timedelta(minutes=30), opened_by=None,
    )
    db.add(sp)
    db.flush()
    e = entry(db)
    db.add(AnalystSegniEntry(
        progression_id=sp.id, entry_id=e.id, active_key=e.id, day=calc.rome_day(e.kickoff), kickoff=e.kickoff, quota=E("2.05"),
        bookmaker="Bet365", mode=S.MODE_REAL, stake=E("4.00"), chain_stake=E("4.00"), cycle_no=1, cycle_base=E("4.00"),
        bank_at_insert=E("1000"), is_exception=True, exception_reason="motivo", added_at=NOW - timedelta(minutes=30),
    ))
    db.commit()
    cassa(db)
    d = sdb.detail(db, sp, NOW)
    assert (d["cycle"]["cycle_bank"], d["cycle"]["base"], d["rows"][0]["stake"]) == ("190.10", "3.80", "4.00")
    assert (d["bank"], d["exposure_open"]) == ("950.50", "4.00")


def test_same_bank_everywhere_and_loss_lowers_it(db):
    prog = cassa(db)
    x = entry(db, market="DRAW", quota=3.2)
    xpt = entry(db)
    assert A.place(db, x, NOW)["stake"] == "3.80" and A.place(db, xpt, NOW)["stake"] == "3.80"
    rules = pdb.load_rules(db)
    st = pdb.state(db, prog, NOW, rules)
    assert st.exposure == E("7.60") and len(st.segni) == 2
    settle(db, xpt, "lost", NOW + timedelta(hours=3))
    s = pdb.summary(db, prog, NOW + timedelta(hours=3), rules, {})
    banks = {sdb.detail(db, sdb.progression(db, 2, k), NOW + timedelta(hours=3))["bank"] for k in (S.KIND_X, S.KIND_XPT)}
    assert s["bank_now"] == "946.70" and banks == {"946.70"}
    assert (s["plays_closed"], s["plays_open"], s["plays_won"], s["segni_plays"]) == (1, 1, 0, 2)
    # la catena della X PT: persa -> 3,80 + 1,90
    assert sdb.detail(db, sdb.progression(db, 2, S.KIND_XPT), NOW + timedelta(hours=3))["next_stake"] == "5.70"


def test_exposure_and_day_cap_count_segni(db):
    prog = cassa(db, "100")  # base 0,40; esposizione 10% = 10,00; tetto del giorno 12% = 12,00
    for i in range(25):
        assert A.place(db, entry(db, market="DRAW", quota=3.1, kickoff=NOW + timedelta(hours=3, minutes=i)), NOW)["dest"] == "segni"
    full = A.place(db, entry(db, market="DRAW", quota=3.1, kickoff=NOW + timedelta(hours=5)), NOW)
    assert full["dest"] == "carta" and "esposizione al limite" in full["reason"]
    rules = pdb.load_rules(db)
    st = pdb.state(db, prog, NOW, rules)
    money = pdb._bank_checks(prog, st, rules, E("1.00"), calc.rome_day(NOW + timedelta(hours=3)), st.rows)
    assert st.exposure == E("10.00") and money["day_total"] == E("10.00") and money["day"]["ok"]
    money = pdb._bank_checks(prog, st, rules, E("2.50"), calc.rome_day(NOW + timedelta(hours=3)), st.rows)
    assert not money["day"]["ok"]  # 10,00 di Segni + 2,50 oltre i 12,00


def test_month_stop_stops_segni_and_no_bank_paper(db):
    out = A.place(db, entry(db), NOW)
    assert out["dest"] == "carta" and out["reason"] == cu.NO_BANK
    prog = cassa(db)
    prog.status = PROG_STOP
    db.commit()
    out = A.place(db, entry(db), NOW)
    assert out["dest"] == "carta" and "Cassa unica ferma" in out["reason"]


def test_segni_exposure_not_editable_any_more(db):
    cassa(db)
    A.place(db, entry(db), NOW)
    with pytest.raises(ProgressionError):
        sdb.set_exposure(db, sdb.progression(db, 2, S.KIND_XPT), 20, 1, NOW)


def test_admin_overview_mini_and_log_label(db):
    cassa(db)
    A.place(db, entry(db), NOW, by=2)
    ov = pdb.admin_overview(db, NOW)
    s = ov["progressions"][0]
    assert s["segni"]["XPT"]["cycle"] == 1 and s["segni"]["XPT"]["open"] == 1 and s["segni"]["XPT"]["open_stake"] == "3.80"
    assert s["segni"]["XPT"]["base"] == "3.80" and s["segni"]["X"]["empty"] and s["segni"]["X"]["base"] == "3.80"
    assert ov["cards"]["exposure"] == "3.80"
    seg = [lg for lg in ov["log"] if lg.get("segni_label") == "Segni X PT"]
    assert any("X PT a 2,05: 3,80 € giocati, soldi veri (ciclo 1)" in lg["detail"] for lg in seg)


def test_month_close_waits_for_open_segni(db):
    prog = cassa(db)
    A.place(db, entry(db, kickoff=datetime(2026, 12, 31, 20, 0, tzinfo=timezone.utc)), NOW)
    jan = datetime(2027, 1, 1, 9, 0, tzinfo=timezone.utc)
    pdb.ensure_month_closes(db, jan)
    db.refresh(prog)
    assert prog.month == calc.month_of(calc.rome_day(NOW))  # la X PT del 31/12 e' ancora in gioco


def test_home_board_shows_segni_with_purple_label(db):
    """Dashboard di casa (Progressioni live): la X PT compare tra le gare da giocare con l'etichetta Segni X PT."""
    from app.services.analyst import progression_board as pb

    cassa(db)
    A.place(db, entry(db), NOW, by=2)
    b = pb.board(db, None, NOW)
    seg = [r for r in b["upcoming"] if r.get("segni_label")]
    assert len(seg) == 1
    r = seg[0]
    assert (r["segni_label"], r["segni_mode"], r["stake"], r["market_label"]) == ("Segni X PT", S.MODE_REAL, "3.80", "X PT")
    assert r["row_id"] < 0


def test_exposure_rule_only_between_10_and_20(db):
    """Giovanni 20/12: l'amministratore sceglie l'esposizione da 10% a 20%, il server rifiuta il resto."""
    for bad in ("9.99", "20.01", "5", "100"):
        with pytest.raises(ProgressionError) as exc:
            pdb.save_rules(db, {**pdb.load_rules(db), "exposure_cap_pct": bad}, 1, NOW)
        assert exc.value.status == 400 and "da 10% a 20%" in exc.value.detail
    for ok in ("10", "15", "20"):
        assert pdb.save_rules(db, {**pdb.load_rules(db), "exposure_cap_pct": ok}, 1, NOW)["exposure_cap_pct"] == ok


def test_segni_row_bank_after_is_unified_bank(db):
    """La riga Segni chiusa mostra la cassa unica dopo l'esito (caso Asante Kotoko: 950,50 - 4,00 = 946,50 nel vero),
    non la vecchia cassa propria da 1.000; la riga in prova mostra la cassa di prova, che parte uguale a quella vera
    (30/12/2026, punto 8) e non la tocca: 946,70 + 5,70 x 1,05 = 952,69."""
    cassa(db)
    xpt = entry(db)
    A.place(db, xpt, NOW)
    settle(db, xpt, "lost", NOW + timedelta(hours=3))
    sp = sdb.progression(db, 2, S.KIND_XPT)
    row = sdb.detail(db, sp, NOW + timedelta(hours=3))["rows"][0]
    assert (row["state"], row["stake"], row["bank_after"]) == ("persa", "3.80", "946.70")
    sdb.set_mode(db, sp, S.MODE_PAPER, 1, NOW + timedelta(hours=3))
    paper = entry(db, kickoff=NOW + timedelta(hours=5))
    A.place(db, paper, NOW + timedelta(hours=4))
    settle(db, paper, "won", NOW + timedelta(hours=7))
    rows = {r["entry_id"]: r for r in sdb.detail(db, sp, NOW + timedelta(hours=7))["rows"]}
    assert rows[paper.id]["mode"] == S.MODE_PAPER and rows[paper.id]["bank_after"] == "952.69"
    assert rows[xpt.id]["bank_after"] == "946.70"
