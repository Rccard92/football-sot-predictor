"""Chiusura in diretta delle giocate in progressione (06/12/2026).

Casi puri sulla decisione (gol al 10' con Over PT 0.5, VAR, intervallo, Under perso al gol di troppo, 1X2 solo a fine
partita, supplementari) e il flusso sul database: giro del cron con client finto, riga della progressione chiusa,
spazio liberato, ricontrollo del mattino che conferma o corregge.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(_type, _compiler, **_kw):  # noqa: ANN001 - le colonne JSONB di Today su sqlite di prova
    return "JSON"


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
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.services.analyst import live_settle as ls
from app.services.analyst import progression as calc
from app.services.analyst import progression_db as pdb

NOW = datetime(2026, 12, 6, 14, 0, tzinfo=timezone.utc)  # 15:00 ora italiana


def item(status, elapsed=None, goals=(0, 0), ht=None, ft=None, events=(), fid=1001, extra=None):
    return {
        "fixture": {"id": fid, "status": {"short": status, "elapsed": elapsed, "extra": extra}},
        "goals": {"home": goals[0], "away": goals[1]},
        "score": {
            "halftime": {"home": ht[0], "away": ht[1]} if ht else {"home": None, "away": None},
            "fulltime": {"home": ft[0], "away": ft[1]} if ft else {"home": None, "away": None},
        },
        "events": [
            {"time": {"elapsed": m, "extra": x}, "team": {"id": 1}, "type": "Goal", "detail": d}
            for (m, x, d) in events
        ],
    }


def goal(minute, extra=None, detail="Normal Goal"):
    return (minute, extra, detail)


def verdict(market, it, prev=None, now=NOW):
    return ls.decide(market, ls.snapshot(it, prev, now))


# --- decisione (funzioni pure) ------------------------------------------------------------------------------


def test_over_pt_won_at_tenth_minute_once_goal_is_confirmed():
    # gol al 10', controllo al 16': 6 minuti di gioco dopo il gol -> vinta in diretta
    assert verdict("OVER_PT_0_5", item("1H", 16, (1, 0), events=[goal(10)])) == ("won", "in_corso")


def test_fresh_goal_waits_for_var():
    # gol al 14', controllo al 16': troppo presto, si aspetta il giro dopo
    assert verdict("OVER_PT_0_5", item("1H", 16, (1, 0), events=[goal(14)])) == (None, None)


def test_goal_seen_five_minutes_earlier_counts_without_events():
    # campionato senza eventi: il punteggio 1-0 era gia' visto 10 minuti prima
    prev = {"at": (NOW - timedelta(minutes=10)).isoformat(), "total": 1, "status": "1H"}
    assert verdict("OVER_PT_0_5", item("1H", 30, (1, 0)), prev) == ("won", "in_corso")
    # visto solo ora, senza eventi: si aspetta
    assert verdict("OVER_PT_0_5", item("1H", 30, (1, 0))) == (None, None)


def test_var_cancelled_goal_is_not_counted():
    # l'evento del gol resta ma il punteggio e' tornato 0-0: nessun gol confermato
    assert verdict("OVER_PT_0_5", item("1H", 30, (0, 0), events=[goal(10)])) == (None, None)
    assert verdict("OVER_PT_0_5", item("1H", 30, (0, 0), events=[goal(10, detail="Missed Penalty")])) == (None, None)


def test_over_pt_lost_at_half_time_on_nil_nil():
    assert verdict("OVER_PT_0_5", item("HT", 45, (0, 0), ht=(0, 0))) == ("lost", "intervallo")
    # anche se il punteggio del primo tempo non e' ancora nel blocco score: all'intervallo vale il punteggio
    assert verdict("OVER_PT_0_5", item("HT", 45, (0, 0))) == ("lost", "intervallo")


def test_under_pt_lost_at_second_goal_and_won_at_half_time():
    assert verdict("UNDER_PT_1_5", item("1H", 38, (1, 1), events=[goal(12), goal(30)])) == ("lost", "in_corso")
    assert verdict("UNDER_PT_1_5", item("1H", 38, (1, 0), events=[goal(12)])) == (None, None)
    assert verdict("UNDER_PT_1_5", item("2H", 50, (2, 0), ht=(1, 0), events=[goal(12), goal(47)])) == ("won", "intervallo")


def test_draw_pt_decided_at_half_time():
    assert verdict("DRAW_PT", item("HT", 45, (1, 1), ht=(1, 1))) == ("won", "intervallo")
    assert verdict("DRAW_PT", item("1H", 44, (0, 0))) == (None, None)


def test_first_half_stoppage_goal_confirmed_in_second_half():
    # gol al 45'+2 e controllo al 47' del secondo tempo: il primo tempo e' concluso, il gol vale
    it = item("2H", 47, (1, 0), ht=(1, 0), events=[goal(45, 2)])
    assert verdict("OVER_1_5", it) == (None, None)
    assert ls.snapshot(it, None, NOW)["confirmed"] == 1


def test_over_ft_won_early_and_under_lost_early():
    it = item("2H", 70, (2, 1), events=[goal(20), goal(50), goal(60)])
    assert verdict("OVER_1_5", it) == ("won", "in_corso")
    assert verdict("OVER_2_5", it) == ("won", "in_corso")
    assert verdict("UNDER_2_5", it) == ("lost", "in_corso")
    assert verdict("UNDER_3_5", it) == (None, None)  # vinto solo a fine partita


def test_result_markets_only_at_full_time():
    it = item("2H", 88, (2, 0), events=[goal(20), goal(50)])
    for key in ("ONE_X", "X_TWO", "ONE_TWO", "HOME", "DRAW"):
        assert verdict(key, it) == (None, None)
    done = item("FT", 90, (2, 0), ht=(1, 0), ft=(2, 0))
    assert verdict("ONE_X", done) == ("won", "finale")
    assert verdict("X_TWO", done) == ("lost", "finale")
    assert verdict("UNDER_3_5", done) == ("won", "finale")


def test_extra_time_uses_ninety_minutes_score():
    # 1-1 ai 90', 2-1 nei supplementari: X vinta, Over 2,5 perso (vale il 90')
    et = item("ET", 105, (2, 1), ht=(0, 1), ft=(1, 1), events=[goal(30), goal(70), goal(100)])
    assert verdict("DRAW", et) == ("won", "finale")
    assert verdict("OVER_2_5", et) == ("lost", "finale")
    # a partita finita dopo i supplementari vale ancora il 90'
    aet = item("AET", 120, (2, 1), ht=(0, 1), ft=(1, 1))
    assert verdict("DRAW", aet) == ("won", "finale")


def test_not_started_or_suspended_never_settles_live():
    # sospesa/interrotta puo' riprendere: in diretta non si chiude (ci pensa il Diario dopo 6 ore)
    for st in ("NS", "TBD", "SUSP", "INT"):
        assert verdict("OVER_PT_0_5", item(st, None, (0, 0))) == (None, None)


def test_postponed_or_cancelled_is_void_right_away():
    # 09/12/2026: rinviata, cancellata, abbandonata, a tavolino = nulla, la puntata torna in cassa
    for st in ("PST", "CANC", "ABD", "AWD", "WO"):
        assert verdict("OVER_PT_0_5", item(st, None, (0, 0))) == ("void", "annullata")
        assert verdict("ONE_X", item(st, None, (0, 0))) == ("void", "annullata")


def test_due_for_check_waits_for_result_markets():
    e = AnalystEntry(market_key="ONE_X", kickoff=NOW - timedelta(minutes=30))
    assert not ls.due_for_check(e, NOW)
    e.kickoff = NOW - timedelta(minutes=105)
    assert ls.due_for_check(e, NOW)
    e2 = AnalystEntry(market_key="OVER_PT_0_5", kickoff=NOW - timedelta(minutes=5))
    assert ls.due_for_check(e2, NOW)
    # oltre 3 ore: ogni 30 minuti
    e3 = AnalystEntry(market_key="OVER_PT_0_5", kickoff=NOW - timedelta(hours=4), live_settle_json={"last_check": (NOW - timedelta(minutes=10)).isoformat()})
    assert not ls.due_for_check(e3, NOW)


# --- flusso sul database --------------------------------------------------------------------------------------


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for m in (
        AppUser, AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystSetting, AnalystProgression, AnalystProgressionEntry,
        AnalystProgressionMonth, AnalystProgressionLog, AnalystSegniProgression, AnalystSegniEntry, AnalystSegniLog, AnalystPaperBank, AnalystCapitalMove, CecchinoTodayFixture,
    ):
        m.__table__.create(engine)
    s = sessionmaker(bind=engine, expire_on_commit=False)()
    s.add_all([
        AppUser(id=1, email="admin@x.it", first_name="Ada", last_name="Admin", role="admin", password_hash="x", must_change_password=False, is_active=True),
        AppUser(id=2, email="cri@x.it", first_name="Cristian", last_name="Prova", role="user", tabs_json=["diario-analisi"], password_hash="x", must_change_password=False, is_active=True),
    ])
    s.commit()
    yield s
    s.close()


_ids = iter(range(1, 10_000))


def add_entry(db, prog, *, market="OVER_PT_0_5", kickoff=NOW - timedelta(minutes=30), fid=1001, quota=1.40):
    e = AnalystEntry(
        id=next(_ids), user_id=2, match_date=calc.rome_day(kickoff), kickoff=kickoff, league_name="Serie A",
        country_name="Italy", home_team="Casa", away_team="Ospite", source="today", market_key=market, market_label=market,
        quota=quota, outcome="pending", provider_fixture_id=fid, is_exception=False, answers_json={},
    )
    db.add(e)
    db.commit()
    pdb.add_entry(db, prog, e, 2, kickoff - timedelta(hours=3))  # aggiunta la mattina, prima del calcio d'inizio
    return e


class FakeClient:
    def __init__(self, items):
        self.items = items
        self.calls = []

    def get_fixtures_by_ids(self, ids):
        self.calls.append(list(ids))
        return [it for it in self.items if it["fixture"]["id"] in ids]


@pytest.fixture()
def no_cap(monkeypatch):
    monkeypatch.setattr(ls, "calls_today", lambda db, now: 0)


def opened(db):
    return pdb.open_progression(db, 2, "1000.00", 1, 1, NOW - timedelta(days=1))


def test_cron_closes_progression_row_and_frees_exposure(db, no_cap):
    prog = opened(db)
    e = add_entry(db, prog)
    before = pdb.state(db, prog, NOW, pdb.load_rules(db)).exposure
    assert before > 0
    client = FakeClient([item("1H", 20, (1, 0), events=[goal(10)])])
    out = ls.run_live_settle(db, client, NOW)
    assert out["calls"] == 1 and out["settled"] == 1
    db.refresh(e)
    assert e.outcome == "won" and e.settle_source == "live" and e.live_settle_json["minute"] == 20
    row = db.execute(select(AnalystProgressionEntry)).scalar_one()
    assert row.outcome == "won" and row.profit == calc.q2(calc.outcome_profit(row.stake, row.quota, "won"))
    assert pdb.state(db, prog, NOW, pdb.load_rules(db)).exposure == Decimal("0")
    assert ls.live_note(e) == "Chiusa in diretta al 20' (1-0)"
    # al giro dopo non si chiede piu' nulla
    out2 = ls.run_live_settle(db, client, NOW + timedelta(minutes=10))
    assert out2["calls"] == 0 and len(client.calls) == 1


def test_no_open_entries_no_calls(db, no_cap):
    opened(db)
    client = FakeClient([])
    assert ls.run_live_settle(db, client, NOW)["calls"] == 0 and client.calls == []


def test_unconfirmed_goal_saved_and_confirmed_next_round(db, no_cap):
    prog = opened(db)
    e = add_entry(db, prog)
    client = FakeClient([item("1H", 20, (1, 0))])  # senza eventi
    assert ls.run_live_settle(db, client, NOW)["settled"] == 0
    db.refresh(e)
    assert e.outcome == "pending" and e.live_settle_json["obs"]["total"] == 1
    client.items = [item("1H", 30, (1, 0))]
    assert ls.run_live_settle(db, client, NOW + timedelta(minutes=10))["settled"] == 1


def test_daily_cap_stops_calls(db, monkeypatch):
    prog = opened(db)
    add_entry(db, prog)
    monkeypatch.setattr(ls, "calls_today", lambda db, now: 100)
    client = FakeClient([item("1H", 20, (1, 0), events=[goal(10)])])
    out = ls.run_live_settle(db, client, NOW, daily_cap=100)
    assert out["skipped_cap"] and client.calls == []


def test_morning_reconcile_confirms_or_corrects(db, no_cap):
    prog = opened(db)
    e1 = add_entry(db, prog, fid=1001)
    e2 = add_entry(db, prog, fid=1002)
    client = FakeClient([item("1H", 20, (1, 0), events=[goal(10)], fid=1001), item("1H", 20, (1, 0), events=[goal(10)], fid=1002)])
    assert ls.run_live_settle(db, client, NOW)["settled"] == 2
    # finale ufficiale di Today: 1001 col gol (confermata), 1002 0-0 all'intervallo (gol annullato dopo)
    for e, ht in ((e1, (1, 0)), (e2, (0, 0))):
        fx = CecchinoTodayFixture(id=5000 + e.id,
            scan_date=NOW.date(), provider_source="api_football", provider_fixture_id=e.provider_fixture_id, eligibility_status="eligible",
            fixture_status="FT", score_fulltime_home=ht[0] + 1, score_fulltime_away=0, score_halftime_home=ht[0], score_halftime_away=ht[1],
        )
        db.add(fx)
        db.flush()
        e.today_fixture_id = fx.id
    db.commit()
    out = ls.reconcile_live_settled(db, NOW + timedelta(hours=16))
    assert out == {"checked": 2, "confirmed": 1, "corrected": 1, "waiting": 0}
    db.refresh(e1)
    db.refresh(e2)
    assert e1.outcome == "won" and e1.live_settle_json["verified"] is True and e1.result_ht == "1-0"
    assert e2.outcome == "lost" and e2.live_settle_json["verified"] is False
    row2 = db.execute(select(AnalystProgressionEntry).where(AnalystProgressionEntry.entry_id == e2.id)).scalar_one()
    assert row2.outcome == "lost" and row2.profit < 0
    assert db.execute(select(AnalystProgressionLog).where(AnalystProgressionLog.action == "correzione")).scalars().first() is not None
    assert "corretta col finale ufficiale" in ls.live_note(e2)
    # rifatto: nessun cambio
    assert ls.reconcile_live_settled(db, NOW + timedelta(hours=17))["checked"] == 0


# --- rinviate e annullate (09/12/2026) ------------------------------------------------------------------------


def today_fx(db, e, status, *, scan=None, kickoff=None, fid_row=None, display=None):
    fx = CecchinoTodayFixture(
        id=fid_row or 7000 + e.id, scan_date=scan or calc.rome_day(e.kickoff), provider_source="api_football",
        provider_fixture_id=e.provider_fixture_id, eligibility_status="eligible", fixture_status=status,
        kickoff=kickoff or e.kickoff, match_display_status=display,
    )
    db.add(fx)
    db.flush()
    return fx


def test_live_round_voids_postponed_result_market_and_returns_stake(db, no_cap):
    prog = opened(db)
    e = add_entry(db, prog, market="ONE_X", kickoff=NOW - timedelta(minutes=20))  # 1X2: di solito si decide solo dopo 100'
    bank_before = pdb.state(db, prog, NOW, pdb.load_rules(db))
    assert bank_before.exposure > 0
    out = ls.run_live_settle(db, FakeClient([item("PST", None, (0, 0))]), NOW)
    assert out["settled"] == 1 and out["decisions"][0]["outcome"] == "void"
    db.refresh(e)
    assert e.outcome == "void" and e.live_settle_json["void_status"] == "PST"
    row = db.execute(select(AnalystProgressionEntry)).scalar_one()
    assert row.outcome == "void" and row.profit == Decimal("0")
    st = pdb.state(db, prog, NOW, pdb.load_rules(db))
    assert st.exposure == Decimal("0")
    assert ls.live_note(e) == "Partita rinviata: giocata nulla, la puntata torna in cassa"


def test_cron_voids_old_postponed_play_through_the_diary(db, no_cap):
    # come Mardin-Sariyer del 7/12: oltre le 12 ore della diretta, la chiude il Diario dal cron
    prog = opened(db)
    e = add_entry(db, prog, kickoff=NOW - timedelta(hours=14))
    e.today_fixture_id = today_fx(db, e, "PST", display="postponed").id
    db.commit()
    out = ls.settle_from_journal(db, NOW)
    assert out == {"entries": 1, "rows": 1}
    db.refresh(e)
    assert e.outcome == "void" and e.live_settle_json["void_status"] == "PST"
    row = db.execute(select(AnalystProgressionEntry)).scalar_one()
    assert row.outcome == "void" and row.profit == Decimal("0")
    assert ls.settle_from_journal(db, NOW + timedelta(minutes=10)) == {"entries": 0, "rows": 0}


def test_postponed_waits_for_settle_window_then_void(db, no_cap):
    prog = opened(db)
    e = add_entry(db, prog, kickoff=NOW - timedelta(minutes=60))
    e.today_fixture_id = today_fx(db, e, "PST").id
    db.commit()
    assert ls.settle_from_journal(db, NOW)["entries"] == 0  # prima dei 110 minuti la chiusura del Diario non guarda
    assert ls.settle_from_journal(db, NOW + timedelta(minutes=60))["entries"] == 1
    db.refresh(e)
    assert e.outcome == "void"


def test_suspended_waits_six_hours(db, no_cap):
    prog = opened(db)
    e = add_entry(db, prog, kickoff=NOW - timedelta(hours=3))
    e.today_fixture_id = today_fx(db, e, "SUSP").id
    db.commit()
    assert ls.settle_from_journal(db, NOW)["entries"] == 0
    db.refresh(e)
    assert e.outcome == "pending"
    assert ls.settle_from_journal(db, NOW + timedelta(hours=4))["entries"] == 1
    db.refresh(e)
    assert e.outcome == "void" and e.live_settle_json["void_status"] == "SUSP"


def test_cancelled_by_display_status_is_void(db, no_cap):
    prog = opened(db)
    e = add_entry(db, prog, kickoff=NOW - timedelta(hours=3))
    e.today_fixture_id = today_fx(db, e, "NS", display="cancelled").id
    db.commit()
    assert ls.settle_from_journal(db, NOW)["entries"] == 1
    db.refresh(e)
    assert e.outcome == "void" and e.live_settle_json["void_status"] == "CANC"


def test_moved_within_a_day_is_followed_later_is_void(db, no_cap):
    prog = opened(db)
    ko = NOW - timedelta(hours=3)
    near = add_entry(db, prog, kickoff=ko, fid=2001)
    far = add_entry(db, prog, kickoff=ko, fid=2002)
    for e, delay in ((near, timedelta(hours=20)), (far, timedelta(days=5))):
        e.today_fixture_id = today_fx(db, e, "PST").id
        today_fx(db, e, "NS", scan=calc.rome_day(ko + delay), kickoff=ko + delay, fid_row=8000 + e.id)
    db.commit()
    ls.settle_from_journal(db, NOW)
    db.refresh(near)
    db.refresh(far)
    # spostata di 20 ore: la giocata segue la partita, resta aperta
    assert near.outcome == "pending" and near.today_fixture_id == 8000 + near.id
    assert near.kickoff.replace(tzinfo=timezone.utc) == ko + timedelta(hours=20)
    # spostata di 5 giorni: nulla, la puntata torna in cassa
    assert far.outcome == "void" and far.today_fixture_id == 7000 + far.id
