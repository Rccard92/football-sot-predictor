from __future__ import annotations

import logging
import threading
import time
from typing import Any
from urllib.parse import urljoin

import httpx

from app.core.config import get_settings
from app.services.api_usage_context import ApiUsageContext
from app.services.api_usage_service import record_api_usage_event_detached

logger = logging.getLogger(__name__)

# Endpoint che non consumano la quota giornaliera: non si registrano.
FREE_ENDPOINTS = frozenset({"status"})

TRANSIENT_STATUS = {429, 500, 502, 503, 504}
MAX_RETRIES = 3
BACKOFF_BASE_S = 0.5

# Limite al minuto per chiave (300 sul piano Pro), condiviso da tutti i servizi
# che usano la stessa chiave. Un 429 non è mai "dato assente": si attende che la
# finestra del minuto si liberi e si ritenta.
RATE_LIMIT_WAITS_S = (5.0, 10.0, 15.0, 20.0, 30.0, 30.0)
RATE_LIMIT_LOW_WATERMARK = 12
RATE_LIMIT_LOW_SLEEP_S = 6.0
_MINUTE_REMAINING_HEADER = "x-ratelimit-remaining"
_rate_state_lock = threading.Lock()
_rate_state: dict[str, float | None] = {"remaining": None, "observed_at": 0.0}


def _observe_minute_remaining(headers: dict[str, str]) -> None:
    raw = headers.get(_MINUTE_REMAINING_HEADER)
    if raw is None:
        return
    try:
        remaining = float(str(raw).strip())
    except (TypeError, ValueError):
        return
    with _rate_state_lock:
        _rate_state["remaining"] = remaining
        _rate_state["observed_at"] = time.monotonic()


def _pace_before_request() -> None:
    """Rallenta se l'ultima risposta indicava la finestra al minuto quasi esaurita."""
    with _rate_state_lock:
        remaining = _rate_state["remaining"]
        observed_at = float(_rate_state["observed_at"] or 0.0)
    if remaining is None or remaining > RATE_LIMIT_LOW_WATERMARK:
        return
    if time.monotonic() - observed_at > 60.0:
        return
    time.sleep(RATE_LIMIT_LOW_SLEEP_S)
    with _rate_state_lock:
        # Dopo la pausa la prossima risposta aggiorna il valore reale.
        _rate_state["remaining"] = None


def _rate_limit_wait_seconds(resp: httpx.Response, wait_index: int) -> float:
    ra = resp.headers.get("Retry-After")
    if ra and ra.strip().isdigit():
        return max(1.0, min(60.0, float(ra)))
    return RATE_LIMIT_WAITS_S[min(wait_index, len(RATE_LIMIT_WAITS_S) - 1)]

_QUOTA_REMAINING_HEADERS = (
    "x-ratelimit-requests-remaining",
    "x-ratelimit-remaining",
    "x-requests-remaining",
)

_QUOTA_EXHAUSTED_MESSAGE_FRAGMENTS = (
    "request limit",
    "requests limit",
    "quota",
    "you have reached the limit",
    "daily limit",
    "rate limit exceeded for day",
    "too many requests for your plan",
)


class ApiFootballError(Exception):
    """Errore chiamata API-Football (HTTP o payload)."""


class ApiFootballRateLimited(ApiFootballError):
    """Limite al minuto ancora attivo dopo tutte le attese: dato non letto, non assente."""


