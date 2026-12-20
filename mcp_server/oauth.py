"""Accesso OAuth al server MCP del Cecchino (dal 20/12/2026): serve a collegarlo come connettore personalizzato
dall'app Claude (telefono, claude.ai, desktop), che non permette di mettere una chiave fissa nell'intestazione.

Flusso (OAuth 2.1 con PKCE e registrazione dinamica del client, quello che l'app Claude si aspetta):
1. Claude chiama /mcp senza chiave: 401 con l'indirizzo dei metadati (WWW-Authenticate).
2. Legge /.well-known/oauth-protected-resource e /.well-known/oauth-authorization-server.
3. Si registra su /register (client pubblico, senza segreto).
4. Apre /authorize nel browser: pagina di accesso con email e password del Cecchino. La password va al backend
   (/api/auth/login, con i suoi blocchi dopo i tentativi sbagliati e il registro degli accessi) e non viene mai
   salvata ne' scritta nei log. Entra solo un account amministratore.
5. Riceve il codice, lo scambia su /token (con la verifica PKCE) per un gettone di accesso (1 ora) e uno di rinnovo.

Niente tabelle: client, codici e gettoni sono firmati con HMAC-SHA256 (chiave OAUTH_SIGNING_KEY o, se manca,
derivata da MCP_ACCESS_TOKEN). Per revocare tutti i collegamenti basta cambiare OAUTH_SIGNING_KEY.
Gli indirizzi di ritorno ammessi sono solo quelli dell'app Claude e quelli locali (Claude Code e desktop): un sito
terzo non puo' farsi consegnare un codice anche se qualcuno inserisce la password sulla sua pagina di accesso.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import logging
import os
import secrets
import time
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

logger = logging.getLogger("cecchino.oauth")

ACCESS_PREFIX = "cko_"
REFRESH_PREFIX = "ckr_"
CLIENT_PREFIX = "ckc_"
CODE_PREFIX = "ckd_"
ACCESS_TTL = 3600  # un'ora: poi l'app lo rinnova da sola
REFRESH_TTL = 60 * 86400  # 60 giorni senza usare il connettore e si rifa' l'accesso
CODE_TTL = 300
CLIENT_TTL = 5 * 365 * 86400
SCOPE = "cecchino"
ALLOWED_HTTPS_HOSTS = {"claude.ai", "claude.com"}
ALLOWED_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}
_used_codes: dict[str, float] = {}  # codici gia' scambiati (un codice vale una volta sola)


def signing_key() -> bytes:
    explicit = os.environ.get("OAUTH_SIGNING_KEY", "").strip()
    if explicit:
        return explicit.encode()
    base = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not base:
        return b""
    return hmac.new(base.encode(), b"cecchino-mcp-oauth-v1", hashlib.sha256).digest()


def enabled() -> bool:
    return bool(signing_key()) and bool(os.environ.get("BACKEND_URL", "").strip())


# --- gettoni firmati --------------------------------------------------------------------------------------------


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(prefix: str, payload: dict[str, Any], key: bytes | None = None) -> str:
    key = key if key is not None else signing_key()
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    mac = _b64(hmac.new(key, f"{prefix}{body}".encode(), hashlib.sha256).digest())
    return f"{prefix}{body}.{mac}"


def unsign(prefix: str, token: str, key: bytes | None = None, now: float | None = None) -> dict[str, Any] | None:
    """Payload del gettone se la firma e' giusta, il tipo e' quello atteso e non e' scaduto; altrimenti None."""
    key = key if key is not None else signing_key()
    if not key or not token or not token.startswith(prefix) or "." not in token:
        return None
    body, _, mac = token[len(prefix):].rpartition(".")
    expected = _b64(hmac.new(key, f"{prefix}{body}".encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(mac.encode(), expected.encode()):
        return None
    try:
        payload = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if float(payload.get("exp", 0)) < (now if now is not None else time.time()):
        return None
    return payload


def access_token_subject(token: str) -> str | None:
    """Email dell'amministratore se il gettone di accesso OAuth e' valido."""
    payload = unsign(ACCESS_PREFIX, token)
    if not payload or payload.get("typ") != "access":
        return None
    return str(payload.get("sub") or "") or None


# --- indirizzi --------------------------------------------------------------------------------------------------


def public_base(request: Request) -> str:
    explicit = os.environ.get("PUBLIC_URL", "").strip().rstrip("/")
    if explicit:
        return explicit
    proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip() or "https"
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host.split(',')[0].strip()}"


def redirect_allowed(uri: str) -> bool:
    try:
        parts = urlsplit(uri)
    except ValueError:
        return False
    if parts.fragment:
        return False
    host = (parts.hostname or "").lower()
    if parts.scheme == "https" and host in ALLOWED_HTTPS_HOSTS:
        return True
    return parts.scheme == "http" and host in ALLOWED_LOOPBACK_HOSTS


def resource_metadata_url(request: Request) -> str:
    # Indirizzo senza "/mcp" in fondo: il bordo di rete di Railway trasforma in "chunked" le risposte degli indirizzi
    # che finiscono con /mcp e su HTTP/2 chiude male la connessione (verificato il 20/12/2026, anche su /x/mcp).
    return f"{public_base(request)}/.well-known/oauth-protected-resource"


def unauthorized(request: Request) -> JSONResponse:
    return JSONResponse(
        {"error": "non autorizzato"},
        status_code=401,
        headers={"WWW-Authenticate": f'Bearer resource_metadata="{resource_metadata_url(request)}"'},
    )


# --- metadati ---------------------------------------------------------------------------------------------------


async def protected_resource(request: Request) -> Response:
    base = public_base(request)
    return JSONResponse({
        "resource": f"{base}/mcp",
        "authorization_servers": [base],
        "scopes_supported": [SCOPE],
        "bearer_methods_supported": ["header"],
        "resource_name": "Cecchino",
    })


async def authorization_server(request: Request) -> Response:
    base = public_base(request)
    return JSONResponse({
        "issuer": base,
        "authorization_endpoint": f"{base}/authorize",
        "token_endpoint": f"{base}/token",
        "registration_endpoint": f"{base}/register",
        "scopes_supported": [SCOPE],
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
    })


def _oauth_error(error: str, description: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": error, "error_description": description}, status_code=status,
                        headers={"Cache-Control": "no-store"})


# --- registrazione del client -----------------------------------------------------------------------------------


async def register(request: Request) -> Response:
    try:
        meta = await request.json()
    except (ValueError, json.JSONDecodeError):
        return _oauth_error("invalid_client_metadata", "corpo JSON non valido")
    if not isinstance(meta, dict):
        return _oauth_error("invalid_client_metadata", "corpo JSON non valido")
    uris = meta.get("redirect_uris")
    if not isinstance(uris, list) or not uris or not all(isinstance(u, str) for u in uris):
        return _oauth_error("invalid_redirect_uri", "servono redirect_uris")
    bad = [u for u in uris if not redirect_allowed(u)]
    if bad:
        logger.warning("registrazione rifiutata, indirizzi di ritorno non ammessi: %s", bad)
        return _oauth_error("invalid_redirect_uri", "indirizzo di ritorno non ammesso: solo l'app Claude o indirizzi locali")
    name = str(meta.get("client_name") or "Claude")[:80]
    now = int(time.time())
    client_id = sign(CLIENT_PREFIX, {"typ": "client", "uris": uris[:10], "name": name, "iat": now, "exp": now + CLIENT_TTL})
    return JSONResponse({
        "client_id": client_id,
        "client_id_issued_at": now,
        "client_name": name,
        "redirect_uris": uris[:10],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
        "scope": SCOPE,
    }, status_code=201)


def _client(client_id: str) -> dict[str, Any] | None:
    payload = unsign(CLIENT_PREFIX, client_id)
    if not payload or payload.get("typ") != "client":
        return None
    return payload


# --- pagina di accesso ------------------------------------------------------------------------------------------

_AUTH_FIELDS = ("client_id", "redirect_uri", "state", "code_challenge", "code_challenge_method", "scope", "resource")

_PAGE = """<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Collega Claude al Cecchino</title>
<style>
body{{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;font-size:14px;background:#f4f6f2;color:#1c2a1f;
display:flex;min-height:100vh;align-items:center;justify-content:center;padding:16px;box-sizing:border-box}}
.card{{background:#fff;border-radius:12px;box-shadow:0 2px 12px rgba(0,0,0,.08);padding:24px;width:100%;max-width:380px}}
h1{{font-size:18px;margin:0 0 6px}}p{{margin:0 0 16px;color:#4a5a4e;line-height:1.45}}
label{{display:block;font-size:13px;margin:12px 0 4px;color:#4a5a4e}}
input{{width:100%;box-sizing:border-box;padding:10px 12px;border:1px solid #c9d3cb;border-radius:8px;font-size:16px}}
button{{margin-top:18px;width:100%;padding:12px;border:0;border-radius:8px;background:#1f7a3a;color:#fff;font-size:15px;font-weight:600}}
.err{{background:#fdecea;color:#8a1c12;border-radius:8px;padding:10px 12px;margin-bottom:12px;line-height:1.4}}
.note{{font-size:13px;margin-top:14px;color:#6b7a6f}}
</style></head><body><form class="card" method="post" action="/authorize">
<h1>Collega Claude al Cecchino</h1>
<p><b>{client}</b> chiede di leggere i dati del Cecchino e di salvare i giudizi dell'analista della V5.</p>
{error}
<label for="email">Email</label><input id="email" name="email" type="email" autocomplete="username" required value="{email}">
<label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password" required>
{hidden}
<button type="submit">Accedi e collega</button>
<div class="note">Serve un account amministratore. La password va solo al Cecchino e non viene salvata.</div>
</form></body></html>"""


def _page(params: dict[str, str], client_name: str, error: str = "", email: str = "", status: int = 200) -> HTMLResponse:
    hidden = "".join(
        f'<input type="hidden" name="{k}" value="{html.escape(params.get(k, ""), quote=True)}">' for k in _AUTH_FIELDS
    )
    body = _PAGE.format(
        client=html.escape(client_name),
        error=f'<div class="err">{html.escape(error)}</div>' if error else "",
        email=html.escape(email, quote=True),
        hidden=hidden,
    )
    return HTMLResponse(body, status_code=status, headers={
        "X-Frame-Options": "DENY",
        "Content-Security-Policy": "frame-ancestors 'none'",
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
    })


def _check_request(params: dict[str, str]) -> tuple[dict[str, Any] | None, str | None, str | None]:
    """(client, redirect_uri, errore). Con errore non si torna mai a un indirizzo non verificato."""
    client = _client(params.get("client_id", ""))
    if client is None:
        return None, None, "Collegamento non riconosciuto: rimuovi il connettore dall'app Claude e aggiungilo di nuovo."
    uris = list(client.get("uris") or [])
    redirect_uri = params.get("redirect_uri") or (uris[0] if len(uris) == 1 else "")
    if redirect_uri not in uris or not redirect_allowed(redirect_uri):
        return None, None, "Indirizzo di ritorno non valido."
    if params.get("response_type", "code") != "code":
        return client, redirect_uri, "unsupported_response_type"
    if not params.get("code_challenge") or params.get("code_challenge_method", "S256") != "S256":
        return client, redirect_uri, "invalid_request"
    return client, redirect_uri, None


def _redirect_error(redirect_uri: str, error: str, state: str) -> RedirectResponse:
    query = {"error": error}
    if state:
        query["state"] = state
    sep = "&" if "?" in redirect_uri else "?"
    return RedirectResponse(f"{redirect_uri}{sep}{urlencode(query)}", status_code=302)


async def authorize_get(request: Request) -> Response:
    params = {k: v for k, v in request.query_params.items()}
    client, redirect_uri, error = _check_request(params)
    if client is None or redirect_uri is None:
        return _page(params, "Un'applicazione", error=error or "Richiesta non valida.", status=400)
    if error:
        return _redirect_error(redirect_uri, error, params.get("state", ""))
    params["redirect_uri"] = redirect_uri
    return _page(params, str(client.get("name") or "Claude"))


async def _backend_admin_login(request: Request, email: str, password: str) -> tuple[bool, str]:
    """Controlla email e password sul backend; vale solo un account amministratore. Chiude subito la sessione aperta."""
    backend = os.environ.get("BACKEND_URL", "").rstrip("/")
    forwarded = request.headers.get("x-forwarded-for") or (request.client.host if request.client else "")
    headers = {"User-Agent": "Cecchino MCP (connettore Claude)"}
    if forwarded:
        headers["X-Forwarded-For"] = forwarded.split(",")[0].strip()
    try:
        async with httpx.AsyncClient(base_url=backend, timeout=20.0) as c:
            r = await c.post("/api/auth/login", json={"email": email, "password": password}, headers=headers)
            if r.status_code != 200:
                try:
                    message = str(r.json().get("message") or "")
                except ValueError:
                    message = ""
                return False, message or "Email o password non corrette."
            cookie = "; ".join(f"{name}={value}" for name, value in r.cookies.items())
            auth = {**headers, "Cookie": cookie}
            me = await c.get("/api/auth/me", headers=auth)
            body = me.json() if me.status_code == 200 else {}
            await c.post("/api/auth/logout", headers=auth)  # la sessione serviva solo a sapere chi e'
    except (httpx.HTTPError, ValueError):
        logger.exception("backend non raggiungibile durante l'accesso OAuth")
        return False, "Il Cecchino non risponde: riprova fra qualche minuto."
    if not body.get("authenticated"):
        return False, "Accesso non riuscito."
    if not body.get("is_admin"):
        return False, "Questo account non è amministratore: il connettore è riservato all'amministratore."
    if body.get("must_change_password"):
        return False, "Prima cambia la password provvisoria nel Cecchino, poi torna qui."
    return True, ""


async def _form(request: Request) -> dict[str, str]:
    raw = (await request.body()).decode("utf-8", errors="replace")
    return {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}


async def authorize_post(request: Request) -> Response:
    form = await _form(request)
    params = {k: form.get(k, "") for k in _AUTH_FIELDS}
    client, redirect_uri, error = _check_request(params)
    if client is None or redirect_uri is None:
        return _page(params, "Un'applicazione", error=error or "Richiesta non valida.", status=400)
    if error:
        return _redirect_error(redirect_uri, error, params.get("state", ""))
    params["redirect_uri"] = redirect_uri
    email = form.get("email", "").strip().lower()
    password = form.get("password", "")
    ok, message = await _backend_admin_login(request, email, password)
    if not ok:
        logger.info("accesso OAuth rifiutato per %s", email or "?")
        return _page(params, str(client.get("name") or "Claude"), error=message, email=email, status=401)
    now = int(time.time())
    code = sign(CODE_PREFIX, {
        "typ": "code", "cid": hashlib.sha256(params["client_id"].encode()).hexdigest()[:32], "uri": redirect_uri,
        "chal": params["code_challenge"], "sub": email, "scope": SCOPE, "nonce": secrets.token_urlsafe(8),
        "exp": now + CODE_TTL,
    })
    logger.info("accesso OAuth concesso a %s", email)
    query = {"code": code}
    if params.get("state"):
        query["state"] = params["state"]
    sep = "&" if "?" in redirect_uri else "?"
    return RedirectResponse(f"{redirect_uri}{sep}{urlencode(query)}", status_code=302)


# --- gettoni ----------------------------------------------------------------------------------------------------


def pkce_ok(verifier: str, challenge: str) -> bool:
    if not verifier or not challenge:
        return False
    digest = _b64(hashlib.sha256(verifier.encode()).digest())
    return hmac.compare_digest(digest.encode(), challenge.encode())


def _tokens(sub: str, cid: str) -> dict[str, Any]:
    now = int(time.time())
    return {
        "access_token": sign(ACCESS_PREFIX, {"typ": "access", "sub": sub, "cid": cid, "exp": now + ACCESS_TTL}),
        "token_type": "Bearer",
        "expires_in": ACCESS_TTL,
        "refresh_token": sign(REFRESH_PREFIX, {"typ": "refresh", "sub": sub, "cid": cid, "exp": now + REFRESH_TTL,
                                               "nonce": secrets.token_urlsafe(8)}),
        "scope": SCOPE,
    }


def _forget_old_codes(now: float) -> None:
    for code, exp in list(_used_codes.items()):
        if exp < now:
            _used_codes.pop(code, None)


async def token(request: Request) -> Response:
    form = await _form(request)
    if not form:
        try:
            data = await request.json()
            form = {k: str(v) for k, v in data.items()} if isinstance(data, dict) else {}
        except (ValueError, json.JSONDecodeError):
            form = {}
    grant = form.get("grant_type", "")
    client_id = form.get("client_id", "")
    if _client(client_id) is None:
        return _oauth_error("invalid_client", "client sconosciuto", status=401)
    cid = hashlib.sha256(client_id.encode()).hexdigest()[:32]
    now = time.time()

    if grant == "authorization_code":
        code = form.get("code", "")
        payload = unsign(CODE_PREFIX, code)
        if not payload or payload.get("typ") != "code" or payload.get("cid") != cid:
            return _oauth_error("invalid_grant", "codice non valido o scaduto")
        if form.get("redirect_uri") and form.get("redirect_uri") != payload.get("uri"):
            return _oauth_error("invalid_grant", "indirizzo di ritorno diverso")
        if not pkce_ok(form.get("code_verifier", ""), str(payload.get("chal") or "")):
            return _oauth_error("invalid_grant", "verifica PKCE fallita")
        _forget_old_codes(now)
        digest = hashlib.sha256(code.encode()).hexdigest()
        if digest in _used_codes:
            return _oauth_error("invalid_grant", "codice gia' usato")
        _used_codes[digest] = float(payload.get("exp", now + CODE_TTL))
        return JSONResponse(_tokens(str(payload["sub"]), cid), headers={"Cache-Control": "no-store"})

    if grant == "refresh_token":
        payload = unsign(REFRESH_PREFIX, form.get("refresh_token", ""))
        if not payload or payload.get("typ") != "refresh" or payload.get("cid") != cid:
            return _oauth_error("invalid_grant", "gettone di rinnovo non valido o scaduto")
        return JSONResponse(_tokens(str(payload["sub"]), cid), headers={"Cache-Control": "no-store"})

    return _oauth_error("unsupported_grant_type", "servono authorization_code o refresh_token")


OPEN_PATHS = {
    "/.well-known/oauth-protected-resource",
    "/.well-known/oauth-protected-resource/mcp",
    "/.well-known/oauth-authorization-server",
    "/.well-known/oauth-authorization-server/mcp",
    "/.well-known/openid-configuration",
    "/register",
    "/authorize",
    "/token",
}


def routes() -> list[Route]:
    return [
        Route("/.well-known/oauth-protected-resource", protected_resource, methods=["GET"]),
        Route("/.well-known/oauth-protected-resource/mcp", protected_resource, methods=["GET"]),
        Route("/.well-known/oauth-authorization-server", authorization_server, methods=["GET"]),
        Route("/.well-known/oauth-authorization-server/mcp", authorization_server, methods=["GET"]),
        Route("/.well-known/openid-configuration", authorization_server, methods=["GET"]),
        Route("/register", register, methods=["POST"]),
        Route("/authorize", authorize_get, methods=["GET"]),
        Route("/authorize", authorize_post, methods=["POST"]),
        Route("/token", token, methods=["POST"]),
    ]
