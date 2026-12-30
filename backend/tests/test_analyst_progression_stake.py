"""Stake secondo la quota (prompt di Giovanni del 07/12/2026, risposte dell'08/12/2026).

Collaudo fisso (risposta 4: gli 8 casi diventano test fissi, non si rifanno sulle casse vere che intanto cambiano):
tabella delle quote, casi del collaudo finale, carta «Prossima puntata», massimo a fine giornata (risposta 2),
massimo separato da hwm e ripartenza dopo il prelievo (risposta 1), una giocata per partita, tetto del giorno 12%
toccato ma non superato e i due motivi insieme (risposta 5), stake liberato dalla gara nulla (risposta 6), testo del
Registro con «coeff. quota», stake cambiato solo dall'amministratore con il motivo.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.analyst_journal import AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystSetting
from app.models.analyst_progression import (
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


# --- funzioni pure: i numeri del PDF ---------------------------------------------------------------------------

QUOTE_TABLE = [  # quota, coefficiente a 3 decimali, stake a cassa 1.000 € al 2% (tabella del punto 3)
    ("1.25", "0.943", "18.86"),  # 30/12/2026: sotto 1,45 vale il coefficiente di 1,45
    ("1.30", "0.943", "18.86"),
    ("1.40", "0.943", "18.86"),
    ("1.45", "0.943", "18.86"),
    ("1.50", "0.894", "17.89"),
    ("1.60", "0.816", "16.33"),
    ("1.70", "0.756", "15.12"),
    ("1.80", "0.707", "14.14"),
    ("2.00", "0.632", "12.65"),
    ("2.50", "0.516", "10.33"),
    ("3.00", "0.447", "8.94"),
]


@pytest.mark.parametrize("quota,coef,stake", QUOTE_TABLE)
def test_quote_table(quota, coef, stake):
    assert calc.coef_quota(quota).quantize(E("0.001")) == E(coef)
    assert calc.quota_stake("1000.00", 2, quota) == E(stake)


def test_coefficient_floor_at_145():
    assert calc.coef_quota("1.20") == calc.coef_quota("1.45") < 1
    assert calc.coef_quota("1.00") == calc.coef_quota("1.45")  # quota non valida: mai oltre


FINAL = [  # cassa di riferimento, massimo, calo atteso, coefficiente calo, quota, stake (collaudo finale)
    ("961.01", "1000.80", "3.98", "1", "1.36", "18.12"),
    ("961.01", "1000.80", "3.98", "1", "1.33", "18.12"),
    ("961.01", "1000.80", "3.98", "1", "2.00", "12.16"),
    ("961.01", "1000.80", "3.98", "1", "1.25", "18.12"),
    ("952.83", "1000.00", "4.72", "1", "1.40", "17.97"),
    ("940.00", "1000.00", "6.00", "0.75", "1.40", "13.29"),
    ("895.00", "1000.00", "10.50", "0.50", "1.30", "8.44"),
    ("1000.00", "1000.00", "0.00", "1", "3.00", "8.94"),
]


@pytest.mark.parametrize("ref,peak,calo,coef,quota,stake", FINAL)
def test_final_collaudo(ref, peak, calo, coef, quota, stake):
    c = calc.calo_pct(peak, ref)
    assert c == E(calo)
    assert calc.coef_calo(c) == E(coef)
    assert calc.quota_stake(ref, 2, quota, calc.coef_calo(c)) == E(stake)


def test_calo_thresholds():
    assert calc.coef_calo("4.99") == 1
    assert calc.coef_calo("5.00") == E("0.75")
    assert calc.coef_calo("9.99") == E("0.75")
    assert calc.coef_calo("10.00") == E("0.50")
    assert calc.coef_calo("19.00") == E("0.50")
    assert calc.calo_pct("1000.00", "1010.00") == E("0.00")  # sopra il massimo: niente calo


def test_card_examples_and_texts():
    # carta «Prossima puntata» a cassa 961,01: 18,12 fino a 1,45; a 2,00 12,16
    assert [calc.quota_stake("961.01", 2, q) for q in ("1.45", "1.30", "2.00")] == [E("18.12"), E("18.12"), E("12.16")]
    # Registro: «… a 1,36 (18,12 €: 2% × coeff. quota 0,943 × calo 1)»
    assert calc.stake_formula(E("2.00"), calc.coef_quota("1.36"), 1) == "2% × coeff. quota 0,943 × calo 1"
    assert calc.stake_formula(2, calc.coef_quota("1.25"), E("0.75")) == "2% × coeff. quota 0,943 × calo 0,75"
    assert calc.stake_formula(2, calc.coef_quota("1.60"), E("0.50")) == "2% × coeff. quota 0,816 × calo 0,50"


def test_day_cap():
    assert calc.day_cap("961.01") == E("115.32")
    assert E("19.22") * 6 <= calc.day_cap("961.01")  # sei da 19,22 toccano il tetto: entrano
    assert E("19.22") * 7 > calc.day_cap("961.01")  # la settima no


def test_peak_is_end_of_day_not_per_play():
    """Risposta 2: le giocate vere di Giovanni del 6/12. Dopo la Kayserispor e le due vinte delle 14:30 la cassa
    tocca 1.020,80 a meta' giornata, ma a fine giornata e' 1.000,80: il massimo e' 1.000,80, il calo 3,98%."""
    d6, d7 = date(2026, 12, 6), date(2026, 12, 7)
    rows = [
        calc.Row(day=d6, stake=E("20"), profit=E("6")),
        calc.Row(day=d6, stake=E("20"), profit=E("6")),
        calc.Row(day=d6, stake=E("20"), profit=E("8.8")),
        calc.Row(day=d6, stake=E("20"), profit=E("-20")),
        calc.Row(day=d7, stake=E("19.896"), profit=E("-19.896")),
        calc.Row(day=d7, stake=E("19.896"), profit=E("-19.896")),
        calc.Row(day=d7, stake=E("19.896")),  # rinviata, ancora aperta
    ]
    peak = calc.calo_peak("1000.00", "1000.00", rows)
    assert peak == E("1000.80")
    ref = calc.q2(calc.bank_now("1000.00", rows))
    assert ref == E("961.01")
    assert calc.calo_pct(peak, ref) == E("3.98")
    assert calc.quota_stake(ref, 2, "1.36", calc.coef_calo(calc.calo_pct(peak, ref))) == E("18.12")


