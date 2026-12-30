"""Progressioni Segni X e X PT, etichetta «SOTTO 1,45», tetto del giorno, «Cassa dopo» in ordine di chiusura.

Collaudo del prompt del 16/12/2026 e delle risposte di Giovanni del 17/12/2026 (docs/regole/REGOLE_16DIC_2026.md):
esempi delle immagini 3 e 4, stop del ciclo a +40 / -60, stop generale a 700, tetto 10% (cassa 100 -> 10,00),
esposizione 96 + 6 al 10% e al 20% (21% rifiutato), 4 X insieme con la stessa puntata, blocchi (X 2,95, X PT 2,00,
gara iniziata; X PT 2,01 accettata), 1,44 etichettata e 1,45 no, 1,44 vinta con 10 € = +4,40 € in «sotto 1,45»,
tetto di 5 giocate al giorno con la sesta solo come eccezione, una giocata in una sola progressione.
"""

from __future__ import annotations

import dataclasses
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
from app.models.analyst_segni import AnalystSegniEntry, AnalystSegniLog, AnalystSegniProgression
from app.models.app_user import AppUser
from app.services.analyst import day_limits
from app.services.analyst import progression as calc
from app.services.analyst import progression_db as pdb
from app.services.analyst import segni as S
from app.services.analyst import segni_db as sdb
from app.services.analyst.journal import is_low_quota
from app.services.analyst.progression_db import ProgressionError
from app.services.analyst.report_16dic import quota_145

E = Decimal
T0 = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


def plays(rows, start=T0):
    """(quota, puntata, esito) -> giocate chiuse una ogni ora, nell'ordine dato."""
    return [
        S.Play(id=i, stake=E(st), quota=E(q), outcome=o, closed_at=start + timedelta(hours=i), kickoff=start + timedelta(hours=i) - timedelta(minutes=95))
        for i, (q, st, o) in enumerate(rows, start=1)
    ]


# --- immagine 3: Segni X -----------------------------------------------------------------------------------------

IMG3 = [  # quota, puntata, esito, cassa dopo, prossima dopo
    ("3.10", "4.00", "lost", "996.00", "6.00"),
    ("3.20", "6.00", "lost", "990.00", "8.00"),
    ("3.25", "8.00", "won", "1008.00", "7.00"),
    ("3.10", "7.00", "lost", "1001.00", "9.00"),
    ("3.40", "9.00", "void", "1001.00", "9.00"),
    ("3.30", "9.00", "lost", "992.00", "11.00"),
    ("3.00", "11.00", "won", "1014.00", "10.00"),
    ("3.20", "10.00", "won", "1036.00", "9.00"),
    ("3.50", "9.00", "lost", "1027.00", "11.00"),
    ("3.15", "11.00", "lost", "1016.00", "13.00"),
    ("3.20", "13.00", "lost", "1003.00", None),  # decima gara chiusa: fine ciclo
]


def test_image3_cycle_one_and_chain():
    st = S.replay("1000", plays([(q, s, o) for q, s, o, _, _ in IMG3]))
    for i, (_, stake, _, bank, nxt) in enumerate(IMG3, start=1):
        res = st.plays[i]
        assert res.bank_after == E(bank), f"Gara {i}"
        if nxt is not None:
            assert res.next_after == E(nxt), f"Gara {i}"
    assert st.plays[11].cycle_closed == S.REASON_GAMES
    assert st.plays[5].cycle == 1 and st.plays[11].cycle == 1
    (c1,) = st.cycles
    assert (c1.games, c1.won, c1.lost, c1.void) == (10, 3, 7, 1)
    assert c1.pnl == E("3.00") and c1.bank_end == E("1003.00")
    # ciclo 2: base 0,4% di 1.003,00 = 4,01 (meta' 2,01, quarto 1,00)
    assert st.bank == E("1003.00")
    assert (st.current.number, st.current.base, st.current.half, st.current.quarter) == (2, E("4.01"), E("2.01"), E("1.00"))
    assert S.next_stake(st) == E("4.01")


def test_image3_game12_cycle_two():
    rows = [(q, s, o) for q, s, o, _, _ in IMG3] + [("3.30", "4.01", "won")]
    st = S.replay("1000", plays(rows))
    assert st.plays[12].profit == E("9.22")
    assert st.plays[12].cycle == 2
    assert st.bank == E("1012.22")
    assert S.next_stake(st) == E("4.01")  # dopo una vinta mai sotto la base


