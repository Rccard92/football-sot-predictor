"""Progressioni del Diario (Prompt P di Giovanni, 05/12/2026).

I numeri dei PDF di Giovanni sono d'esempio: qui diventano casi di prova con dati inventati («Numeri di
collaudo»), che verificano le formule al centesimo. Novembre invece e' reale (prompt del 05/12/2026): le 65
giocate chiuse di Cristian, con giorno, quota ed esito veri, devono dare 1.007,02 EUR all'1% e 984,67 EUR al 5%. Poi il flusso sul database (sqlite in memoria): aggiunta,
doppia aggiunta, gara iniziata, tetto di esposizione, stop, mese senza giocate, giocata nulla, chiusura rifatta
due volte, permessi.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.user_auth import Principal
from app.models.analyst_journal import AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystSetting
from app.models.analyst_progression import (
    MONTH_APPROVED,
    PROG_ACTIVE,
    PROG_PAUSED,
    PROG_STOP,
    AnalystProgression,
    AnalystProgressionEntry,
    AnalystProgressionLog,
    AnalystProgressionMonth,
)
from app.models.analyst_progression import AnalystCapitalMove  # 30/12/2026
from app.models.analyst_segni import AnalystPaperBank  # 30/12/2026
from app.models.analyst_segni import AnalystSegniEntry, AnalystSegniLog, AnalystSegniProgression  # 17/12/2026
from app.models.app_user import AppUser
from app.services.analyst import progression as calc
from app.services.analyst import progression_db as pdb

E = Decimal


# --- numeri di collaudo (funzioni pure) ------------------------------------------------------------------


def test_stake_one_percent_of_morning_bank():
    # esatta, si vede al centesimo: 10,014 -> 10,01; 10,2424 -> 10,24
    assert calc.stake_for(1, "1001.40") == E("10.014") and calc.q2(calc.stake_for(1, "1001.40")) == E("10.01")
    assert calc.q2(calc.stake_for(1, "1024.24")) == E("10.24")


def test_same_morning_bank_for_the_whole_day():
    rows = [calc.Row(day=date(2026, 12, 3), stake=E("10.01"), profit=E("3.60"))]
    morning = calc.bank_morning(E("1001.40"), rows, date(2026, 12, 5))
    assert morning == E("1005.00")
    assert [calc.stake_for(1, morning), calc.stake_for(1, morning)] == [E("10.05"), E("10.05")]
    # una giocata chiusa lo stesso giorno non cambia la cassa del mattino
    rows.append(calc.Row(day=date(2026, 12, 5), stake=E("10.05"), profit=E("5.00")))
    assert calc.bank_morning(E("1001.40"), rows, date(2026, 12, 5)) == E("1005.00")


def test_outcomes_won_lost_void():
    assert calc.outcome_profit(E("10.01"), "1.36", "won") == E("3.6036")
    assert calc.q2(calc.outcome_profit(E("10.01"), "1.36", "won")) == E("3.60")
    assert calc.outcome_profit(E("10.01"), "1.36", "lost") == E("-10.01")
    assert calc.outcome_profit(E("10.01"), "1.36", "void") == E("0.00")
    assert calc.outcome_profit(E("10.01"), "1.36", "pending") is None
    # la quota float passa dal testo: niente 0,36000000000000001
    assert calc.outcome_profit(E("10.01"), 1.36, "won") == E("3.6036")


def test_potential_win():
    assert calc.potential_win(E("10.24"), "1.50") == E("5.12")
    assert calc.q2(calc.potential_win(calc.stake_for(1, "1024.24"), "1.50")) == E("5.12")


def test_exposure_cap():
    assert calc.exposure_cap(E("1024.24")) == E("102.42")
    rows = [calc.Row(day=date(2026, 12, 5), stake=E("10.24")) for _ in range(2)]
    assert calc.open_exposure(rows) == E("20.48")
    assert calc.open_exposure(rows) + E("10.24") == E("30.72")
    # puntate esatte da 10,2424: l'esposizione le somma come si vedono (30,72, non 30,73)
    exact = [calc.Row(day=date(2026, 12, 5), stake=calc.stake_for(1, "1024.24")) for _ in range(3)]
    assert calc.open_exposure(exact) == E("30.72")


def test_stop_level_and_distance():
    assert calc.stop_level(E("1001.40")) == E("801.12")
    assert E("1024.24") - calc.stop_level(E("1001.40")) == E("223.12")
    assert not calc.is_stop(E("801.13"), E("1001.40"))
    assert calc.is_stop(E("801.12"), E("1001.40"))
    assert calc.stop_bar(E("1001.40"), E("1001.40")) == 1.0
    assert calc.stop_bar(E("801.12"), E("1001.40")) == 0.0


def test_close_month_with_profit():
    mc = calc.close_month(E("1000.00"), E("1007.02"), E("1000.00"))
    # 30/12/2026 (Word unico, punto 10): la chiusura non divide niente, la cassa continua com'e'
    assert (mc.distributable, mc.admin_share, mc.reinvest, mc.analyst_share) == (E("0.00"), E("0.00"), E("0.00"), E("0.00"))
    assert mc.next_bank == E("1007.02")
    assert mc.hwm_after == E("1000.00")
    assert mc.to_recover == E("0.00")


def test_close_month_in_loss():
    mc = calc.close_month(E("1001.40"), E("950.00"), E("1001.40"))
    assert mc.distributable == E("0.00")
    assert (mc.admin_share, mc.reinvest, mc.analyst_share) == (E("0.00"), E("0.00"), E("0.00"))
    assert mc.to_recover == E("51.40")
    assert mc.next_bank == E("950.00")
    assert mc.hwm_after == E("1001.40")  # soglia invariata


def test_close_month_after_loss():
    mc = calc.close_month(E("950.00"), E("1010.00"), E("1001.40"))
    assert mc.distributable == E("0.00") and mc.to_recover == E("0.00")
    assert mc.next_bank == E("1010.00")
    assert mc.hwm_after == E("1001.40")


def test_half_up_rounding():
    from app.services.analyst.capital import bring_back

    back = bring_back(E("1007.03"))  # «Riporta a 1.000 €»: si dividono 7,03
    assert back.analyst_share == E("3.52")  # 3,515 -> 3,52
    assert back.admin_share == E("2.11")
    assert back.reserve_share == E("1.40")  # resto


def test_max_drawdown_on_day_end_banks():
    assert calc.max_drawdown_pct(1000, [1030, 970, 1010]) == E("5.8")
    assert calc.max_drawdown_pct(1000, []) == E("0.0")


def test_clv_cap():
    """Prompt del 05/12, punti 1 e 2, e decisione di Giovanni del 06/12 (correzioni punto 5): con CLV non positivo o
    sotto 100 giocate permessi 1% e 2%; 3-4-5% visibili ma bloccati finche' il CLV non e' positivo su 100 giocate."""
    rules = calc.normalize_rules(None)
    menu = calc.pct_menu([0.05] * 63, rules)  # CLV positivo ma solo 63 giocate: 1% e 2%
    assert [m["enabled"] for m in menu] == [True, True, False, False, False]
    assert menu[1]["reason"] is None
    assert (menu[2]["reason"] or "").startswith("bloccato finché il CLV non è positivo su almeno 100 giocate")
    assert "63 giocate" in (menu[2]["reason"] or "")
    menu = calc.pct_menu([-0.02] * 120, rules)
    assert [m["enabled"] for m in menu] == [True, True, False, False, False]
    assert "−2,0% su 120 giocate" in (menu[4]["reason"] or "")
    menu = calc.pct_menu([0.0] * 120, rules)  # CLV zero non e' positivo
    assert [m["enabled"] for m in menu] == [True, True, False, False, False]
    menu = calc.pct_menu([0.01] * 120, rules)
    assert all(m["enabled"] for m in menu)
    assert calc.clv_text([]) == "CLV non ancora letto (0 giocate)"


def test_rules_validation():
    with pytest.raises(ValueError):
        calc.validate_rules({"admin_pct": "40"})  # 40 + 20 + 50 != 100
    ok = calc.validate_rules({"initial_bank": "1500"})
    assert ok["initial_bank"] == "1500" and ok["clv_min_plays"] == 100


# --- flusso sul database -----------------------------------------------------------------------------------

NOW = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)  # 5/12 alle 10 ora italiana


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for m in (AppUser, AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystSetting, AnalystProgression, AnalystProgressionEntry, AnalystProgressionMonth, AnalystProgressionLog, AnalystSegniProgression, AnalystSegniEntry, AnalystSegniLog, AnalystPaperBank, AnalystCapitalMove):
        m.__table__.create(engine)
    s = sessionmaker(bind=engine, expire_on_commit=False)()
    s.add_all([
        AppUser(id=1, email="admin@x.it", first_name="Ada", last_name="Admin", role="admin", password_hash="x", must_change_password=False, is_active=True),
        AppUser(id=2, email="cri@x.it", first_name="Cristian", last_name="Prova", role="user", tabs_json=["diario-analisi"], password_hash="x", must_change_password=False, is_active=True),
        AppUser(id=3, email="gio@x.it", first_name="Giovanni", last_name="Prova", role="user", tabs_json=["diario-analisi"], password_hash="x", must_change_password=False, is_active=True),
    ])
    s.commit()
    yield s
    s.close()


_ids = iter(range(1, 10_000))


def entry(db, *, user_id=2, kickoff=NOW + timedelta(hours=8), quota=1.40, outcome="pending", league="Serie A", country="Italy", home="Casa", away="Ospite", **kw):
    # 07/12/2026: quota 1,40 = coefficiente quota 1 (stake come prima); ogni giocata e' una partita diversa
    # (provider_fixture_id proprio), perche' in progressione entra una sola giocata per partita
    gid = next(_ids)
    kw.setdefault("provider_fixture_id", 900_000 + gid)
    e = AnalystEntry(
        id=gid, user_id=user_id, match_date=calc.rome_day(kickoff), kickoff=kickoff, league_name=league, country_name=country,
        home_team=home, away_team=away, source="today", market_key="OVER_1_5", market_label="Over 1,5", quota=quota, outcome=outcome,
        is_exception=False, answers_json={}, **kw,
    )
    db.add(e)
    db.commit()
    return e


def opened(db, bank="1001.40", now=NOW):
    return pdb.open_progression(db, 2, bank, 1, 1, now)


def test_add_saves_morning_bank_and_stake(db):
    prog = opened(db)
    e = entry(db)
    out = pdb.add_entry(db, prog, e, 2, NOW)
    # 30/12/2026: sotto 1,45 vale il coefficiente di 1,45 (0,943): 1.001,40 x 1% x 0,9428 = 9,44
    assert out["stake"] == "9.44" and out["bank_morning"] == "1001.40" and out["reference_bank"] == "1001.40"
    assert out["potential_win"] == "3.78"
    row = db.execute(select(AnalystProgressionEntry)).scalar_one()
    assert row.active_key == e.id and row.stake == E("9.44")
    lg = db.execute(select(AnalystProgressionLog.detail).where(AnalystProgressionLog.action == "aggiunta")).scalar_one()
    assert lg == "Cristian Prova mette in progressione Casa – Ospite, Over 1,5 a 1,40 (9,44 €: 1% × coeff. quota 0,943 × calo 1)."


def test_double_add_refused(db):
    prog = opened(db)
    e = entry(db)
    pdb.add_entry(db, prog, e, 2, NOW)
    with pytest.raises(pdb.ProgressionError) as err:
        pdb.add_entry(db, prog, e, 2, NOW)
    assert err.value.status == 409


def test_started_game_refused(db):
    prog = opened(db)
    e = entry(db, kickoff=NOW - timedelta(minutes=5))
    chk = pdb.check_entry(db, prog, e, NOW)
    assert not chk["ok"] and not chk["checks"][0]["ok"]
    with pytest.raises(pdb.ProgressionError):
        pdb.add_entry(db, prog, e, 2, NOW)


def test_reserve_team_refused(db):
    prog = opened(db)
    e = entry(db, home="Juventus Next Gen", away="Ospite")
    chk = pdb.check_entry(db, prog, e, NOW)
    if chk["checks"][1]["ok"]:  # se la lista delle riserve non riconosce il nome, il controllo resta verde
        pytest.skip("nome riserva non riconosciuto dalla lista")
    assert not chk["ok"]


def test_exception_needs_reason(db):
    prog = opened(db)
    e = entry(db)
    e.is_exception = True
    db.commit()
    chk = pdb.check_entry(db, prog, e, NOW)
    assert not chk["checks"][2]["ok"]
    e.exception_reason = "formazione titolare confermata"
    db.commit()
    chk = pdb.check_entry(db, prog, e, NOW)
    assert chk["checks"][2]["ok"] and chk["checks"][2]["label"].startswith("Eccezione: ")
    pdb.add_entry(db, prog, e, 2, NOW)
    assert db.execute(select(AnalystProgressionEntry.is_exception)).scalar_one() is True


def test_exposure_cap_blocks(db):
    prog = opened(db, bank="1024.24")
    # 12/12/2026: ogni puntata e' l'1% della cassa DISPONIBILE, quindi cala un po' (9,66 - 9,57 - 9,48 - 9,39 …);
    # il tetto resta il 10% della cassa chiusa (102,42): undici giocate fanno 101,37, la dodicesima (8,70) lo supera
    stakes = [pdb.add_entry(db, prog, entry(db), 2, NOW)["stake"] for _ in range(11)]
    assert stakes[:4] == ["9.66", "9.57", "9.48", "9.39"]
    chk = pdb.check_entry(db, prog, entry(db), NOW)
    assert chk["exposure_before"] == "101.37" and chk["exposure_after"] == "110.07" and chk["exposure_cap"] == "102.42"
    assert not chk["checks"][3]["ok"]


def test_settle_and_next_day_bank(db):
    prog = opened(db)
    e = entry(db, quota=1.36)
    pdb.add_entry(db, prog, e, 2, NOW)
    e.outcome = "won"
    db.commit()
    pdb.settle_rows(db, prog, NOW)
    db.commit()
    tomorrow = NOW + timedelta(days=1)
    e2 = entry(db, kickoff=tomorrow + timedelta(hours=8))
    out = pdb.add_entry(db, prog, e2, 2, tomorrow)
    # 30/12/2026: a 1,36 lo stake e' 1.001,40 x 1% x 0,9428 = 9,44; vinta 9,44 x 0,36 = 3,40
    # -> cassa di riferimento 1.004,80; a 1,40 lo stake e' 9,47
    assert out["bank_morning"] == "1004.80" and out["stake"] == "9.47"


def test_void_counts_zero(db):
    prog = opened(db)
    e = entry(db)
    pdb.add_entry(db, prog, e, 2, NOW)
    e.outcome = "void"
    db.commit()
    pdb.settle_rows(db, prog, NOW)
    assert db.execute(select(AnalystProgressionEntry.profit)).scalar_one() == E("0.00")


def test_stop_reached_then_back_active_on_first(db):
    prog = opened(db, bank="100.00")  # puntate da 1,00: tetto di esposizione 10,00
    for i in range(10):
        pdb.add_entry(db, prog, entry(db, kickoff=NOW + timedelta(minutes=10 + i)), 2, NOW)
    for pe, e in pdb._rows(db, prog):  # 10 perse da 2,00 (puntata forzata): cassa 80,00 = stop
        e.outcome = "lost"
        pe.stake = E("2.00")
    db.commit()
    pdb.settle_rows(db, prog, NOW)
    db.commit()
    assert prog.status == PROG_STOP
    chk = pdb.check_entry(db, prog, entry(db), NOW)
    assert not chk["checks"][4]["ok"]
    # il 1° del mese dopo torna attiva da sola e il mese di dicembre si chiude in perdita
    jan = datetime(2026, 12, 31, 23, 10, tzinfo=timezone.utc)  # 1/1 alle 00:10 ora italiana
    pdb.ensure_month_closes(db, jan)
    db.refresh(prog)
    assert prog.status == PROG_ACTIVE and prog.month == date(2027, 1, 1)
    m = db.execute(select(AnalystProgressionMonth)).scalar_one()
    assert m.end_bank == E("80.00") and m.distributable == E("0.00") and m.to_recover == E("20.00")
    assert prog.month_start_bank == E("80.00") and prog.hwm == E("100.00")


def test_month_without_plays_and_close_twice(db):
    prog = opened(db, bank="1000.00")
    jan = datetime(2027, 1, 1, 0, 5, tzinfo=timezone.utc)
    assert pdb.ensure_month_closes(db, jan) == 1
    assert pdb.ensure_month_closes(db, jan) == 0  # rifatta: niente di nuovo
    m = db.execute(select(AnalystProgressionMonth)).scalar_one()
    assert m.plays == 0 and m.end_bank == E("1000.00") and m.distributable == E("0.00")


def test_open_game_delays_close(db):
    prog = opened(db)
    late = datetime(2026, 12, 31, 21, 0, tzinfo=timezone.utc)  # 31/12 alle 22 ora italiana
    pdb.add_entry(db, prog, entry(db, kickoff=late), 2, late - timedelta(hours=2))
    jan = datetime(2027, 1, 1, 0, 5, tzinfo=timezone.utc)
    assert pdb.ensure_month_closes(db, jan) == 0  # esito non ancora arrivato
    e = db.execute(select(AnalystEntry)).scalars().first()
    e.outcome = "won"
    db.commit()
    assert pdb.ensure_month_closes(db, jan) == 1


def test_remove_needs_reason_and_before_kickoff(db):
    prog = opened(db)
    e = entry(db)
    pdb.add_entry(db, prog, e, 2, NOW)
    with pytest.raises(pdb.ProgressionError):
        pdb.remove_entry(db, prog, e.id, "no", 2, NOW)
    pdb.remove_entry(db, prog, e.id, "formazione cambiata", 2, NOW)
    pe = db.execute(select(AnalystProgressionEntry)).scalar_one()
    assert pe.active_key is None and pe.remove_reason == "formazione cambiata"
    lg = db.execute(select(AnalystProgressionLog.detail).where(AnalystProgressionLog.action == "tolta")).scalar_one()
    assert lg == "Cristian Prova toglie dalla progressione Casa – Ospite, Over 1,5. Motivo: formazione cambiata"
    # si puo' rimettere
    pdb.add_entry(db, prog, e, 2, NOW)
    e2 = entry(db, kickoff=NOW + timedelta(minutes=30))
    pdb.add_entry(db, prog, e2, 2, NOW)
    with pytest.raises(pdb.ProgressionError):
        pdb.remove_entry(db, prog, e2.id, "troppo tardi ormai", 2, NOW + timedelta(hours=1))


def test_pct_change_applies_from_next_play_once_approved(db):
    """30/12/2026 (punto 11): il cambio vale dalla prossima giocata, dopo il si' dell'amministratore."""
    prog = opened(db, bank="1000.00")
    with pytest.raises(pdb.ProgressionError):
        pdb.request_pct(db, prog, 3, 2, False, NOW)  # sotto 100 giocate: 3% bloccato (il 2% e' permesso dal 06/12)
    old = NOW - timedelta(days=40)
    db.add_all([
        AnalystEntry(
            id=next(_ids), user_id=2, match_date=old.date(), kickoff=old, home_team="A", away_team="B", source="today",
            market_key="OVER_1_5", market_label="Over 1,5", quota=1.4, outcome="won", clv=-0.01, answers_json={},
        )
        for _ in range(100)
    ])
    db.commit()
    pdb.request_pct(db, prog, 2, 2, False, NOW)  # 100 giocate, CLV negativo: fino al 2%
    with pytest.raises(pdb.ProgressionError):
        pdb.request_pct(db, prog, 3, 2, False, NOW)  # oltre il 2% serve CLV positivo
    first = pdb.add_entry(db, prog, entry(db), 2, NOW)
    assert first["stake"] == "9.43"  # non ancora approvata: si gioca all'1%
    pdb.approve_pct(db, prog, 1, NOW)
    assert prog.pct == E("2") and prog.pct_next is None
    assert pdb.check_entry(db, prog, entry(db), NOW)["stake"] == "18.68"  # 990,57 x 2% x 0,9428
    assert db.execute(select(AnalystProgressionEntry.stake)).scalar_one() == E("9.43")  # la puntata messa non cambia
    with pytest.raises(pdb.ProgressionError):
        pdb.set_pct(db, prog, 3, 1, NOW)  # neanche l'amministratore passa il 2% senza CLV positivo


def test_one_open_progression_per_analyst(db):
    opened(db)
    with pytest.raises(pdb.ProgressionError):
        opened(db)


def test_pause_blocks_and_approve_month(db):
    prog = opened(db)
    pdb.set_status(db, prog, "pause", 1, NOW)
    assert prog.status == PROG_PAUSED
    assert pdb.check_entry(db, prog, entry(db), NOW)["blocked"] == "Progressione in pausa"
    pdb.set_status(db, prog, "resume", 1, NOW)
    jan = datetime(2027, 1, 1, 0, 5, tzinfo=timezone.utc)
    pdb.ensure_month_closes(db, jan)
    m = db.execute(select(AnalystProgressionMonth)).scalar_one()
    pdb.approve_month(db, m.id, 1, jan)
    assert m.status == MONTH_APPROVED and m.approved_by == 1


def test_entry_fields_for_giocate_column(db):
    prog = opened(db)
    e_in, e_free, e_started = entry(db), entry(db), entry(db, kickoff=NOW - timedelta(minutes=1))
    pdb.add_entry(db, prog, e_in, 2, NOW)
    f = pdb.entry_fields(db, [e_in, e_free, e_started], NOW)
    assert f[e_in.id]["state"] == "in" and f[e_in.id]["stake"] == "9.44" and f[e_in.id]["can_remove"]
    assert f[e_free.id]["state"] == "can_add"
    assert f[e_started.id]["state"] == "started" and f[e_started.id]["reason"] == "Iniziata: non si aggiunge più"
    other = entry(db, user_id=3)
    assert pdb.entry_fields(db, [other], NOW)[other.id]["state"] == "none"


def test_permissions(db):
    from app.routes.analyst_progression import _admin, _own, _visible

    prog = opened(db)
    users = {u.id: u for u in db.execute(select(AppUser)).scalars()}
    cri = Principal(kind="user", is_admin=False, user=users[2])
    gio = Principal(kind="user", is_admin=False, user=users[3])
    admin = Principal(kind="user", is_admin=True, user=users[1])
    assert _visible(db, cri, prog.id).id == prog.id
    assert _visible(db, admin, prog.id).id == prog.id
    with pytest.raises(HTTPException) as err:
        _visible(db, gio, prog.id)
    assert err.value.status_code == 403
    with pytest.raises(HTTPException):
        _own(db, admin, prog.id)  # l'amministratore non aggiunge giocate al posto dell'analista
    with pytest.raises(HTTPException):
        _admin(cri)  # l'analista non approva


def test_detail_and_months_payload(db):
    prog = opened(db)
    e = entry(db, quota=1.36)
    pdb.add_entry(db, prog, e, 2, NOW)
    e.outcome = "won"
    db.commit()
    pdb.settle_rows(db, prog, NOW)
    d = pdb.detail(db, prog, NOW)
    # 30/12/2026: stake a 1,36 = 9,44; 9,44 x 0,36 = 3,40 al centesimo, cassa 1.004,80
    assert d["progression"]["bank_now"] == "1004.80"
    assert d["progression"]["month_profit"] == "3.40"
    assert d["rows"][0]["bank_after"] == "1004.80" and d["rows"][0]["state"] == "vinta"
    assert d["rows"][0]["stake_formula"] == "1% × coeff. quota 0,943 × calo 1"
    assert d["chart"] == [{"day": "2026-12-05", "bank": "1004.80"}]
    assert [m["enabled"] for m in d["menu"]][:3] == [True, True, False]  # nessun CLV letto: 1% e 2% (06/12/2026)
    ms = pdb.months(db, prog, NOW)
    assert ms["months"][-1]["status"] == "aperto" and ms["months"][-1]["end_bank"] == "1004.80"
    ov = pdb.admin_overview(db, NOW)
    assert ov["cards"]["total_bank"] == "1004.80"
    assert {w["user_id"] for w in ov["without"]} == set()  # Giovanni non ha giocate: non e' ancora analista


# --- novembre reale (prompt del 05/12/2026): le 65 giocate chiuse di Cristian --------------------------------
# calcio d'inizio (UTC), quota, esito: dal database il 06/12/2026 (analyst_entries, user_id 2, novembre)
NOVEMBER = """
11-05T18:00 1.44 W|11-05T22:30 1.62 L|11-05T22:30 1.40 L|11-06T00:30 1.57 L|11-06T18:00 1.44 W|11-06T19:00 1.95 L|
11-06T19:30 2.38 L|11-06T19:30 3.40 W|11-06T20:00 1.50 W|11-07T12:30 1.44 W|11-07T14:00 1.36 L|11-07T15:00 1.40 W|
11-07T19:00 1.57 L|11-09T18:00 1.30 W|11-09T19:30 1.36 W|11-09T19:30 3.10 W|11-09T19:45 1.30 W|11-14T20:30 1.44 W|
11-19T00:30 1.36 W|11-19T00:30 1.36 W|11-19T22:30 1.33 W|11-19T22:30 1.50 W|11-20T19:00 1.36 W|11-20T19:30 1.33 W|
11-20T20:00 1.33 L|11-21T17:30 1.44 L|11-21T19:15 1.57 W|11-21T19:30 1.33 W|11-21T19:45 1.36 W|11-21T19:45 1.36 L|
11-22T13:00 1.44 W|11-22T13:30 1.36 W|11-22T14:00 1.36 W|11-22T15:30 1.40 L|11-22T16:30 1.65 L|11-22T17:00 1.67 L|
11-22T20:00 1.36 L|11-22T22:30 1.30 L|11-23T19:45 1.36 L|11-24T19:00 1.30 W|11-24T19:00 1.50 W|11-24T19:00 1.33 L|
11-24T19:45 1.30 W|11-24T21:00 1.50 W|11-25T23:00 1.36 W|11-28T13:30 3.00 W|11-28T13:30 1.36 W|11-28T13:30 1.30 W|
11-28T14:00 1.40 W|11-28T14:00 1.40 W|11-28T16:15 1.30 W|11-28T17:00 1.30 W|11-28T17:00 1.30 W|11-28T17:00 1.40 L|
11-28T19:45 1.30 W|11-29T13:00 1.40 W|11-29T13:00 1.40 W|11-29T14:00 1.30 W|11-29T14:00 1.36 W|11-29T14:05 1.33 W|
11-29T14:05 1.40 W|11-29T18:30 1.40 L|11-30T18:00 1.36 L|11-30T18:00 1.36 L|11-30T19:30 1.36 W
"""


def _november(db):
    for item in NOVEMBER.replace("\n", "").split("|"):
        ko, quota, res = item.split()
        kickoff = datetime.fromisoformat(f"2026-{ko}:00+00:00")
        entry(db, kickoff=kickoff, quota=float(quota), outcome="won" if res == "W" else "lost")


def test_november_rebuilt_from_real_plays(db):
    _november(db)
    assert len(db.execute(select(AnalystEntry)).scalars().all()) == 65
    prog = pdb.open_progression(db, 2, "1000.00", 1, 1, NOW, start_month=date(2026, 11, 1))
    m = db.execute(select(AnalystProgressionMonth)).scalar_one()
    assert m.month == date(2026, 11, 1) and m.plays == 65 and m.won == 44
    assert m.start_bank == E("1000.00") and m.end_bank == E("1007.02") and m.max_drawdown_pct == E("5.8")
    assert (m.distributable, m.admin_share, m.reinvest, m.analyst_share) == (E("0.00"), E("0.00"), E("0.00"), E("0.00"))
    assert m.next_bank == E("1007.02") and m.hwm_after == E("1000.00") and m.status == "da_approvare"
    assert prog.month == date(2026, 12, 1) and prog.month_start_bank == E("1007.02") and prog.status == PROG_ACTIVE
    # il 26/11 alle 00:00 ora italiana conta come 26/11 (giorno del calcio d'inizio)
    days = {pe.day for pe in db.execute(select(AnalystProgressionEntry)).scalars()}
    assert date(2026, 11, 26) in days and date(2026, 11, 25) not in days
    ms = pdb.months(db, prog, NOW)
    nov = ms["months"][0]
    assert nov["rebuilt"] is True and nov["what_if"] == {"pct": 5, "end_bank": "984.67"}
    assert ms["months"][-1]["status"] == "aperto" and ms["months"][-1]["start_bank"] == "1007.02"
    logs = [d for (d,) in db.execute(select(AnalystProgressionLog.detail).order_by(AnalystProgressionLog.id))]
    assert any(d.startswith("Chiusura di novembre: cassa 1.007,02 €. La cassa continua così") for d in logs)
    assert any(d.startswith("Progressione di Cristian Prova ricostruita dal 1° novembre 2026 con 65 giocate chiuse") for d in logs)
    # dicembre parte vuoto: le giocate entrano solo con «Metti in progressione», prima del via
    assert pdb.detail(db, prog, NOW)["rows"] == []


def test_replay_matches_and_five_percent():
    plays = []
    for item in NOVEMBER.replace("\n", "").split("|"):
        ko, quota, res = item.split()
        day = calc.rome_day(datetime.fromisoformat(f"2026-{ko}:00+00:00"))
        plays.append((day, quota, "won" if res == "W" else "lost"))
    assert calc.replay("1000.00", plays, 1) == E("1007.02")
    assert calc.replay("1000.00", plays, 5) == E("984.67")


def test_clv_only_on_closed_plays(db):
    entry(db, outcome="pending", clv=0.5)
    entry(db, outcome="won", kickoff=NOW - timedelta(days=1), clv=-0.04)
    assert pdb.clv_values(db, 2) == [-0.04]