# --- flusso sul database ------------------------------------------------------------------------------------------

NOW = datetime(2026, 12, 8, 7, 0, tzinfo=timezone.utc)  # 8/12 alle 8 ora italiana


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for m in (AppUser, AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystSetting, AnalystProgression, AnalystProgressionEntry, AnalystProgressionMonth, AnalystProgressionLog, AnalystSegniProgression, AnalystSegniEntry, AnalystSegniLog, AnalystPaperBank, AnalystCapitalMove):
        m.__table__.create(engine)
    s = sessionmaker(bind=engine, expire_on_commit=False)()
    s.add_all([
        AppUser(id=1, email="admin@x.it", first_name="Ada", last_name="Admin", role="admin", password_hash="x", must_change_password=False, is_active=True),
        AppUser(id=2, email="gio@x.it", first_name="Giovanni", last_name="Prova", role="user", tabs_json=["diario-analisi"], password_hash="x", must_change_password=False, is_active=True),
    ])
    s.commit()
    yield s
    s.close()


_ids = iter(range(1, 10_000))


def entry(db, *, kickoff=NOW + timedelta(hours=6), quota=1.40, outcome="pending", fixture=None, home=None, away="Ospite", **kw):
    gid = next(_ids)
    e = AnalystEntry(
        id=gid, user_id=2, match_date=calc.rome_day(kickoff), kickoff=kickoff, league_name="Serie B", country_name="Italy",
        home_team=home or f"Casa {gid}", away_team=away, source="tabella", market_key="OVER_1_5", market_label="Over 1,5",
        quota=quota, outcome=outcome, is_exception=False, answers_json={}, provider_fixture_id=fixture or 500_000 + gid, **kw,
    )
    db.add(e)
    db.commit()
    return e


def opened(db, bank="961.01", pct=2):
    return pdb.open_progression(db, 2, bank, pct, 1, NOW - timedelta(hours=1))