# --- immagine 4: Segni X PT --------------------------------------------------------------------------------------

IMG4 = [
    ("2.10", "4.00", "lost", "-4.00", "996.00", "6.00"),
    ("2.30", "6.00", "won", "7.80", "1003.80", "5.00"),
    ("2.05", "5.00", "lost", "-5.00", "998.80", "7.00"),
    ("2.20", "7.00", "lost", "-7.00", "991.80", "9.00"),
    ("2.15", "9.00", "lost", "-9.00", "982.80", "11.00"),
    ("2.40", "11.00", "won", "15.40", "998.20", "10.00"),
    ("2.25", "10.00", "won", "12.50", "1010.70", "9.00"),
]


def test_image4_xpt():
    st = S.replay("1000", plays([(q, s, o) for q, s, o, _, _, _ in IMG4]))
    for i, (_, _, _, profit, bank, nxt) in enumerate(IMG4, start=1):
        assert st.plays[i].profit == E(profit), f"Gara {i}"
        assert st.plays[i].bank_after == E(bank), f"Gara {i}"
        assert st.plays[i].next_after == E(nxt), f"Gara {i}"
    assert st.bank == E("1010.70") and st.current.pnl == E("10.70") and not st.cycles
    assert S.next_stake(st) == E("9.00")


# --- stop, tetto, esposizione, ordine di chiusura -------------------------------------------------------------------


def test_cycle_figures_and_stops():
    c = S.new_cycle(1, "1000", None)
    assert (c.cycle_bank, c.base, c.half, c.quarter, c.stop_win, c.stop_loss) == (E("200.00"), E("4.00"), E("2.00"), E("1.00"), E("40.00"), E("60.00"))
    # +40: una vinta da 4 a 11,00 -> +40,00 -> stop win
    st = S.replay("1000", plays([("11.00", "4.00", "won")]))
    assert st.cycles[0].reason == S.REASON_WIN and st.current.number == 2
    # -60: perse 4, 6, 8, 10, 12 = -40; poi 14 -> -54; poi 16 -> -70 <= -60 -> stop loss alla settima
    losing = [("3.10", s, "lost") for s in ("4.00", "6.00", "8.00", "10.00", "12.00", "14.00", "16.00")]
    st = S.replay("1000", plays(losing))
    assert [c.reason for c in st.cycles] == [S.REASON_LOSS]
    assert st.plays[6].cycle_closed is None and st.plays[7].cycle_closed == S.REASON_LOSS
    # esattamente -60 chiude il ciclo
    st = S.replay("1000", plays([("3.10", "60.00", "lost")]))
    assert st.cycles[0].reason == S.REASON_LOSS


def test_general_stop_pause_at_700():
    assert S.general_stop_level("1000") == E("700.00")
    st = S.replay("1000", plays([("3.10", "299.99", "lost")]))
    assert st.bank == E("700.01") and not S.is_paused(st, False, None)
    st = S.replay("1000", plays([("3.10", "300.00", "lost")]))
    assert st.bank == E("700.00") and S.is_paused(st, False, None)
    # l'amministratore conferma la ripartenza dopo lo stop: riparte
    assert not S.is_paused(st, False, T0 + timedelta(days=1))
    # pausa a mano
    st = S.replay("1000", [])
    assert S.is_paused(st, True, None)


def test_stake_cap_10pct():
    st = S.replay("100", [])
    st.current = dataclasses.replace(st.current, next_stake=E("12.00"))
    assert S.next_stake(st) == E("10.00")


def test_exposure():
    assert not S.exposure_ok("1000", 10, "96", "6")  # 102 > 100
    assert S.exposure_ok("1000", 20, "96", "6")
    assert S.exposure_ok("1000", 10, "94", "6")  # 100 = limite: entra
    assert all(S.exposure_valid(x) for x in (10, 12, 15, 18, 20))
    assert not S.exposure_valid(21) and not S.exposure_valid(25) and not S.exposure_valid(9)
    assert S.exposure_valid(E("10.00")) and S.fmt_pct(E("10.00")) == "10" and S.fmt_pct(E("12.50")) == "12.5"


