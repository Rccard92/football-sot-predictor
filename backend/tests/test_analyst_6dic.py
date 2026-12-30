"""Correzioni di Giovanni del 06/12/2026 (file unico, punti 1-10) e risposte del CF dello stesso giorno.

Casi puri: quota della seconda lettura mancante e secondo tentativo a T-30 (1), formati di Kosovo, Macedonia e
Malta (2), «in corso» a parte (3), euro della progressione nel Report (4), verdetto della forma (9) e giocate live
(10: salvabilita', segni gia' decisi, regole in live, antitrucco, Report). Sul database (sqlite): giocata live messa
in progressione solo subito dopo il salvataggio e mai tolta, ricontrollo dopo 5 minuti.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(_type, _compiler, **_kw):  # noqa: ANN001 - le colonne JSONB di Today su sqlite di prova
    return "JSON"


from app.models.analyst_journal import AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystSetting
from app.models.analyst_progression import AnalystProgression, AnalystProgressionEntry, AnalystProgressionLog, AnalystProgressionMonth
from app.models.analyst_progression import AnalystCapitalMove  # 30/12/2026
from app.models.analyst_segni import AnalystPaperBank  # 30/12/2026
from app.models.analyst_segni import AnalystSegniEntry, AnalystSegniLog, AnalystSegniProgression  # 17/12/2026
from app.models.app_user import AppUser
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.services.analyst import live_entries as le
from app.services.analyst import progression as calc
from app.services.analyst import progression_db as pdb
from app.services.analyst.form_verdict import form_verdict
from app.services.analyst.formats import format_of
from app.services.analyst.journal import build_report, progression_money
from app.services.analyst.paper import group_summary
from app.services.analyst.signs import evaluate_row, missing_reason, used_quotes

NOW = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)

# --- punto 1: seconda lettura mancante, secondo tentativo a T-30 --------------------------------------------------

QUOTES = [{"key": "OVER_1_5", "label": "Over 1.5", "quota": 1.30, "quota_cecchino": 1.25}, {"key": "HOME", "label": "1", "quota": 2.0, "quota_cecchino": 2.1}]


def _move(**kw):
    base = {"status": "ok", "read_at": "2026-12-07T13:45:00+00:00", "markets": [], "quotes": {"HOME": 1.95}, "missing_rule": True}
    base.update(kw)
    return base


def test_missing_line_waits_for_the_retry_then_is_missing():
    u = used_quotes(QUOTES, _move(retry_due="2026-12-07T14:30:00+00:00"), "2026-12-07T05:00:00+00:00")
    assert u["HOME"]["source"] == "t75"
    assert u["OVER_1_5"]["source"] == "mancante"
    assert missing_reason(u["OVER_1_5"])["text"].endswith("nuovo tentativo alle 15:30")
    done = used_quotes(QUOTES, _move(retry={"read_at": "2026-12-07T14:30:00+00:00", "quotes": {}}), None)
    assert missing_reason(done["OVER_1_5"])["text"] == "quota 2ª lettura mancante: si compra solo come eccezione"


def test_retry_quote_is_used_when_found():
    u = used_quotes(QUOTES, _move(retry={"read_at": "2026-12-07T14:30:00+00:00", "quotes": {"OVER_1_5": 1.36}}), None)
    assert (u["OVER_1_5"]["source"], u["OVER_1_5"]["q"]) == ("t30", 1.36)


def test_before_the_rule_date_the_morning_quote_stays():
    u = used_quotes(QUOTES, _move(missing_rule=False), "2026-12-06T05:00:00+00:00")
    assert u["OVER_1_5"]["source"] == "morning"


def test_missing_sign_is_blocked_without_value():
    row = {"quotes": QUOTES, "odds_move": _move(), "odds_checked_at": None, "match_type": "Equilibrio", "blocks": {}}
    s = next(x for x in evaluate_row({}, row)["signs"] if x["key"] == "OVER_1_5")
    assert s["state"] == "blocked" and s["value"] is None and s["prob_book"] is None
    assert s["reasons"][0]["code"] == "quota_mancante"


# --- punto 2: formati ------------------------------------------------------------------------------------------


def test_kosovo_macedonia_36_games_malta_opening_phase():
    assert format_of("Kosovo", "Superliga").giornate == 36
    assert format_of("Macedonia", "First League").giornate == 36
    malta = format_of("Malta", "Premier League")
    assert malta.giornate == 16 and malta.fase == "fase di apertura" and malta.verificato  # controllata dal CF il 18/12


# --- punti 3 e 4 -----------------------------------------------------------------------------------------------


def test_group_summary_counts_open_plays_apart():
    plays = [SimpleNamespace(outcome=o, profit_units=u, clv=None) for o, u in (("won", 1.0), ("lost", -1.0), ("pending", None), ("void", 0.0))]
    s = group_summary(plays)
    assert (s["entries"], s["settled"], s["open"]) == (4, 2, 1)


def test_progression_stake_counts_never_the_sum():
    e = SimpleNamespace(outcome="won", quota=2.0)
    assert progression_money(e, "20.00", None, "2.10") == (20.0, 22.0)
    assert progression_money(e, "20.00", "21.50", "2.10") == (20.0, 21.5)
    assert progression_money(SimpleNamespace(outcome="lost", quota=2.0), 20, None, None) == (20.0, -20.0)


# --- punto 9: verdetto della forma ---------------------------------------------------------------------------


def _g(level, outcome, ft):
    return {"level": level, "ft_outcome": outcome, "ft": ft}


def test_form_verdicts_in_order():
    tosto = [_g("strong", "N", "1-1"), _g("strong", "N", "0-0"), _g("even", "P", "0-1"), _g("strong", "N", "2-2"), _g("weak", "V", "2-0")]
    assert form_verdict(tosto)["code"] == "calendario_tosto"
    cruda = [_g("weak", "P", "0-2"), _g("weak", "N", "1-1"), _g("even", "P", "0-1"), _g("weak", "V", "1-0"), _g("weak", "N", "0-0")]
    assert form_verdict(cruda)["code"] == "cruda_verita"
    veri = [_g("strong", "V", "2-0"), _g("even", "V", "1-0"), _g("weak", "P", "0-1"), _g("strong", "N", "1-1"), _g("even", "N", "0-0")]
    v = form_verdict(veri)
    assert v["code"] == "punti_veri" and (v["up"], v["even"], v["down"], v["points"]) == (4, 4, 0, 8)
    allodole = [_g("weak", "V", "2-0"), _g("weak", "V", "3-1"), _g("weak", "V", "1-0"), _g("strong", "P", "0-3"), _g("even", "P", "0-2")]
    assert form_verdict(allodole)["code"] == "specchio_allodole"
    misti = [_g("weak", "V", "1-0"), _g("strong", "V", "1-0"), _g("even", "P", "0-4"), _g("weak", "N", "1-1"), _g("even", "P", "0-1")]
    assert form_verdict(misti)["code"] == "punti_misti"


def test_form_verdict_nd_with_few_games_or_missing_level():
    assert form_verdict([_g("weak", "V", "1-0")] * 4)["code"] == "nd"
    assert form_verdict([_g(None, "V", "1-0")] * 5)["code"] == "nd"


# --- punto 10: giocate live (funzioni pure) ------------------------------------------------------------------


def _item(status="2H", elapsed=63, goals=(0, 0), events=(), fid=5001, extra=None):
    return {
        "fixture": {"id": fid, "status": {"short": status, "elapsed": elapsed, "extra": extra}},
        "goals": {"home": goals[0], "away": goals[1]},
        "score": {"halftime": {"home": 0, "away": 0}, "fulltime": {"home": None, "away": None}},
        "events": [
            {"time": {"elapsed": m, "extra": None}, "team": {"name": "Casa"}, "type": t, "detail": d} for (m, t, d) in events
        ],
    }


def _state(**kw):
    return le.state_from_item(_item(**kw), NOW)


def test_save_window_from_kickoff_to_80():
    assert le.save_block(_state(status="1H", elapsed=30)) is None
    assert le.save_block(_state(status="HT", elapsed=45)) is None
    assert le.save_block(_state(elapsed=80)) is None
    assert "80'" in le.save_block(_state(elapsed=81))
    assert le.save_block(_state(status="FT", elapsed=90)).startswith("Gara finita")
    assert le.save_block(_state(status="NS", elapsed=None)) is not None


def test_pt_signs_not_after_45_and_decided_signs_not_savable():
    assert le.sign_block("DRAW_PT", _state(elapsed=50)) == "Segno del primo tempo dopo il 45': non si salva"
    assert le.sign_block("DRAW_PT", _state(status="1H", elapsed=30)) is None
    assert "già deciso" in le.sign_block("OVER_1_5", _state(goals=(1, 1)))
    assert "già deciso" in le.sign_block("UNDER_PT_0_5", _state(status="1H", elapsed=30, goals=(1, 0)))
    assert le.sign_block("UNDER_2_5", _state(goals=(1, 1))) is None
    assert le.sign_block("HOME", _state(goals=(2, 0))) is None  # 1X2 si decide solo al 90'


RULES = {"markets": {"UNDER_2_5": {"min": 2.0, "cecchino_mult": 1.15}, "HOME": {"min": 1.4, "max": 3.0}}, "under_no_squilibrio": True, "r2_home_points_min": 4, "r2_pt_block": True}


def test_live_rules_band_on_live_quote_and_nd_for_cecchino_rules():
    low = le.live_sign_state(RULES, "UNDER_2_5", 1.45, "Equilibrio", None, 60)
    assert low["state"] == "out" and low["reasons"][0]["code"] == "sotto_minimo"
    ok = le.live_sign_state(RULES, "UNDER_2_5", 2.10, "Equilibrio", None, 60)
    assert ok["state"] == "playable" and ok["reasons"] == []
    assert "n.d. in live" in ok["nd"]
    sq = le.live_sign_state(RULES, "UNDER_2_5", 2.10, "Squilibrio", None, 60)
    assert sq["state"] == "blocked" and sq["reasons"][0]["code"] == "under_squilibrio"


def test_r2_pt_only_before_45():
    block = {"enough": True, "points": 9, "results": [{"ht": "0-0"}] * 4}
    assert le.live_sign_state(RULES, "OVER_PT_0_5", 2.5, None, block, 30)["state"] == "blocked"
    assert le.live_sign_state(RULES, "OVER_PT_0_5", 2.5, None, block, 46)["state"] == "playable"


def test_cheat_check_goal_or_red_card_three_minutes_before():
    st = _state(elapsed=63, goals=(1, 0), events=[(62, "Goal", "Normal Goal")])
    info = le.build_live_json(st, NOW)
    assert info["check"] == "da_verificare" and "gol al 62'" in info["check_reason"]
    red = le.build_live_json(_state(elapsed=63, events=[(61, "Card", "Red Card")]), NOW)
    assert red["check"] == "da_verificare"
    old = le.build_live_json(_state(elapsed=63, goals=(1, 0), events=[(40, "Goal", "Normal Goal"), (59, "Card", "Yellow Card")]), NOW)
    assert old["check"] == "ok" and (old["minute"], old["score_home"], old["score_away"]) == (63, 1, 0)


def test_live_payload_badge_and_report_gate():
    pre = SimpleNamespace(is_live=None, live_json=None)
    assert le.live_payload(pre) is None and le.in_report(pre)
    info = le.build_live_json(_state(elapsed=63), NOW)
    e = SimpleNamespace(is_live=True, live_json=info)
    assert le.badge_text(e) == "LIVE 63' · 0-0"
    assert le.live_payload(e)["check"] == "ok" and le.in_report(e)
    flagged = SimpleNamespace(is_live=True, live_json={**info, "check": "da_verificare"})
    assert not le.in_report(flagged)
    annulled = SimpleNamespace(is_live=True, live_json={**info, "annulled": True})
    assert not le.in_report(annulled)


def _entry(i, *, live=False, exception=False, outcome="won"):
    return SimpleNamespace(
        id=i, match_date=NOW.date(), market_key="UNDER_2_5", source="tabella", minutes_spent=0, clv=None, clv_ratio=None,
        closing_prob=None, outcome=outcome, quota=2.0, profit_units=1.0 if outcome == "won" else -1.0, stake=None, profit=None,
        tool_json={}, checklist_json={}, is_live=live or None, is_exception=exception,
    )


def test_report_live_rows_apart():
    rows = [_entry(1), _entry(2, live=True), _entry(3, live=True, exception=True, outcome="lost")]
    out = build_report(rows, inside_ids={1}, perimeter_ids=set())
    by_key = {r["key"]: r for r in out["rules"]}
    assert set(by_key) == {"dentro", "live_dentro", "live_eccezioni"}
    assert by_key["live_dentro"]["label"] == "LIVE dentro le regole" and by_key["live_eccezioni"]["lost"] == 1


# --- punto 10 sul database -------------------------------------------------------------------------------------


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


def _live_entry(db, saved_at, *, eid=50, fid=5001):
    kickoff = saved_at - timedelta(minutes=63)
    info = le.build_live_json(_state(elapsed=63), saved_at)
    e = AnalystEntry(
        id=eid, user_id=2, match_date=calc.rome_day(kickoff), kickoff=kickoff, league_name="Serie A", country_name="Italy",
        home_team="Casa", away_team="Ospite", source="tabella", market_key="UNDER_2_5", market_label="Under 2.5", quota=2.10,
        outcome="pending", provider_fixture_id=fid, is_exception=False, answers_json={}, bookmaker="Bet365",
        is_live=True, live_json=info, closing_status="nd", closing_note="n.d. live",
    )
    db.add(e)
    db.commit()
    return e


def test_live_entry_goes_in_progression_only_right_after_saving_and_never_leaves(db):
    prog = pdb.open_progression(db, 2, "1000.00", 1, 1, NOW - timedelta(days=1))
    e = _live_entry(db, NOW - timedelta(seconds=90))
    fields = pdb.entry_fields(db, [e], NOW)[e.id]
    assert fields["state"] == "can_add"
    pdb.add_entry(db, prog, e, 2, NOW)
    fields = pdb.entry_fields(db, [e], NOW)[e.id]
    assert fields["state"] == "in" and fields["can_remove"] is False
    with pytest.raises(pdb.ProgressionError):
        pdb.remove_entry(db, prog, e.id, "motivo abbastanza lungo", 2, NOW)
    row = pdb.detail(db, prog, NOW)
    flat = [r for r in row.get("rows") or [] if r["entry_id"] == e.id]
    if flat:
        assert flat[0]["live_badge"] == "LIVE 63' · 0-0"


def test_live_entry_saved_long_ago_cannot_be_added(db):
    pdb.open_progression(db, 2, "1000.00", 1, 1, NOW - timedelta(days=1))
    e = _live_entry(db, NOW - timedelta(minutes=30))
    assert pdb.entry_fields(db, [e], NOW)[e.id]["state"] == "started"
    # CF 06/12/2026: al salvataggio o al massimo entro 2 minuti
    late = _live_entry(db, NOW - timedelta(minutes=3), eid=51, fid=5002)
    assert pdb.entry_fields(db, [late], NOW)[late.id]["state"] == "started"


def test_annulled_live_entry_stays_in_progression_marked_with_reason():
    from app.services.analyst.live_entries import annulled_text, in_report

    e = SimpleNamespace(is_live=True, live_json={"minute": 63, "score_home": 0, "score_away": 0, "check": "ok"})
    assert annulled_text(e) is None and in_report(e) is True
    e.live_json = {**e.live_json, "annulled": True, "annul_reason": "gol prima del salvataggio"}
    assert annulled_text(e) == "annullata dal Report: gol prima del salvataggio"
    assert in_report(e) is False
    assert annulled_text(SimpleNamespace(is_live=False, live_json=None)) is None


class FakeClient:
    def __init__(self, items):
        self.items = items
        self.calls = []

    def get_fixtures_by_ids(self, ids):
        self.calls.append(list(ids))
        return [it for it in self.items if it["fixture"]["id"] in ids]


def test_recheck_after_five_minutes_flags_late_goal(db, monkeypatch):
    monkeypatch.setattr(le, "calls_today", lambda db, now: 0)
    e = _live_entry(db, NOW - timedelta(minutes=6))
    client = FakeClient([_item(elapsed=69, goals=(1, 0), events=[(62, "Goal", "Normal Goal")])])
    out = le.run_recheck(db, client, NOW)
    assert out["flagged"] == 1 and client.calls == [[5001]]
    db.refresh(e)
    assert e.live_json["check"] == "da_verificare" and e.live_json["rechecked_at"]
    # una volta ricontrollata non si rilegge piu'
    assert le.run_recheck(db, client, NOW + timedelta(minutes=10))["due"] == 0


def test_recheck_not_before_five_minutes(db, monkeypatch):
    monkeypatch.setattr(le, "calls_today", lambda db, now: 0)
    _live_entry(db, NOW - timedelta(minutes=3))
    client = FakeClient([_item()])
    assert le.run_recheck(db, client, NOW)["due"] == 0 and client.calls == []


# --- registrata a posteriori da un amministratore (06/12/2026, caso Kayserispor - Bodrum) -----------------------


def _late_entry(db, kickoff, *, eid=60, fid=6001):
    from app.services.analyst.late_entries import LATE_NOTE

    e = AnalystEntry(
        id=eid, user_id=2, match_date=calc.rome_day(kickoff), kickoff=kickoff, league_name="1. Lig", country_name="Turkey",
        home_team="Kayserispor", away_team="Bodrum FK", source="today", market_key="OVER_PT_0_5", market_label="Over PT 0.5",
        quota=1.30, outcome="pending", provider_fixture_id=fid, is_exception=False, answers_json={}, bookmaker="Bet365",
        tech_json={"late": {"reason": "gara partita mentre ricaricavo il conto", "placed_at": None}, "rules_checked": []},
        closing_status="nd", closing_note=LATE_NOTE,
    )
    db.add(e)
    db.commit()
    return e


def test_late_entry_goes_in_progression_but_not_in_the_report(db):
    from app.services.analyst.late_entries import is_late, late_payload, late_text
    from app.services.analyst.live_entries import in_report

    prog = pdb.open_progression(db, 2, "1000.00", 1, 1, NOW - timedelta(days=1))
    e = _late_entry(db, NOW - timedelta(hours=10))
    assert is_late(e) and in_report(e) is False
    assert late_text(e) == "registrata a posteriori: gara partita mentre ricaricavo il conto"
    assert late_payload(e)["reason"] == "gara partita mentre ricaricavo il conto"
    chk = pdb.check_entry(db, prog, e, NOW)
    started = next(c for c in chk["checks"] if c["key"] == "not_started")
    assert started["ok"] is True and started["label"] == "Registrata a posteriori da un amministratore"
    pdb.add_entry(db, prog, e, 1, NOW)
    rows = pdb.month_rows(db, prog, prog.month)
    row = next(r for r in rows if r["entry_id"] == e.id)
    assert row["late_note"] == "registrata a posteriori: gara partita mentre ricaricavo il conto"
    assert row["stake"] == "9.43"  # 1% di 1.000 a quota 1,30: dal 30/12/2026 vale il coefficiente di 1,45, 10 x 0,943


def test_normal_entry_after_kickoff_still_blocked(db):
    prog = pdb.open_progression(db, 2, "1000.00", 1, 1, NOW - timedelta(days=1))
    kickoff = NOW - timedelta(hours=2)
    e = AnalystEntry(
        id=61, user_id=2, match_date=calc.rome_day(kickoff), kickoff=kickoff, league_name="1. Lig", country_name="Turkey",
        home_team="Casa", away_team="Ospite", source="today", market_key="OVER_PT_0_5", market_label="Over PT 0.5",
        quota=1.30, outcome="pending", provider_fixture_id=6002, is_exception=False, answers_json={}, bookmaker="Bet365",
    )
    db.add(e)
    db.commit()
    assert pdb.check_entry(db, prog, e, NOW)["ok"] is False