def test_add_uses_reference_bank_quota_and_calo(db):
    prog = opened(db)
    e = entry(db, quota=1.36, home="Benevento", away="Padova")
    chk = pdb.check_entry(db, prog, e, NOW)
    assert chk["reference_bank"] == "961.01" and chk["stake"] == "18.12"
    assert chk["stake_coef_calo"] == "1.00" and chk["calo_pct"] == "0.00" and chk["calo_peak"] == "961.01"
    assert chk["stake_formula"] == "2% × coeff. quota 0,943 × calo 1"
    # 17/12/2026: in coda il tetto di giocate al giorno dell'analista (qui nessun tetto: passa)
    assert [c["key"] for c in chk["checks"]] == ["not_started", "admitted", "rules", "exposure", "stop", "one_per_match", "day_cap", "day_count"]
    pdb.add_entry(db, prog, e, 2, NOW)
    pe = db.execute(select(AnalystProgressionEntry)).scalar_one()
    assert pe.stake == E("18.12") and pe.bank_morning == E("961.01")
    assert pe.coef_calo == E("1.00") and pe.calo_pct == E("0.00")
    lg = db.execute(select(AnalystProgressionLog.detail).where(AnalystProgressionLog.action == "aggiunta")).scalar_one()
    assert lg == "Giovanni Prova mette in progressione Benevento – Padova, Over 1,5 a 1,36 (18,12 €: 2% × coeff. quota 0,943 × calo 1)."
    # la carta usa la stessa cassa di riferimento del salvataggio (punto 1)
    # 12/12/2026: con 18,12 in gioco la prossima puntata parte dalla cassa disponibile 942,89; i tetti restano sulla chiusa
    s = pdb.detail(db, prog, NOW)["progression"]
    assert s["bank_now"] == "961.01" and s["bank_available"] == "942.89" and s["reference_bank"] == "942.89"
    assert s["next_stake"] == "17.78"
    assert s["next_stake_formula"] == "2% × coeff. fino a quota 1,45 × calo 1 = 17,78 €"
    assert s["next_stake_examples"] == [
        {"quota": "1.30", "stake": "17.78"}, {"quota": "1.40", "stake": "17.78"}, {"quota": "1.45", "stake": "17.78"}, {"quota": "2.00", "stake": "11.93"},
    ]
    assert s["day_cap"] == "115.32" and s["day_cap_pct"] == "12" and s["exposure_cap"] == "96.10"
    # stessa cifra dall'anteprima del modulo «Aggiungi al diario»
    assert pdb.stake_preview(db, prog, "1.40", NOW)["stake"] == "17.78"


def test_calo_reduces_stake_and_hwm_untouched(db):
    prog = opened(db, bank="1000.00")
    for _ in range(3):
        e = entry(db, kickoff=NOW + timedelta(hours=2))
        pdb.add_entry(db, prog, e, 2, NOW)
    for pe, e in pdb._rows(db, prog):
        pe.stake = E("20.00")  # il collaudo ha tre puntate uguali (dal 12/12 la seconda e la terza calano un po')
        e.outcome = "lost"
    db.commit()
    pdb.settle_rows(db, prog, NOW + timedelta(hours=5))
    db.commit()
    # 3 perse da 20: cassa 940, massimo 1.000, calo 6% -> × 0,75 -> 13,29
    s = pdb.detail(db, prog, NOW + timedelta(hours=5))["progression"]
    assert s["reference_bank"] == "940.00" and s["calo_peak"] == "1000.00" and s["calo_pct"] == "6.00" and s["stake_coef_calo"] == "0.75"
    assert s["next_stake"] == "13.29"
    assert s["hwm"] == "1000.00"  # hwm resta la soglia dei compensi
    e = entry(db, kickoff=NOW + timedelta(hours=10))
    out = pdb.add_entry(db, prog, e, 2, NOW + timedelta(hours=5))
    assert out["stake"] == "13.29" and out["stake_formula"] == "2% × coeff. quota 0,943 × calo 0,75"


def test_peak_rises_above_hwm_without_touching_it(db):
    prog = opened(db, bank="1000.00")
    e = entry(db, kickoff=NOW + timedelta(hours=2), quota=3.00)
    pdb.add_entry(db, prog, e, 2, NOW)  # 8,94 a 3,00
    e.outcome = "won"
    db.commit()
    pdb.settle_rows(db, prog, NOW + timedelta(hours=5))
    db.commit()
    s = pdb.detail(db, prog, NOW + timedelta(hours=5))["progression"]
    assert s["calo_peak"] == "1017.88" and s["hwm"] == "1000.00" and s["calo_pct"] == "0.00"
    assert db.get(AnalystProgression, prog.id).hwm == E("1000.00")