def test_quota_minimum():
    assert not S.quota_ok(S.KIND_X, "2.95") and S.quota_ok(S.KIND_X, "3.00")
    assert not S.quota_ok(S.KIND_XPT, "2.00") and S.quota_ok(S.KIND_XPT, "2.01")


def test_chain_follows_close_order_not_insert_order():
    """Risposta 1 del 17/12: la catena segue l'ordine di chiusura; stesso minuto -> conta l'ora d'inizio."""
    a = S.Play(id=1, stake=E("4"), quota=E("3.2"), outcome="won", closed_at=T0 + timedelta(minutes=30, seconds=50), kickoff=T0, added_at=T0)
    b = S.Play(id=2, stake=E("4"), quota=E("3.2"), outcome="lost", closed_at=T0 + timedelta(minutes=30, seconds=5), kickoff=T0 - timedelta(hours=1), added_at=T0 + timedelta(seconds=1))
    st = S.replay("1000", [a, b])
    assert st.plays[2].order == 1 and st.plays[1].order == 2  # stesso minuto: b e' iniziata prima
    assert st.plays[2].next_after == E("6.00") and st.plays[1].next_after == E("5.00")


# --- «Cassa dopo» delle progressioni del 05/12 in ordine di chiusura (Capitolo 3) -----------------------------------


def test_running_banks_close_order_same_final():
    d = date(2026, 12, 18)
    rows = [
        calc.Row(day=d, stake=E("10"), profit=E("5"), kickoff=T0, settled_at=T0 + timedelta(hours=3)),
        calc.Row(day=d, stake=E("10"), profit=E("-10"), kickoff=T0 + timedelta(hours=1), settled_at=T0 + timedelta(hours=2)),
        calc.Row(day=d, stake=E("10"), profit=None, kickoff=T0 + timedelta(hours=2)),
    ]
    out = calc.running_banks("1000", rows)
    assert out == [E("995.000000"), E("990.000000"), None]  # la seconda chiude prima
    assert out[0] == E("1000") + E("5") - E("10")  # cassa finale uguale: cambia solo l'ordine


# --- «SOTTO 1,45» e il report (Capitolo 2) ------------------------------------------------------------------------


def test_low_quota_label():
    assert is_low_quota(1.40) and is_low_quota("1.44") and is_low_quota(1.444)
    assert not is_low_quota(1.45) and not is_low_quota(1.446) and not is_low_quota(None)


def test_report_quota_145():
    won = AnalystEntry(id=1, user_id=2, match_date=date(2026, 12, 18), market_key="1X", market_label="1X", quota=1.44, outcome="won", profit_units=0.44)
    other = AnalystEntry(id=2, user_id=2, match_date=date(2026, 12, 18), market_key="OVER_1_5", market_label="Over 1,5", quota=1.50, outcome="lost", profit_units=-1.0)
    rows = quota_145([won, other], {1: (10.0, 4.40)}, {2: "Cristian Siriano"})
    sotto, sopra = rows
    assert (sotto["band"], sotto["label"], sotto["entries"], sotto["won"], sotto["profit"], sotto["profit_units"]) == ("sotto", "Giocate sotto 1,45", 1, 1, 4.4, 0.44)
    assert (sopra["band"], sopra["entries"], sopra["lost"], sopra["profit_units"]) == ("sopra", 1, 1, -1.0)


# --- flusso sul database ------------------------------------------------------------------------------------------

NOW = datetime(2026, 12, 18, 8, 0, tzinfo=timezone.utc)  # 18/12 alle 9 ora italiana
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


def entry(db, *, market="DRAW", quota=3.10, kickoff=NOW + timedelta(hours=8), outcome="pending", **kw):
    gid = next(_ids)
    label = {"DRAW": "X", "DRAW_PT": "X PT"}.get(market, market)
    e = AnalystEntry(
        id=gid, user_id=2, match_date=calc.rome_day(kickoff), kickoff=kickoff, league_name="Serie B", country_name="Italy",
        home_team=f"Casa {gid}", away_team="Ospite", source="tabella", market_key=market, market_label=label, quota=quota,
        bookmaker="Bet365", outcome=outcome, is_exception=False, answers_json={}, provider_fixture_id=700_000 + gid, **kw,
    )
    db.add(e)
    db.commit()
    return e


