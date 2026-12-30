"""«Progressioni live» della home e notifiche push (09/12/2026).

Punteggio dal vivo anche per i mercati che si chiudono a fine partita, bacheca divisa in in campo / da giocare /
chiuse, avvisi: primo giro senza invii, mai due volte lo stesso, solo a chi li vuole (analista: solo le sue giocate;
amministratore: chi segue), iscrizione scaduta spenta, chiavi VAPID create una volta, rotte prima di /{pid}.
"""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(_type, _compiler, **_kw):  # noqa: ANN001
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
from app.models.push_notification import PushEvent, PushPrefs, PushSubscription
from app.services.analyst import live_settle as ls
from app.services.analyst import progression as calc
from app.services.analyst import progression_db as pdb
from app.services.analyst import push_notify as push
from app.services.analyst.progression_board import board

NOW = datetime(2026, 12, 6, 14, 0, tzinfo=timezone.utc)  # 15:00 ora italiana


def item(status, elapsed=None, goals=(0, 0), events=(), fid=1001):
    return {
        "fixture": {"id": fid, "status": {"short": status, "elapsed": elapsed, "extra": None}},
        "goals": {"home": goals[0], "away": goals[1]},
        "score": {"halftime": {"home": None, "away": None}, "fulltime": {"home": None, "away": None}},
        "events": [{"time": {"elapsed": m, "extra": None}, "team": {"id": 1}, "type": "Goal", "detail": "Normal Goal"} for m in events],
    }


class FakeClient:
    def __init__(self, items):
        self.items = items
        self.calls = []

    def get_fixtures_by_ids(self, ids):
        self.calls.append(list(ids))
        return [it for it in self.items if it["fixture"]["id"] in ids]


class FakeSender:
    def __init__(self, result="ok"):
        self.result = result
        self.sent: list[tuple[str, dict]] = []

    def __call__(self, sub, payload, keys, subject):
        self.sent.append((sub.owner_key, payload))
        return self.result