def test_peak_restarts_after_payout(db):
    """Risposta 1: dopo un prelievo il massimo riparte dalla cassa del mese dopo (il prelievo non e' un calo). Dal
    30/12/2026 il prelievo c'e' solo con «Riporta a 1.000 €»: di suo la cassa continua."""
    from app.services.analyst import capital

    prog = opened(db, bank="1000.00", pct=1)
    e = entry(db, kickoff=NOW + timedelta(hours=2), quota=3.00)
    pdb.add_entry(db, prog, e, 2, NOW)  # 1% a 3,00: 4,47; vinta +8,94
    e.outcome = "won"
    db.commit()
    jan = datetime(2027, 1, 1, 0, 5, tzinfo=timezone.utc)
    pdb.ensure_month_closes(db, jan)
    db.refresh(prog)
    m = db.execute(select(AnalystProgressionMonth)).scalar_one()
    assert m.end_bank == E("1008.94") and m.distributable == E("0.00") and m.next_bank == E("1008.94")
    s = pdb.detail(db, prog, jan)["progression"]
    assert s["calo_peak"] == "1008.94" and s["calo_pct"] == "0.00"
    capital.choose(db, prog, capital.BRING_BACK, 1, jan)
    db.refresh(m)
    assert m.distributable == E("8.94") and m.next_bank == E("1000.00")
    s = pdb.detail(db, prog, jan)["progression"]
    assert s["calo_peak"] == "1000.00" and s["calo_pct"] == "0.00"


def test_peak_carries_after_loss_month(db):
    prog = opened(db, bank="1000.00")
    for _ in range(3):
        pdb.add_entry(db, prog, entry(db, kickoff=NOW + timedelta(hours=2)), 2, NOW)
    for pe, e in pdb._rows(db, prog):
        pe.stake = E("20.00")
        e.outcome = "lost"
    db.commit()
    jan = datetime(2027, 1, 1, 0, 5, tzinfo=timezone.utc)
    pdb.ensure_month_closes(db, jan)
    db.refresh(prog)
    s = pdb.detail(db, prog, jan)["progression"]
    # gennaio parte da 940: niente prelievo, il massimo resta 1.000 e lo stake resta ridotto
    assert s["month_start_bank"] == "940.00" and s["calo_peak"] == "1000.00" and s["stake_coef_calo"] == "0.75"


def test_one_play_per_match(db):
    prog = opened(db)
    first = entry(db, fixture=1601649, home="Vicenza Virtus", away="Mantova")
    pdb.add_entry(db, prog, first, 2, NOW)
    second = entry(db, fixture=1601649, home="Vicenza Virtus", away="Mantova", quota=1.33)
    chk = pdb.check_entry(db, prog, second, NOW)
    bad = {c["key"]: c for c in chk["checks"]}["one_per_match"]
    assert not chk["ok"] and not bad["ok"] and bad["reason"] == "già una giocata su questa partita"
    with pytest.raises(pdb.ProgressionError) as err:
        pdb.add_entry(db, prog, second, 2, NOW)
    assert "già una giocata su questa partita" in err.value.detail
    # la giocata resta nel Diario
    assert db.get(AnalystEntry, second.id) is not None
    # tolta la prima (prima del via), la seconda puo' entrare
    pdb.remove_entry(db, prog, first.id, "cambio di segno", 2, NOW)
    pdb.add_entry(db, prog, second, 2, NOW)


def _no_exposure_cap(db):
    """Tetto di esposizione tolto solo nel test (l'amministratore puo' andare da 10% a 20%): scritto direttamente."""
    row = db.get(AnalystSetting, calc.RULES_KEY)
    value = {**pdb.load_rules(db), "exposure_cap_pct": "100"}
    if row is None:
        db.add(AnalystSetting(key=calc.RULES_KEY, value_json=value, updated_by=None))
    else:
        row.value_json = value
    db.commit()


def _same_stakes(db, prog, stake="19.22"):
    """Le puntate del collaudo di Giovanni (7/12): tutte uguali, come sulla cassa chiusa."""
    for pe, _ in pdb._rows(db, prog):
        pe.stake = E(stake)
    db.commit()


def test_day_cap_reached_not_exceeded(db):
    prog = opened(db)
    _no_exposure_cap(db)  # isola il tetto del giorno
    for _ in range(6):
        pdb.add_entry(db, prog, entry(db), 2, NOW)
    _same_stakes(db, prog)  # 6 x 19,22 = 115,32: tocca il tetto
    chk = pdb.check_entry(db, prog, entry(db), NOW)
    day = {c["key"]: c for c in chk["checks"]}["day_cap"]
    # 12/12/2026: la settima parte dalla cassa disponibile (961,01 - 115,32 = 845,69 -> 15,95); il tetto resta sulla chiusa
    assert chk["day_stake_total"] == "115.32" and chk["day_stake_after"] == "131.27" and chk["day_cap"] == "115.32"
    assert not day["ok"] and day["reason"] == "tetto del giorno 12%"
    # un altro giorno ha il suo tetto
    tomorrow = entry(db, kickoff=NOW + timedelta(days=1, hours=6))
    assert {c["key"]: c for c in pdb.check_entry(db, prog, tomorrow, NOW)["checks"]}["day_cap"]["ok"]


