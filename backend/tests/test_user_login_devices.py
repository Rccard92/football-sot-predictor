"""Accessi da piu' dispositivi (06/12/2026, caso Cristian: iPhone + iPad + PC).

- Nessun limite di dispositivi (scelta dell'utente): tutti restano collegati insieme. Se si rimette un limite
  (USER_MAX_DEVICES > 0), l'accesso in piu' scollega il meno usato di recente.
- /auth/me spiega perche' un dispositivo non e' piu' collegato (limite, password cambiata, revoca, scaduta),
  ma non dopo un logout volontario.
- Dopo il cambio password il dispositivo che l'ha cambiata resta dentro, gli altri devono usare la nuova.
- Password errata: messaggio con i tentativi rimasti; il blocco viene registrato; dopo la finestra di 5 minuti
  il conteggio riparte da zero (prima un solo errore ribloccava subito).
"""

from __future__ import annotations

import json
import time

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

from app.core import user_auth
from app.core.config import Settings
from app.core.user_auth import USER_SESSION_COOKIE, hash_password
from app.models.app_user import AppLoginEvent, AppUser, AppUserSession
from app.routes import auth as auth_routes

EMAIL = "cri@x.it"
TEMP_PW = "Provvisoria123"
NEW_PW = "SceltaDaMe2026"


def _settings(**kw) -> Settings:
    return Settings(app_env="development", auth_enforced=True, **kw)


def _req(token: str = "", ua: str = "test", ip: str = "1.2.3.4") -> Request:
    headers = [(b"user-agent", ua.encode())]
    if token:
        headers.append((b"cookie", f"{USER_SESSION_COOKIE}={token}".encode()))
    return Request({"type": "http", "method": "POST", "path": "/", "headers": headers, "client": (ip, 1), "query_string": b""})


def _token(resp) -> str:
    cookie = resp.headers.get("set-cookie") or ""
    return cookie.split(f"{USER_SESSION_COOKIE}=", 1)[1].split(";", 1)[0]


def _body(resp) -> dict:
    return resp if isinstance(resp, dict) else json.loads(resp.body)  # /auth/me restituisce un dict


@pytest.fixture(autouse=True)
def _clean_lockout():
    user_auth._failed.clear()
    yield
    user_auth._failed.clear()


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for m in (AppUser, AppUserSession, AppLoginEvent):
        m.__table__.create(engine)
    s = sessionmaker(bind=engine, expire_on_commit=False)()
    s.add(
        AppUser(
            id=1, email=EMAIL, first_name="Cristian", last_name="Prova", role="user", tabs_json=["diario-analisi"],
            password_hash=hash_password(TEMP_PW), must_change_password=True, is_active=True,
        )
    )
    s.commit()
    yield s
    s.close()


def _login(db, pw: str, ua: str, settings: Settings | None = None):
    return auth_routes.login(_req(ua=ua), {"email": EMAIL, "password": pw}, db, settings or _settings())


def test_default_no_device_limit():
    assert Settings().user_max_devices == 0
    assert user_auth.max_devices_limit(_settings()) is None


def test_no_limit_all_devices_stay_connected_together(db):
    s = _settings()
    tokens = [_token(_login(db, TEMP_PW, f"dispositivo-{i}", s)) for i in range(10)]
    for t in tokens:
        assert _body(auth_routes.me(_req(t), db, s))["authenticated"] is True
    reasons = [r for r in db.execute(select(AppUserSession.revoke_reason)).scalars()]
    assert reasons == [None] * 10


def test_with_a_limit_the_extra_device_kicks_oldest(db):
    s = _settings(user_max_devices=3)
    tokens = [_token(_login(db, TEMP_PW, ua, s)) for ua in ("iphone", "ipad", "pc")]
    for t in tokens:
        assert _body(auth_routes.me(_req(t), db, s))["authenticated"] is True
    fourth = _token(_login(db, TEMP_PW, "altro", s))
    assert _body(auth_routes.me(_req(fourth), db, s))["authenticated"] is True
    kicked = _body(auth_routes.me(_req(tokens[0]), db, s))
    assert kicked["authenticated"] is False
    assert kicked["session_ended"] == "limite_dispositivi" and kicked["max_devices"] == 3
    assert _body(auth_routes.me(_req(tokens[1]), db, s))["authenticated"] is True


def test_password_change_keeps_this_device_and_explains_to_others(db):
    s = _settings()
    pc = _token(_login(db, TEMP_PW, "pc", s))
    ipad = _token(_login(db, TEMP_PW, "ipad", s))
    resp = auth_routes.change_password(_req(pc), {"current_password": TEMP_PW, "new_password": NEW_PW}, db, s)
    assert resp.status_code == 200 and _body(resp)["authenticated"] is True
    ended = _body(auth_routes.me(_req(ipad), db, s))
    assert ended["authenticated"] is False and ended["session_ended"] == "password"
    # la provvisoria non vale piu', la nuova si'
    wrong = _login(db, TEMP_PW, "ipad", s)
    assert wrong.status_code == 401 and "primo accesso" in _body(wrong)["message"]
    assert _login(db, NEW_PW, "ipad", s).status_code == 200


def test_logout_is_not_explained(db):
    s = _settings()
    t = _token(_login(db, TEMP_PW, "pc", s))
    auth_routes.logout(_req(t), db, s)
    out = _body(auth_routes.me(_req(t), db, s))
    assert out["authenticated"] is False and "session_ended" not in out


def test_wrong_password_counts_down_then_blocks_and_logs(db):
    s = _settings()
    for left in (4, 3, 2, 1):
        resp = _login(db, "sbagliata99", "ipad", s)
        assert resp.status_code == 401 and f"Tentativi rimasti prima di un blocco di 5 minuti: {left}." in _body(resp)["message"]
    assert _login(db, "sbagliata99", "ipad", s).status_code == 401
    blocked = _login(db, TEMP_PW, "iphone", s)  # anche con la password giusta, anche da un altro dispositivo
    assert blocked.status_code == 429 and "tutti i dispositivi" in _body(blocked)["message"]
    reasons = [e.reason for e in db.execute(select(AppLoginEvent).order_by(AppLoginEvent.id)).scalars()]
    assert reasons.count("password_errata") == 5 and reasons[-1] == "bloccato"


def test_counter_restarts_after_lockout_window(db):
    key = f"email:{EMAIL}"
    user_auth._failed[key] = (user_auth.MAX_FAILED_LOGINS, time.time() - 1)  # blocco gia' finito
    user_auth._failed["ip:1.2.3.4"] = (user_auth.MAX_FAILED_LOGINS, time.time() - 1)
    resp = _login(db, "sbagliata99", "ipad")
    assert resp.status_code == 401  # un solo errore dopo il blocco non riblocca
    assert user_auth.failed_logins_left(key) == user_auth.MAX_FAILED_LOGINS - 1
    assert _login(db, TEMP_PW, "ipad").status_code == 200