@pytest.fixture()
def db(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for m in (
        AppUser, AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystSetting, AnalystProgression, AnalystProgressionEntry,
        AnalystProgressionMonth, AnalystProgressionLog, AnalystSegniProgression, AnalystSegniEntry, AnalystSegniLog, AnalystPaperBank, AnalystCapitalMove, CecchinoTodayFixture, PushSubscription, PushPrefs, PushEvent,
    ):
        m.__table__.create(engine)
    s = sessionmaker(bind=engine, expire_on_commit=False)()
    s.add_all([
        AppUser(id=1, email="admin@x.it", first_name="Ada", last_name="Admin", role="admin", password_hash="x", must_change_password=False, is_active=True),
        AppUser(id=2, email="cri@x.it", first_name="Cristian", last_name="Prova", role="user", tabs_json=["diario-analisi"], password_hash="x", must_change_password=False, is_active=True),
        AppUser(id=3, email="gio@x.it", first_name="Giovanni", last_name="Prova", role="user", tabs_json=["diario-analisi"], password_hash="x", must_change_password=False, is_active=True),
    ])
    s.commit()
    monkeypatch.setattr(ls, "calls_today", lambda db, now: 0)
    # niente chiavi vere nei test di invio: bastano due stringhe (il mittente e' finto)
    monkeypatch.setattr(push, "vapid_keys", lambda db, create=False: {"public": "pub", "private": "priv"})
    yield s
    s.close()


_ids = iter(range(1, 10_000))


def opened(db, analyst=2):
    return pdb.open_progression(db, analyst, "1000.00", 1, 1, NOW - timedelta(days=1))


def add(db, prog, *, market="OVER_PT_0_5", kickoff=NOW - timedelta(minutes=30), fid=1001, added_at=None, home="Casa"):
    e = AnalystEntry(
        id=next(_ids), user_id=prog.user_id, match_date=calc.rome_day(kickoff), kickoff=kickoff, league_name="Serie A",
        country_name="Italy", home_team=home, away_team="Ospite", source="today", market_key=market, market_label=market,
        quota=1.40, outcome="pending", provider_fixture_id=fid, is_exception=False, answers_json={},
    )
    db.add(e)
    db.commit()
    pdb.add_entry(db, prog, e, prog.user_id, added_at or kickoff - timedelta(hours=3))
    return e


def sub(db, owner, n=1):
    return push.subscribe(db, owner, {"endpoint": f"https://push.example/{owner}/{n}", "keys": {"p256dh": "k" * 20, "auth": "a" * 10}}, "test", NOW)


# --- punteggio dal vivo ---------------------------------------------------------------------------------------------


def test_result_market_watched_from_kickoff(db):
    prog = opened(db)
    e = add(db, prog, market="ONE_X")
    client = FakeClient([item("1H", 30, (0, 1))])
    out = ls.run_live_settle(db, client, NOW)
    assert out["calls"] == 1 and out["settled"] == 0
    db.refresh(e)
    assert e.outcome == "pending" and e.live_settle_json["obs"]["score"] == "0-1" and e.live_settle_json["obs"]["minute"] == 30


def test_not_started_play_costs_no_call(db):
    prog = opened(db)
    add(db, prog, market="ONE_X", kickoff=NOW + timedelta(hours=2))
    client = FakeClient([])
    assert ls.run_live_settle(db, client, NOW)["calls"] == 0 and client.calls == []


# --- bacheca --------------------------------------------------------------------------------------------------------


def test_board_splits_live_upcoming_closed(db):
    prog = opened(db)
    live = add(db, prog, market="ONE_X", fid=1001)
    add(db, prog, market="OVER_1_5", kickoff=NOW + timedelta(hours=3), fid=1002, home="Dopo")
    done = add(db, prog, fid=1003, home="Chiusa")
    ls.run_live_settle(db, FakeClient([item("1H", 30, (1, 0), fid=1001), item("1H", 30, (1, 0), events=[10], fid=1003)]), NOW)
    out = board(db, None, NOW)
    assert [r["entry_id"] for r in out["live"]] == [live.id]
    assert out["live"][0]["watch"]["score"] == "1-0" and out["live"][0]["watch"]["status_label"] == "1° tempo"
    assert out["live"][0]["watch"]["trend"] == "won"  # ONE_X con 1-0: se finisse adesso sarebbe vinta
    assert [r["home_team"] for r in out["upcoming"]] == ["Dopo"]
    assert [r["entry_id"] for r in out["closed"]] == [done.id] and out["closed"][0]["state"] == "vinta"
    a = out["analysts"][0]
    assert a["name"] == "Cristian" and a["today"]["plays"] == 3 and a["today"]["won"] == 1
    # l'analista vede solo la sua progressione
    opened(db, analyst=3)
    assert {x["user_id"] for x in board(db, 3, NOW)["analysts"]} == {3}
    assert {x["user_id"] for x in board(db, None, NOW)["analysts"]} == {2, 3}


# --- notifiche ------------------------------------------------------------------------------------------------------


def test_first_round_records_without_sending_then_new_events_go_out(db):
    prog = opened(db)
    add(db, prog, kickoff=NOW - timedelta(minutes=10), fid=1001)  # appena iniziata: «started» maturato al primo giro
    sub(db, "user:2")
    sender = FakeSender()
    first = push.notify_round(db, NOW, sender=sender)
    assert first["bootstrap"] and first["new"] >= 1 and sender.sent == []
    # nuova giocata salvata adesso: parte l'avviso «added»
    add(db, prog, kickoff=NOW + timedelta(hours=2), fid=1002, added_at=NOW, home="Nuova")
    out = push.notify_round(db, NOW + timedelta(minutes=1), sender=sender)
    assert out["new"] == 1 and out["sent"] == 1
    owner, payload = sender.sent[0]
    assert owner == "user:2" and payload["title"] == "🎯 Cristian: nuova giocata in progressione"
    assert "Nuova – Ospite" in payload["body"] and "oggi alle 17:00" in payload["body"]
    # mai due volte
    assert push.notify_round(db, NOW + timedelta(minutes=2), sender=sender)["new"] == 0 and len(sender.sent) == 1


def test_recipients_follow_prefs(db):
    prog = opened(db)  # di Cristian (2)
    push.notify_round(db, NOW - timedelta(days=2), sender=FakeSender())  # primo giro, vuoto
    sub(db, "user:2")
    sub(db, "user:3")  # Giovanni, analista: non vede le giocate di Cristian
    sub(db, "emergency")  # amministratore: segue tutti di base
    sub(db, "user:1")  # amministratrice che non vuole Cristian
    push.save_prefs(db, "user:1", {"follow": [3]}, NOW)
    sender = FakeSender()
    add(db, prog, kickoff=NOW + timedelta(hours=2), fid=1002, added_at=NOW)
    push.notify_round(db, NOW, sender=sender)
    assert sorted(o for o, _ in sender.sent) == ["emergency", "user:2"]
    # Cristian spegne le nuove giocate: resta solo l'amministratore
    push.save_prefs(db, "user:2", {"events": {"added": False}}, NOW)
    sender2 = FakeSender()
    add(db, prog, kickoff=NOW + timedelta(hours=3), fid=1003, added_at=NOW)
    push.notify_round(db, NOW + timedelta(minutes=1), sender=sender2)
    assert [o for o, _ in sender2.sent] == ["emergency"]
    # un analista non puo' seguire altri
    assert push.save_prefs(db, "user:2", {"follow": [3]}, NOW)["follow"] == "self"


def test_won_play_message_with_profit_and_bank(db):
    prog = opened(db)
    push.notify_round(db, NOW - timedelta(days=2), sender=FakeSender())
    sub(db, "user:2")
    add(db, prog, fid=1001)
    ls.run_live_settle(db, FakeClient([item("1H", 20, (1, 0), events=[10])]), NOW)
    sender = FakeSender()
    push.notify_round(db, NOW, sender=sender)
    titles = [p["title"] for _, p in sender.sent]
    assert "▶️ Partita di Cristian iniziata" in titles and "✅ Cristian ha vinto" in titles
    won = next(p for _, p in sender.sent if p["title"] == "✅ Cristian ha vinto")
    assert "Casa 1-0 Ospite" in won["body"] and "+" in won["body"] and "cassa 1." in won["body"]


def test_postponed_play_message_says_stake_back(db):
    prog = opened(db)
    push.notify_round(db, NOW - timedelta(days=2), sender=FakeSender())
    sub(db, "user:2")
    add(db, prog, market="ONE_X", fid=1001, kickoff=NOW - timedelta(minutes=20))
    ls.run_live_settle(db, FakeClient([item("PST", None, (0, 0))]), NOW)
    sender = FakeSender()
    push.notify_round(db, NOW, sender=sender)
    void = next(p for _, p in sender.sent if p["title"] == "↩️ Giocata nulla per Cristian")
    assert "partita rinviata" in void["body"] and "tornano in cassa" in void["body"]


def test_old_postponed_play_closed_today_is_notified(db):
    # rinviata di due giorni prima, annullata solo oggi: l'avviso parte lo stesso
    prog = pdb.open_progression(db, 2, "1000.00", 1, 1, NOW - timedelta(days=5))
    push.notify_round(db, NOW - timedelta(days=3), sender=FakeSender())
    sub(db, "user:2")
    e = add(db, prog, kickoff=NOW - timedelta(days=2))
    fx = CecchinoTodayFixture(id=9100, scan_date=calc.rome_day(e.kickoff), provider_source="api_football",
                              provider_fixture_id=e.provider_fixture_id, eligibility_status="eligible", fixture_status="PST",
                              kickoff=e.kickoff)
    db.add(fx)
    e.today_fixture_id = fx.id
    db.commit()
    assert ls.settle_from_journal(db, NOW)["rows"] == 1
    sender = FakeSender()
    push.notify_round(db, NOW + timedelta(minutes=1), sender=sender)
    titles = [p["title"] for _, p in sender.sent]
    assert titles == ["↩️ Giocata nulla per Cristian"]


def test_goal_events_off_by_default(db):
    prog = opened(db)
    push.notify_round(db, NOW - timedelta(days=2), sender=FakeSender())
    sub(db, "user:2")
    add(db, prog, market="ONE_X", fid=1001)
    ls.run_live_settle(db, FakeClient([item("1H", 30, (1, 0))]), NOW)
    sender = FakeSender()
    push.notify_round(db, NOW, sender=sender)
    assert not any(p["kind"] == "goal" for _, p in sender.sent)
    assert db.execute(select(PushEvent).where(PushEvent.kind == "goal")).scalars().first() is not None  # registrato comunque
    push.save_prefs(db, "user:2", {"events": {"goal": True}}, NOW)
    ls.run_live_settle(db, FakeClient([item("2H", 60, (2, 0))]), NOW + timedelta(minutes=10))
    sender2 = FakeSender()
    push.notify_round(db, NOW + timedelta(minutes=10), sender=sender2)
    assert [p["title"] for _, p in sender2.sent] == ["⚽ Casa 2-0 Ospite"]


def test_day_summary_after_22_when_all_closed(db):
    prog = opened(db)
    push.notify_round(db, NOW - timedelta(days=2), sender=FakeSender())
    sub(db, "user:2")
    add(db, prog, fid=1001)
    ls.run_live_settle(db, FakeClient([item("1H", 20, (1, 0), events=[10])]), NOW)
    assert not any(c["kind"] == "day" for c in push.collect(db, NOW))  # alle 15 no
    evening = datetime(2026, 12, 6, 21, 5, tzinfo=timezone.utc)  # 22:05 ora italiana
    day = [c for c in push.collect(db, evening) if c["kind"] == "day"]
    assert len(day) == 1 and day[0]["title"] == "📊 Giornata di Cristian: 1 su 1" and "1 vinte, 0 perse" in day[0]["body"]


def test_expired_subscription_is_switched_off(db):
    prog = opened(db)
    push.notify_round(db, NOW - timedelta(days=2), sender=FakeSender())
    s = sub(db, "user:2")
    add(db, prog, kickoff=NOW + timedelta(hours=2), fid=1002, added_at=NOW)
    push.notify_round(db, NOW, sender=FakeSender("gone"))
    db.refresh(s)
    assert s.disabled_at is not None and push.active_subs(db, "user:2") == []
    # riattivata con una nuova iscrizione dallo stesso dispositivo
    sub(db, "user:2")
    assert len(push.active_subs(db, "user:2")) == 1


def test_subscribe_rejects_bad_payload(db):
    for bad in (None, {}, {"endpoint": "http://x", "keys": {"p256dh": "a", "auth": "b"}}, {"endpoint": "https://x", "keys": {}}):
        with pytest.raises(ValueError):
            push.subscribe(db, "user:2", bad, None, NOW)


def test_vapid_keys_generated_once():
    keys = push.generate_vapid()
    assert len(base64.urlsafe_b64decode(keys["public"] + "==")) == 65
    assert len(base64.urlsafe_b64decode(keys["private"] + "==")) == 32


def test_live_routes_come_before_progression_pid_routes(db, monkeypatch):
    # le rotte generiche /{pid} e /{pid}/{action} delle Progressioni non devono catturare /board e /push/...
    from fastapi.testclient import TestClient

    from app.core.access_control import enforce_api_access
    from app.core.database import get_db
    from app.core.user_auth import KIND_EMERGENCY_ADMIN, Principal
    from app.main import app
    from app.routes import analyst_progression_live as live_routes
    from app.routes.analyst_journal import journal_principal

    monkeypatch.setattr(live_routes, "board", lambda db, uid, now: {"sentinel": "board"})
    monkeypatch.setattr(live_routes, "settle_entries", lambda *a, **k: 0)
    monkeypatch.setattr(push, "send_test", lambda db, owner, now, sender=None: (0, 0))
    app.dependency_overrides[enforce_api_access] = lambda: None
    app.dependency_overrides[journal_principal] = lambda: Principal(kind=KIND_EMERGENCY_ADMIN, is_admin=True)
    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app)
        base = "/api/analyst-journal/progressions"
        assert client.get(f"{base}/board").json() == {"sentinel": "board"}
        cfg = client.get(f"{base}/push/config")
        assert cfg.status_code == 200 and cfg.json()["public_key"] == "pub" and cfg.json()["is_admin"] is True
        assert client.post(f"{base}/push/test").json() == {"sent": 0, "failed": 0, "devices": 0}
        bad = client.post(f"{base}/push/subscribe", json={"subscription": {"endpoint": "http://x"}})
        assert bad.status_code == 400 and bad.json()["detail"] == "Iscrizione non valida"
        ok = client.post(f"{base}/push/subscribe", json={"subscription": {"endpoint": "https://push.example/a", "keys": {"p256dh": "k" * 20, "auth": "a" * 10}}})
        assert ok.json() == {"ok": True, "devices": 1}
        assert client.post(f"{base}/push/prefs", json={"events": {"goal": True}}).json()["prefs"]["events"]["goal"] is True
    finally:
        app.dependency_overrides.clear()