def test_void_frees_day_cap_at_once(db):
    prog = opened(db)
    _no_exposure_cap(db)
    plays = [entry(db) for _ in range(6)]
    for e in plays:
        pdb.add_entry(db, prog, e, 2, NOW)
    _same_stakes(db, prog)
    plays[0].outcome = "void"  # gara nulla: lo stake si libera subito
    db.commit()
    pdb.settle_rows(db, prog, NOW)
    db.commit()
    assert pdb.check_entry(db, prog, entry(db), NOW)["ok"]


def test_both_caps_give_both_reasons(db):
    prog = opened(db)  # esposizione 10% = 96,10
    plays = [entry(db) for _ in range(5)]
    for e in plays:
        pdb.add_entry(db, prog, e, 2, NOW)
    _same_stakes(db, prog, "20.00")  # 5 x 20,00 = 100,00
    # la sesta (16,24 sulla cassa disponibile 861,01) supera esposizione (116,24 > 96,10) e giorno (116,24 > 115,32)
    with pytest.raises(pdb.ProgressionError) as err:
        pdb.add_entry(db, prog, entry(db, quota=1.25), 2, NOW)
    assert "tetto del 10% della cassa" in err.value.detail and "tetto del giorno 12%" in err.value.detail


def test_saved_stakes_never_recalculated(db):
    prog = opened(db)
    e = entry(db)
    pdb.add_entry(db, prog, e, 2, NOW)
    pe = db.execute(select(AnalystProgressionEntry)).scalar_one()
    # una riga salvata prima (senza coefficienti) resta com'e' e non mostra il calcolo
    pe.coef_quota = None
    pe.coef_calo = None
    pe.stake = E("19.22")
    db.commit()
    row = pdb.detail(db, prog, NOW)["rows"][0]
    assert row["stake"] == "19.22" and row["stake_formula"] is None and row["reference_bank"] == "961.01"


def test_admin_changes_stake_with_reason(db):
    prog = opened(db)
    e = entry(db, quota=1.36, stake=20.26)
    pdb.add_entry(db, prog, e, 2, NOW)
    with pytest.raises(pdb.ProgressionError):
        pdb.set_stake(db, prog, e.id, "15", "no", 1, NOW)  # motivo troppo corto
    pdb.set_stake(db, prog, e.id, "15,00".replace(",", "."), "limite del bookmaker", 1, NOW)
    pe = db.execute(select(AnalystProgressionEntry)).scalar_one()
    assert pe.stake == E("15.00") and pe.stake_note == "limite del bookmaker"
    assert db.get(AnalystEntry, e.id).stake == 15.0
    lg = db.execute(select(AnalystProgressionLog.detail).where(AnalystProgressionLog.action == "stake")).scalar_one()
    assert lg == f"Stake di {e.home_team} – Ospite, Over 1,5 cambiato dall'amministratore: 18,12 € → 15,00 €. Motivo: limite del bookmaker"
    row = pdb.detail(db, prog, NOW)["rows"][0]
    assert row["stake_note"] == "limite del bookmaker"
    # chiusa: non si cambia piu'
    e.outcome = "won"
    db.commit()
    pdb.settle_rows(db, prog, NOW)
    db.commit()
    with pytest.raises(pdb.ProgressionError) as err:
        pdb.set_stake(db, prog, e.id, "10", "ripensamento tardivo", 1, NOW)
    assert err.value.status == 409


def test_admin_route_only(db):
    from fastapi import HTTPException

    from app.core.user_auth import Principal
    from app.routes.analyst_progression import set_stake

    prog = opened(db)
    e = entry(db)
    pdb.add_entry(db, prog, e, 2, NOW)
    gio = Principal(kind="user", is_admin=False, user=db.get(AppUser, 2))
    with pytest.raises(HTTPException) as err:
        set_stake(prog.id, e.id, {"stake": "10", "reason": "prova motivo"}, gio, db)
    assert err.value.status_code == 403