class ApiFootballQuotaExhausted(ApiFootballError):
    """Quota giornaliera provider realmente esaurita (non rate-limit transiente)."""

    def __init__(
        self,
        message: str,
        *,
        endpoint: str | None = None,
        status_code: int | None = None,
        provider_errors: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.endpoint = endpoint
        self.status_code = status_code
        self.provider_errors = provider_errors
        self.headers = headers or {}


def _header_map(resp: httpx.Response) -> dict[str, str]:
    return {str(k).lower(): str(v) for k, v in resp.headers.items()}


def _remaining_from_headers(headers: dict[str, str]) -> int | None:
    for key in _QUOTA_REMAINING_HEADERS:
        raw = headers.get(key)
        if raw is None:
            continue
        try:
            return int(str(raw).strip())
        except (TypeError, ValueError):
            continue
    return None


def _errors_indicate_quota_exhausted(errors: Any) -> bool:
    """True solo se il payload errors conferma esaurimento richieste/piano."""
    if not errors:
        return False
    if isinstance(errors, dict):
        if "requests" in errors:
            return True
        texts = [str(v).lower() for v in errors.values()]
        keys = [str(k).lower() for k in errors.keys()]
    elif isinstance(errors, list):
        texts = [str(v).lower() for v in errors]
        keys = []
    else:
        texts = [str(errors).lower()]
        keys = []

    blob = " ".join(keys + texts)
    return any(frag in blob for frag in _QUOTA_EXHAUSTED_MESSAGE_FRAGMENTS)


def is_provider_quota_exhausted(
    *,
    status_code: int | None,
    errors: Any = None,
    headers: dict[str, str] | None = None,
) -> bool:
    """Classifica esaurimento quota reale del provider.

    Non considera automaticamente quota esaurita un 429 generico, timeout,
    5xx, auth fallita o payload vuoto.
    """
    hdrs = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    remaining = _remaining_from_headers(hdrs)

    if _errors_indicate_quota_exhausted(errors):
        return True

    if remaining is not None and remaining <= 0 and status_code in (429, 403):
        return True

    return False


class ApiFootballClient:
    """Client HTTP per API-Sports / API-Football v3."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout_s: float = 60.0,
        usage_db: Any | None = None,
        usage_context: ApiUsageContext | None = None,
        single_attempt: bool = False,
    ) -> None:
        # single_attempt (12/12/2026): chi aspetta davanti a una pagina non fa ritentativi ne' attese del limite al
        # minuto (fino a 110 secondi): se il provider non risponde subito si riprova al controllo dopo.
        self._max_attempts = 1 if single_attempt else MAX_RETRIES
        self._rate_limit_waits = 0 if single_attempt else len(RATE_LIMIT_WAITS_S)
        settings = get_settings()
        self._base_url = (base_url or settings.api_football_base_url).rstrip("/") + "/"
        self._api_key = api_key if api_key is not None else settings.api_football_key
        self._timeout = timeout_s
        self._usage_db = usage_db
        self._usage_context = usage_context or ApiUsageContext(record_events=False)

    def _headers(self) -> dict[str, str]:
        return {"x-apisports-key": self._api_key}

    def set_usage_context(self, ctx: ApiUsageContext | None) -> None:
        self._usage_context = ctx or ApiUsageContext(record_events=False)

    def set_usage_db(self, db: Any | None) -> None:
        # Dal 20/10/2026 gli eventi d'uso si scrivono in una sessione propria; resta per compatibilita'.
        self._usage_db = db

    def _record_usage(
        self,
        *,
        path: str,
        params: dict[str, Any] | None,
        status_code: int | None,
        duration_ms: int,
    ) -> None:
        """Registra ogni risposta del provider, anche errori e 429 (dal 20/10/2026).

        Prima si registrava solo con un contesto attivo e nella sessione del chiamante: le chiamate senza contesto
        e quelle di una transazione poi annullata sparivano. Ora si scrive sempre, in una sessione propria; il
        contesto aggiunge solo job, giorno, partita e campionato. `status` e' gratuita e non si conta.
        """
        if path.split("?", 1)[0] in FREE_ENDPOINTS:
            return
        ctx = self._usage_context or ApiUsageContext()
        record_api_usage_event_detached(
            endpoint=path,
            params=params,
            status_code=status_code,
            duration_ms=duration_ms,
            scan_date=ctx.scan_date,
            job_id=ctx.job_id,
            provider_fixture_id=ctx.provider_fixture_id,
            provider_league_id=ctx.provider_league_id,
            cache_hit=ctx.cache_hit,
            negative_cache_hit=ctx.negative_cache_hit,
        )

    def _raise_quota_if_needed(
        self,
        *,
        path: str,
        resp: httpx.Response,
        errors: Any = None,
    ) -> None:
        headers = _header_map(resp)
        if not is_provider_quota_exhausted(
            status_code=resp.status_code,
            errors=errors,
            headers=headers,
        ):
            return
        raise ApiFootballQuotaExhausted(
            "API-Football ha confermato che non sono disponibili altre richieste.",
            endpoint=path,
            status_code=resp.status_code,
            provider_errors=errors,
            headers=headers,
        )

    def get(self, endpoint: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not (self._api_key or "").strip():
            raise ApiFootballError("API_FOOTBALL_KEY non configurata")

        path = endpoint.lstrip("/")
        url = urljoin(self._base_url, path)
        query = {k: v for k, v in (params or {}).items() if v is not None}
        last_exc: Exception | None = None
        attempt = 0
        rate_limit_waits = 0

        while attempt < self._max_attempts:
            attempt += 1
            _pace_before_request()
            started = time.perf_counter()
            try:
                with httpx.Client(timeout=self._timeout) as client:
                    resp = client.get(url, params=query, headers=self._headers())
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                logger.info(
                    "api_football GET %s status=%s ms=%s attempt=%s params=%s",
                    path,
                    resp.status_code,
                    elapsed_ms,
                    attempt,
                    list(query.keys()),
                )
                # Una riga per ogni risposta ricevuta (anche 429, 5xx e ritentativi): il provider le conta tutte.
                self._record_usage(
                    path=path,
                    params=query,
                    status_code=resp.status_code,
                    duration_ms=elapsed_ms,
                )
                try:
                    _observe_minute_remaining(_header_map(resp))
                except Exception:
                    pass

                # Controlla quota provider prima dei retry transienti.
                errors_preview: Any = None
                if "application/json" in (resp.headers.get("content-type") or ""):
                    try:
                        preview = resp.json()
                        if isinstance(preview, dict):
                            errors_preview = preview.get("errors")
                    except Exception:
                        errors_preview = None
                self._raise_quota_if_needed(
                    path=path,
                    resp=resp,
                    errors=errors_preview,
                )

                if resp.status_code == 429:
                    # Limite al minuto: attese dedicate che non consumano i ritentativi.
                    if rate_limit_waits < self._rate_limit_waits:
                        wait = _rate_limit_wait_seconds(resp, rate_limit_waits)
                        rate_limit_waits += 1
                        attempt -= 1
                        logger.warning(
                            "api_football rate limited %s wait=%.0fs n=%s",
                            path,
                            wait,
                            rate_limit_waits,
                        )
                        time.sleep(wait)
                        continue
                    raise ApiFootballRateLimited(
                        f"HTTP 429: limite al minuto API-Football ancora attivo su {path}",
                    )

                if resp.status_code in TRANSIENT_STATUS and attempt < self._max_attempts:
                    wait = BACKOFF_BASE_S * (2 ** (attempt - 1))
                    time.sleep(wait)
                    continue

                resp.raise_for_status()
                data = resp.json()
                errors = data.get("errors")
                if errors:
                    self._raise_quota_if_needed(
                        path=path,
                        resp=resp,
                        errors=errors,
                    )
                    raise ApiFootballError(f"API errors: {errors}")
                return data
            except (ApiFootballQuotaExhausted, ApiFootballRateLimited):
                raise
            except httpx.HTTPStatusError as e:
                last_exc = e
                if e.response is not None:
                    try:
                        err_body = e.response.json()
                        err_errors = err_body.get("errors") if isinstance(err_body, dict) else None
                    except Exception:
                        err_errors = None
                    self._raise_quota_if_needed(
                        path=path,
                        resp=e.response,
                        errors=err_errors,
                    )
                if e.response is not None and e.response.status_code in TRANSIENT_STATUS and attempt < self._max_attempts:
                    wait = BACKOFF_BASE_S * (2 ** (attempt - 1))
                    time.sleep(wait)
                    continue
                logger.warning(
                    "api_football HTTP error %s",
                    e.response.status_code if e.response else "?",
                )
                raise ApiFootballError(
                    f"HTTP {e.response.status_code if e.response else 'error'}",
                ) from e
            except httpx.RequestError as e:
                last_exc = e
                if attempt < self._max_attempts:
                    time.sleep(BACKOFF_BASE_S * (2 ** (attempt - 1)))
                    continue
                logger.exception("api_football request failed")
                raise ApiFootballError("Errore di rete verso API-Football") from e

        raise ApiFootballError("Ritentativi esauriti") from last_exc

    def get_all_pages(self, endpoint: str, params: dict[str, Any] | None = None) -> list[Any]:
        base_params = dict(params or {})
        page = int(base_params.pop("page", 1))
        merged: list[Any] = []

        while True:
            body = self.get(endpoint, {**base_params, "page": page})
            merged.extend(body.get("response") or [])
            paging = body.get("paging") or {}
            current = int(paging.get("current") or page)
            total = int(paging.get("total") or 1)
            if current >= total:
                break
            page = current + 1

        return merged

    def get_league(self, country: str, search: str, season: int) -> list[dict[str, Any]]:
        from app.services.competition_discover_helpers import build_leagues_query_params

        params = build_leagues_query_params(country, search, season)
        return self.get_all_pages("leagues", params)

    def get_teams(self, league_id: int, season: int) -> list[dict[str, Any]]:
        """GET /teams (singola richiesta; l'API non accetta paginazione `page`)."""
        body = self.get("teams", {"league": league_id, "season": season})
        return list(body.get("response") or [])

    def get_fixtures(self, league_id: int, season: int, status: str | None = None) -> list[dict[str, Any]]:
        """GET /fixtures (singola richiesta; senza parametro `page`)."""
        body = self.get("fixtures", {"league": league_id, "season": season, "status": status})
        return list(body.get("response") or [])

    def get_fixtures_by_date(
        self,
        date: str,
        timezone: str = "Europe/Rome",
    ) -> list[dict[str, Any]]:
        """GET /fixtures?date=YYYY-MM-DD — partite del giorno."""
        body = self.get("fixtures", {"date": date, "timezone": timezone})
        return list(body.get("response") or [])

    def get_fixture_by_id(self, api_fixture_id: int) -> dict[str, Any] | None:
        """GET /fixtures?id={api_fixture_id} — dettaglio singola partita."""
        body = self.get("fixtures", {"id": int(api_fixture_id)})
        items = body.get("response") or []
        if not items:
            return None
        first = items[0]
        return first if isinstance(first, dict) else None

    def get_fixtures_by_ids(self, api_fixture_ids: list[int]) -> list[dict[str, Any]]:
        """GET /fixtures?ids=a-b-c (al massimo 20) — partite complete: eventi, formazioni, statistiche, giocatori."""
        ids = "-".join(str(int(i)) for i in list(api_fixture_ids)[:20])
        body = self.get("fixtures", {"ids": ids})
        return list(body.get("response") or [])

    def get_fixture_statistics(self, fixture_id: int) -> list[dict[str, Any]]:
        body = self.get("fixtures/statistics", {"fixture": fixture_id})
        return list(body.get("response") or [])

    def get_fixture_events(self, fixture_id: int) -> list[dict[str, Any]]:
        """GET /fixtures/events — cartellini per squadra/giocatore."""
        body = self.get("fixtures/events", {"fixture": int(fixture_id)})
        return list(body.get("response") or [])

    def get_fixture_players(self, fixture_id: int) -> list[dict[str, Any]]:
        body = self.get("fixtures/players", {"fixture": fixture_id})
        return list(body.get("response") or [])

    def get_player_squads(self, team_api_id: int) -> list[dict[str, Any]]:
        """GET /players/squads — una o più entry {team, players}."""
        body = self.get("players/squads", {"team": team_api_id})
        return list(body.get("response") or [])

    def get_fixture_lineups(self, fixture_id: int) -> list[dict[str, Any]]:
        body = self.get("fixtures/lineups", {"fixture": fixture_id})
        return list(body.get("response") or [])

    def get_odds_bookmakers(self) -> list[dict[str, Any]]:
        """GET /odds/bookmakers — elenco bookmaker disponibili su API-Sports."""
        body = self.get("odds/bookmakers")
        return list(body.get("response") or [])

    def get_fixture_odds(
        self,
        api_fixture_id: int,
        bookmaker_id: int,
    ) -> list[dict[str, Any]]:
        """GET /odds — quote per fixture e bookmaker (API-Football)."""
        body = self.get(
            "odds",
            {"fixture": int(api_fixture_id), "bookmaker": int(bookmaker_id)},
        )
        return list(body.get("response") or [])

    def get_fixture_odds_by_fixture(self, api_fixture_id: int) -> list[dict[str, Any]]:
        """GET /odds — quote per fixture (tutti i bookmaker nel payload)."""
        body = self.get("odds", {"fixture": int(api_fixture_id)})
        return list(body.get("response") or [])

    @staticmethod
    def injuries_response_items(body: dict[str, Any]) -> tuple[list[dict[str, Any]], list[Any]]:
        """Normalizza response injuries + eventuali errori nel body."""
        errs = body.get("errors")
        err_list: list[Any] = []
        if errs:
            if isinstance(errs, dict):
                err_list = [f"{k}: {v}" for k, v in errs.items()]
            elif isinstance(errs, list):
                err_list = list(errs)
            else:
                err_list = [str(errs)]
        items = body.get("response") or []
        if not isinstance(items, list):
            items = []
        return [x for x in items if isinstance(x, dict)], err_list

    def get_injuries(self, league: int, season: int) -> list[dict[str, Any]]:
        """league = API-Football api_league_id (es. 135 Serie A), non leagues.id interno."""
        body = self.get("injuries", {"league": league, "season": season})
        items, _ = self.injuries_response_items(body)
        return items

    def get_injuries_by_fixture(self, api_fixture_id: int) -> list[dict[str, Any]]:
        body = self.get("injuries", {"fixture": int(api_fixture_id)})
        items, _ = self.injuries_response_items(body)
        return items

    def get_injuries_by_ids(
        self,
        api_fixture_ids: list[int],
        *,
        chunk_size: int = 20,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """GET injuries?ids=1-2-3 — batch fixture API ids. Ritorna (items, error_messages)."""
        ids = [int(x) for x in api_fixture_ids if x is not None]
        if not ids:
            return [], []
        out: list[dict[str, Any]] = []
        errors: list[str] = []
        for i in range(0, len(ids), int(chunk_size)):
            chunk = ids[i : i + int(chunk_size)]
            ids_param = "-".join(str(x) for x in chunk)
            try:
                body = self.get("injuries", {"ids": ids_param})
                items, errs = self.injuries_response_items(body)
                out.extend(items)
                errors.extend(errs)
            except ApiFootballError as exc:
                errors.append(str(exc)[:500])
        return out, errors

    def get_injuries_by_team(self, league: int, season: int, team: int) -> list[dict[str, Any]]:
        """league = api_league_id; team = api_team_id."""
        body = self.get("injuries", {"league": league, "season": season, "team": int(team)})
        items, _ = self.injuries_response_items(body)
        return items

    def get_sidelined_by_player(self, api_player_id: int) -> list[dict[str, Any]]:
        try:
            body = self.get("sidelined", {"player": int(api_player_id)})
            items, errs = self.injuries_response_items(body)
            if errs:
                logger.warning(
                    "sidelined player=%s parse warnings: %s",
                    api_player_id,
                    errs[:3],
                )
            return items if isinstance(items, list) else []
        except ApiFootballError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "get_sidelined_by_player player=%s failed: %s",
                api_player_id,
                exc,
            )
            return []

    def get_league_season_coverage(self, league_id: int, season: int) -> dict[str, Any]:
        """GET /leagues?id=&season= — league_id = api_league_id API-Football."""
        body = self.get("leagues", {"id": int(league_id), "season": int(season)})
        items = list(body.get("response") or [])
        if not items:
            return {}
        picked = items[0] if isinstance(items[0], dict) else {}
        seasons = picked.get("seasons") or []
        if not isinstance(seasons, list):
            return {}
        for s in seasons:
            if not isinstance(s, dict):
                continue
            if int(s.get("year") or 0) == int(season):
                cov = s.get("coverage")
                return dict(cov) if isinstance(cov, dict) else {}
        cov = picked.get("coverage")
        return dict(cov) if isinstance(cov, dict) else {}

    def get_head_to_head(self, team_a_api_id: int, team_b_api_id: int) -> list[dict[str, Any]]:
        h2h = f"{team_a_api_id}-{team_b_api_id}"
        body = self.get("fixtures/headtohead", {"h2h": h2h})
        return list(body.get("response") or [])

    def get_standings(self, league_id: int, season: int) -> list[dict[str, Any]]:
        body = self.get("standings", {"league": league_id, "season": season})
        errors = body.get("errors")
        if errors:
            raise ApiFootballError(f"API errors: {errors}")
        return list(body.get("response") or [])