def opened(db, kind=S.KIND_X, bank="1000"):
    """Cassa unica (20/12/2026): le Segni usano la cassa della progressione normale, che qui si apre con «bank»."""
    from app.services.analyst import cassa_unica as cu

    if cu.normal_progression(db, 2) is None:
        pdb.open_progression(db, 2, bank, 2, 1, NOW - timedelta(days=1))
    return sdb.open_progression(db, 2, kind, bank, 1, NOW - timedelta(days=1))


def settle(db, e, outcome, at):
    e.outcome = outcome
    e.settled_at = at
    db.commit()
    sdb.sync(db, None, at)
    db.commit()


def test_open_modes_and_one_per_kind(db):
    px = opened(db)
    ppt = opened(db, S.KIND_XPT)
    assert px.mode == S.MODE_REAL and ppt.mode == S.MODE_REAL  # dal 20/12/2026 anche la X PT a soldi veri
    with pytest.raises(ProgressionError):
        opened(db)
    d = sdb.detail(db, px, NOW)
    assert (d["bank"], d["next_stake"], d["cycle"]["cycle_bank"], d["cycle"]["base"], d["exposure_pct"]) == ("1000.00", "4.00", "200.00", "4.00", "10")


def test_blocks(db):
    px, ppt = opened(db), opened(db, S.KIND_XPT)
    chk = sdb.check_entry(db, px, entry(db, quota=2.95), NOW)
    assert not chk["ok"] and next(c for c in chk["checks"] if c["key"] == "quota")["reason"] == "sotto la quota minima"
    chk = sdb.check_entry(db, ppt, entry(db, market="DRAW_PT", quota=2.00), NOW)
    assert not chk["ok"] and next(c for c in chk["checks"] if c["key"] == "quota")["reason"] == "sotto la quota minima"
    started = entry(db, quota=3.20, kickoff=NOW - timedelta(minutes=5))
    with pytest.raises(ProgressionError):
        sdb.add_entry(db, px, started, 2, NOW)
    ok = sdb.add_entry(db, ppt, entry(db, market="DRAW_PT", quota=2.01), 2, NOW)
    assert ok["stake"] == "4.00" and ok["mode"] == S.MODE_REAL
    # segno sbagliato
    chk = sdb.check_entry(db, px, entry(db, market="DRAW_PT", quota=3.10), NOW)
    assert not next(c for c in chk["checks"] if c["key"] == "market")["ok"]


def test_four_x_same_time_same_stake_and_one_per_match(db):
    px = opened(db)
    ko = NOW + timedelta(hours=10)
    stakes = [sdb.add_entry(db, px, entry(db, quota=3.10 + i / 10, kickoff=ko), 2, NOW + timedelta(minutes=i))["stake"] for i in range(4)]
    assert stakes == ["4.00"] * 4
    d = sdb.detail(db, px, NOW)
    assert d["in_play"] == "16.00" and d["open"] == 4
    # stessa partita di una gia' in progressione: no
    first = db.execute(select(AnalystEntry).order_by(AnalystEntry.id.desc())).scalars().first()
    twin = entry(db, quota=3.40, kickoff=ko)
    twin.provider_fixture_id = first.provider_fixture_id
    db.commit()
    chk = sdb.check_entry(db, px, twin, NOW)
    assert not next(c for c in chk["checks"] if c["key"] == "one_per_match")["ok"]


def test_exposure_on_db_and_admin_options(db):
    px = opened(db, bank="100")  # base 0,40: in gioco 25 righe = 10,00 = 10% di 100
    for i in range(25):
        sdb.add_entry(db, px, entry(db, kickoff=NOW + timedelta(hours=6, minutes=i)), 2, NOW)
    chk = sdb.check_entry(db, px, entry(db), NOW)
    assert next(c for c in chk["checks"] if c["key"] == "exposure")["reason"] == "esposizione al limite"
    # cassa unica (20/12/2026): l'esposizione e' quella delle regole delle progressioni, non piu' della Segni
    with pytest.raises(ProgressionError):
        sdb.set_exposure(db, px, 20, 1, NOW)
    pdb.save_rules(db, {**pdb.load_rules(db), "exposure_cap_pct": "20"}, 1, NOW)
    assert sdb.check_entry(db, px, entry(db), NOW)["ok"]


def test_settle_moves_chain_and_cassa(db):
    px = opened(db)
    e1 = entry(db, kickoff=NOW + timedelta(hours=2))
    sdb.add_entry(db, px, e1, 2, NOW)
    settle(db, e1, "lost", NOW + timedelta(hours=4))
    d = sdb.detail(db, px, NOW + timedelta(hours=4))
    assert (d["bank"], d["next_stake"], d["lost"]) == ("996.00", "6.00", 1)
    e2 = entry(db, quota=3.25, kickoff=NOW + timedelta(hours=6))
    assert sdb.add_entry(db, px, e2, 2, NOW + timedelta(hours=5))["stake"] == "6.00"
    settle(db, e2, "won", NOW + timedelta(hours=8))
    d = sdb.detail(db, px, NOW + timedelta(hours=8))
    assert (d["bank"], d["next_stake"]) == ("1009.50", "5.00")
    assert [r["state"] for r in d["rows"]] == ["persa", "vinta"]
    # le puntate salvate non cambiano mai
    assert [str(pe.stake) for pe in db.execute(select(AnalystSegniEntry).order_by(AnalystSegniEntry.id)).scalars()] == ["4.00", "6.00"]


def test_pause_blocks_and_resume(db):
    px = opened(db)
    sdb.set_pause(db, px, "pause", 1, NOW)
    chk = sdb.check_entry(db, px, entry(db), NOW)
    assert not next(c for c in chk["checks"] if c["key"] == "paused")["ok"]
    sdb.set_pause(db, px, "resume", 1, NOW)
    assert sdb.check_entry(db, px, entry(db), NOW)["ok"]


def test_remove_before_kickoff_only(db):
    px = opened(db)
    e = entry(db)
    sdb.add_entry(db, px, e, 2, NOW)
    with pytest.raises(ProgressionError):
        sdb.remove_entry(db, px, e.id, "no", 2, NOW)  # motivo troppo corto
    sdb.remove_entry(db, px, e.id, "quota cambiata", 2, NOW)
    assert sdb.detail(db, px, NOW)["rows"] == []
    # di nuovo aggiungibile; dopo il via non si toglie piu'
    sdb.add_entry(db, px, e, 2, NOW)
    with pytest.raises(ProgressionError):
        sdb.remove_entry(db, px, e.id, "quota cambiata", 2, e.kickoff + timedelta(minutes=1))


def test_one_progression_only(db):
    from app.services.analyst import cassa_unica as cu

    px = opened(db)
    e = entry(db)
    sdb.add_entry(db, px, e, 2, NOW)
    prog = cu.normal_progression(db, 2)
    pre = pdb.preconditions(db, prog, e)
    assert pre is not None and "Segni" in pre


def test_day_cap_five_is_only_advice(db):
    """30/12/2026 (risposta 1 di Giovanni): oltre il tetto si salva lo stesso, senza motivo e senza eccezione."""
    day_limits.save(db, 2, 5, 1)
    db.commit()
    px = opened(db)
    ko = NOW + timedelta(hours=9)
    for i in range(5):
        sdb.add_entry(db, px, entry(db, kickoff=ko + timedelta(minutes=i)), 2, NOW)
    sixth = entry(db, kickoff=ko + timedelta(minutes=30))
    chk = sdb.check_entry(db, px, sixth, NOW)
    cap = next(c for c in chk["checks"] if c["key"] == "day_count")
    assert chk["ok"] and cap["ok"] and not cap["overridable"]
    assert "6ª giocata del giorno" in day_limits.check(db, 2, calc.rome_day(ko))["warning"]
    out = sdb.add_entry(db, px, sixth, 2, NOW)
    assert not out["is_exception"] and out["exception_reason"] is None
    # un altro giorno riparte da zero
    assert day_limits.check(db, 2, calc.rome_day(ko) + timedelta(days=1))["warning"] is None
    assert sdb.check_entry(db, px, entry(db, kickoff=ko + timedelta(days=1)), NOW)["ok"]


def test_day_cap_paper_does_not_count(db):
    day_limits.save(db, 2, 1, 1)
    db.commit()
    ppt = opened(db, S.KIND_XPT)
    sdb.set_mode(db, ppt, S.MODE_PAPER, 1, NOW)  # sulla carta (dal 20/12/2026 lo decide l'amministratore)
    ko = NOW + timedelta(hours=9)
    for i in range(3):
        sdb.add_entry(db, ppt, entry(db, market="DRAW_PT", quota=2.10, kickoff=ko + timedelta(minutes=i)), 2, NOW)
    assert day_limits.count_real(db, 2, calc.rome_day(ko)) == 0
    px = opened(db)
    assert sdb.check_entry(db, px, entry(db, kickoff=ko), NOW)["ok"]  # la prima con soldi veri


def test_no_cap_for_others(db):
    assert day_limits.limit_for(db, 2) is None
    chk = day_limits.check(db, 2, date(2026, 12, 18), None)
    assert chk["ok"] and chk["key"] == "day_count"


def test_entry_fields_for_diario(db):
    px = opened(db)
    low = entry(db, quota=2.95)
    good = entry(db, quota=3.10)
    other = entry(db, market="OVER_1_5", quota=1.40)
    sdb.add_entry(db, px, good, 2, NOW)
    f = sdb.entry_fields(db, [low, good, other], NOW)
    # 20/12/2026: le giocate salvate prima e mai messe in una progressione Segni non hanno stato (niente «Metti in»)
    assert f[low.id] is None and f[good.id]["state"] == "in" and f[good.id]["stake"] == "4.00"
    assert other.id not in f
    # X PT senza progressione attiva: None
    xpt = entry(db, market="DRAW_PT", quota=2.10)
    assert sdb.entry_fields(db, [xpt], NOW)[xpt.id] is None


def test_api_read_and_board(db):
    px = opened(db)
    sdb.add_entry(db, px, entry(db), 2, NOW)
    out = sdb.api_read(db, S.KIND_X, None, NOW)
    assert out["kind"] == "X" and len(out["progressions"]) == 1 and out["progressions"][0]["rows"][0]["stake"] == "4.00"
    assert sdb.api_read(db, S.KIND_XPT, None, NOW)["progressions"] == []
    board = sdb.board(db, 2, NOW)
    assert board["analysts"][0]["X"]["id"] == px.id and board["analysts"][0]["XPT"] is None


def test_routes_read_only_gets_and_add(db, monkeypatch):
    """Le due GET del CF (punto 7) e il flusso dell'analista dalle rotte: l'analista vede solo le sue."""
    from fastapi.testclient import TestClient

    from app.core.access_control import enforce_api_access
    from app.core.database import get_db
    from app.core.user_auth import KIND_USER, Principal
    from app.main import app
    from app.routes import analyst_segni as routes
    from app.routes.analyst_journal import journal_principal

    monkeypatch.setattr(routes, "settle_entries", lambda *a, **k: 0)
    monkeypatch.setattr(routes, "refresh_before_stake", lambda *a, **k: None)
    px = opened(db)
    e = entry(db, kickoff=datetime.now(timezone.utc) + timedelta(hours=5))
    analyst = db.get(AppUser, 2)
    app.dependency_overrides[enforce_api_access] = lambda: None
    app.dependency_overrides[journal_principal] = lambda: Principal(kind=KIND_USER, is_admin=False, user=analyst)
    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app)
        base = "/api/analyst-journal"
        chk = client.get(f"{base}/segni/X/check/{e.id}").json()
        assert chk["ok"] and chk["stake"] == "4.00"
        # 20/12/2026: non si aggiunge piu' a mano (entra da sola al salvataggio)
        assert client.post(f"{base}/segni/X/entries", json={"entry_id": e.id}).status_code == 410
        sdb.add_entry(db, px, e, 2, datetime.now(timezone.utc))
        x = client.get(f"{base}/progressioni-segni-x").json()
        assert x["kind"] == "X" and x["progressions"][0]["id"] == px.id and x["progressions"][0]["rows"][0]["entry_id"] == e.id
        assert client.get(f"{base}/progressioni-segni-xpt").json()["progressions"] == []
        board = client.get(f"{base}/segni").json()
        assert board["is_admin"] is False and "candidates" not in board
        # i comandi dell'amministratore no
        assert client.patch(f"{base}/segni/{px.id}/exposure", json={"pct": 20}).status_code == 403
        assert client.post(f"{base}/segni/{px.id}/pause").status_code == 403
    finally:
        app.dependency_overrides.clear()
