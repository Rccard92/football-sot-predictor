"""Giocate LIVE del Diario (correzioni di Giovanni del 06/12/2026, punto 10; risposte del CF dello stesso giorno).

- Dal fischio d'inizio fino all'80' la scheda mostra «+ Salva giocata live»: l'analista sceglie il segno e scrive la
  quota live presa su Bet365 (obbligatoria). Minuto, risultato e ora del salvataggio li mette il tool, dai dati live
  di API-Football (stessa lettura della chiusura in diretta, live_settle), mai l'analista.
- Non si salvano i segni gia' decisi dal risultato (Over 1,5 con 2 gol, Under 0,5 PT con un gol nel PT) ne' i segni
  del primo tempo dopo il 45'. Esito: come Bet365 live, gara intera sul FINALE (gol gia' fatti compresi), PT sul PT:
  e' la chiusura normale (settle_entries) e, in progressione, quella in diretta.
- Regole in live: fascia minima/massima sulla quota live, segno da evitare, niente Under in squilibrio (tipo partita
  del mattino), R2 casa e R2 PT (R2 PT solo prima del 45'). R1, anomalia, valore e «quota Under >= quota Cecchino
  x 1,15» usano la probabilita' del Cecchino di prima della gara: in live sono «n.d.». Un segno bloccato si compra
  solo come eccezione con il motivo, come in pre-gara.
- Antitrucco: un gol o un'espulsione nei 3 minuti prima del salvataggio (fino a 1 minuto dopo, per il ritardo dei
  dati) segna la giocata «da verificare»: resta fuori dal Report finche' un amministratore non la conferma. Dopo 5
  minuti il giro della chiusura in diretta rilegge la gara e rifa' il controllo (eventi arrivati in ritardo).
- Una giocata live e' bloccata come ogni giocata a gara iniziata; solo un amministratore puo' annullarla, con il
  motivo (resta nel Diario, segnata, mai cancellata).
- «Metti in progressione» si sceglie al salvataggio o al massimo entro 2 minuti (ADD_WINDOW, CF 06/12/2026): dopo
  si deciderebbe vedendo i primi minuti. Una volta dentro non si toglie mai; se un amministratore la annulla resta
  nella progressione, segnata «annullata dal Report» con il motivo.
- CLV «n.d. live»: non esiste una quota di chiusura (la chiusura non la legge: closing_status "nd").
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystEntry

logger = logging.getLogger(__name__)

JOB_ID = "analyst_live_entry"
DAILY_CALL_CAP = 300
LIVE_STATUSES = frozenset({"1H", "HT", "2H"})
MAX_MINUTE = 80
PT_LAST_MINUTE = 45
CHEAT_BEFORE = 3  # minuti prima del salvataggio
CHEAT_AFTER = 1  # minuti dopo: i dati live arrivano con un po' di ritardo
RECHECK_AFTER = timedelta(minutes=5)
RECHECK_LOOKBACK = timedelta(hours=6)
ADD_WINDOW = timedelta(minutes=2)  # «Metti in progressione»: al salvataggio o al massimo entro 2 minuti (CF 06/12)
STATE_TTL = timedelta(seconds=60)  # la stessa gara si rilegge al massimo una volta al minuto (tranne al salvataggio)
LIVE_WINDOW = timedelta(hours=3)
CHECK_OK = "ok"
CHECK_TO_VERIFY = "da_verificare"
ROME = ZoneInfo("Europe/Rome")
ND_LIVE_TEXT = "R1, anomalia, valore e quota Under ≥ quota Cecchino × 1,15: n.d. in live (usano il Cecchino di prima della gara)"
LIVE_RULES_CHECKED = ["fascia sulla quota live", "segno da evitare", "squilibrio: niente Under (tipo partita del mattino)", "R2 casa", "R2 PT prima del 45'"]

_cache: dict[int, tuple[datetime, dict[str, Any]]] = {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _int(v: Any) -> int | None:
    try:
        return None if v is None else int(v)
    except (TypeError, ValueError):
        return None


def _parse(ts: Any) -> datetime | None:
    try:
        return _aware(datetime.fromisoformat(str(ts)))
    except (TypeError, ValueError):
        return None


def is_pt(market_key: str) -> bool:
    return "_PT" in (market_key or "").upper()


# --- stato della gara dai dati live -----------------------------------------------------------------------------


def _events(item: dict[str, Any]) -> list[dict[str, Any]]:
    """Gol (non sbagliati) ed espulsioni (rosso diretto o secondo giallo), con il minuto di gioco."""
    out = []
    for ev in item.get("events") or []:
        typ = str(ev.get("type") or "").lower()
        det = str(ev.get("detail") or "").lower()
        if typ == "goal" and "missed" not in det:
            kind = "gol"
        elif typ == "card" and ("red" in det or "second yellow" in det):
            kind = "espulsione"
        else:
            continue
        t = ev.get("time") or {}
        el = _int(t.get("elapsed")) or 0
        extra = _int(t.get("extra")) or 0
        out.append(
            {
                "kind": kind,
                "minute": el + extra,
                "label": f"{el}+{extra}'" if extra else f"{el}'",
                "team": (ev.get("team") or {}).get("name"),
            }
        )
    return out


def state_from_item(item: dict[str, Any], now: datetime) -> dict[str, Any]:
    fx = item.get("fixture") or {}
    st = fx.get("status") or {}
    status = str(st.get("short") or "").upper()
    elapsed = _int(st.get("elapsed")) or 0
    extra = _int(st.get("extra")) or 0
    goals = item.get("goals") or {}
    ht = (item.get("score") or {}).get("halftime") or {}
    home = 0 if status in ("NS", "TBD", "") else (_int(goals.get("home")) or 0)
    away = 0 if status in ("NS", "TBD", "") else (_int(goals.get("away")) or 0)
    return {
        "provider_fixture_id": _int(fx.get("id")),
        "status": status,
        "elapsed": elapsed,
        "minute": elapsed + extra,
        "minute_label": "intervallo" if status == "HT" else (f"{elapsed}+{extra}'" if extra else f"{elapsed}'"),
        "score_home": home,
        "score_away": away,
        "ht_home": _int(ht.get("home")),
        "ht_away": _int(ht.get("away")),
        "events": _events(item),
        "fetched_at": now.isoformat(),
    }


def save_block(state: dict[str, Any]) -> str | None:
    """Perche' la giocata live non si puo' salvare adesso (None = si puo')."""
    status = state.get("status")
    if status in ("FT", "AET", "PEN", "ET", "BT", "P"):
        return "Gara finita: le giocate live si salvano fino all'80'"
    if status not in LIVE_STATUSES:
        return "La gara non risulta in corso nei dati live"
    if int(state.get("elapsed") or 0) > MAX_MINUTE:
        return f"Oltre l'{MAX_MINUTE}': la giocata live non si salva più"
    return None


def sign_block(market_key: str, state: dict[str, Any]) -> str | None:
    """Segno non salvabile: del primo tempo dopo il 45', o gia' deciso dal risultato."""
    from app.services.analyst.live_settle import decide

    key = (market_key or "").upper()
    status = state.get("status")
    if is_pt(key) and status != "1H":
        return "Segno del primo tempo dopo il 45': non si salva"
    goals = (int(state.get("score_home") or 0), int(state.get("score_away") or 0))
    snap = {
        "status": status,
        "confirmed": goals[0] + goals[1],
        "goals": goals,
        "ht": None,
        "ft": None,
    }
    outcome, _phase = decide(key, snap)
    if outcome is not None:
        return f"Segno già deciso dal risultato ({goals[0]}-{goals[1]}): non si salva"
    return None


def live_sign_state(
    rules: dict[str, Any],
    market_key: str,
    quota: float | None,
    match_type: str | None,
    home_block: dict[str, Any] | None,
    elapsed: int,
) -> dict[str, Any]:
    """Stato del segno in live: fascia sulla quota live, da evitare, squilibrio, R2 casa, R2 PT prima del 45'.
    R1, anomalia, valore e Under >= Cecchino x 1,15 non si calcolano (n.d. in live)."""
    from app.services.analyst.rules import quota_warnings
    from app.services.analyst.signs import STATE_BLOCKED, STATE_OUT, STATE_PLAYABLE, _block_reasons

    warnings = quota_warnings(rules, market_key, quota, None, match_type)
    codes = {w["code"] for w in warnings}
    fascia = [{**w, "rule": "sito", "short": "fuori"} for w in warnings if w["code"] in ("sotto_minimo", "sopra_massimo")]
    blocked: list[dict[str, str]] = []
    if "segno_da_evitare" in codes:
        blocked.append({"code": "segno_da_evitare", "rule": "sito", "text": "segno da evitare", "short": "evitare"})
    more, notes = _block_reasons(rules, market_key, None, None, home_block, codes)
    if elapsed > PT_LAST_MINUTE:
        more = [r for r in more if r["code"] != "r2_pt"]
        notes = [r for r in notes if r["code"] != "r2_pt"]
    blocked += more
    state = STATE_BLOCKED if blocked else STATE_OUT if fascia else STATE_PLAYABLE
    return {
        "state": state,
        "reasons": fascia + blocked,
        "notes": notes,
        "nd": ND_LIVE_TEXT,
    }


def cheat_events(events: list[dict[str, Any]], save_minute: int) -> list[dict[str, Any]]:
    """Gol ed espulsioni nei 3 minuti prima del salvataggio (fino a 1 minuto dopo)."""
    lo, hi = save_minute - CHEAT_BEFORE, save_minute + CHEAT_AFTER
    return [e for e in events if lo <= int(e.get("minute") or 0) <= hi]


def cheat_text(found: list[dict[str, Any]]) -> str:
    parts = [f"{'gol' if e['kind'] == 'gol' else 'espulsione'} al {e['label']}" + (f" ({e['team']})" if e.get("team") else "") for e in found]
    return "Nei dati live: " + ", ".join(parts) + " vicino all'ora del salvataggio"


# --- lettura API-Football -----------------------------------------------------------------------------------------


def calls_today(db: Session, now: datetime) -> int:
    from app.models.api_usage_event import ApiUsageEvent

    local = now.astimezone(ROME)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    return int(
        db.execute(select(func.count()).select_from(ApiUsageEvent).where(ApiUsageEvent.job_id == JOB_ID, ApiUsageEvent.created_at >= start)).scalar()
        or 0
    )


def default_client() -> Any:
    from app.services.api_football_client import ApiFootballClient
    from app.services.api_usage_context import ApiUsageContext

    return ApiFootballClient(usage_context=ApiUsageContext(job_id=JOB_ID))


class LiveDataError(Exception):
    pass


def fetch_state(db: Session, provider_fixture_id: int, now: datetime | None = None, *, fresh: bool = False, client: Any = None) -> dict[str, Any]:
    """Stato live della gara: dalla memoria se letto da meno di un minuto (mai al salvataggio: fresh=True)."""
    now = now or _now()
    pid = int(provider_fixture_id)
    hit = _cache.get(pid)
    if hit is not None and not fresh and now - hit[0] < STATE_TTL:
        return hit[1]
    if calls_today(db, now) >= DAILY_CALL_CAP:
        raise LiveDataError(f"Tetto di {DAILY_CALL_CAP} letture live al giorno raggiunto")
    try:
        items = (client or default_client()).get_fixtures_by_ids([pid])
    except Exception as exc:  # noqa: BLE001
        logger.warning("giocate live: lettura della gara %s non riuscita", pid, exc_info=True)
        raise LiveDataError("Dati live non disponibili in questo momento: riprova tra poco") from exc
    item = next((it for it in items if _int((it.get("fixture") or {}).get("id")) == pid), None)
    if item is None:
        raise LiveDataError("La gara non c'è nei dati live")
    state = state_from_item(item, now)
    _cache[pid] = (now, state)
    if len(_cache) > 500:
        for k in sorted(_cache, key=lambda k: _cache[k][0])[:250]:
            _cache.pop(k, None)
    return state


# --- giocata salvata --------------------------------------------------------------------------------------------


def build_live_json(state: dict[str, Any], now: datetime) -> dict[str, Any]:
    found = cheat_events(state.get("events") or [], int(state.get("minute") or 0))
    return {
        "minute": int(state.get("minute") or 0),
        "elapsed": int(state.get("elapsed") or 0),
        "minute_label": state.get("minute_label"),
        "status": state.get("status"),
        "score_home": int(state.get("score_home") or 0),
        "score_away": int(state.get("score_away") or 0),
        "saved_at": now.isoformat(),
        "data_at": state.get("fetched_at"),
        "check": CHECK_TO_VERIFY if found else CHECK_OK,
        "check_reason": cheat_text(found) if found else None,
        "recheck_due": (now + RECHECK_AFTER).isoformat(),
        "rechecked_at": None,
    }


def is_live(entry: Any) -> bool:
    return bool(getattr(entry, "is_live", None))


def live_payload(entry: Any) -> dict[str, Any] | None:
    """entries[].live e rows[].live (solo aggiunte): None per le giocate pre-gara."""
    if not is_live(entry):
        return None
    info = getattr(entry, "live_json", None) or {}
    return {
        "is_live": True,
        "minute": info.get("minute"),
        "minute_label": info.get("minute_label"),
        "score_home": info.get("score_home"),
        "score_away": info.get("score_away"),
        "saved_at": info.get("saved_at"),
        "check": info.get("check") or CHECK_OK,
        "check_reason": info.get("check_reason"),
        "rechecked_at": info.get("rechecked_at"),
        "confirmed_by": info.get("confirmed_by"),
        "confirmed_at": info.get("confirmed_at"),
        "annulled": bool(info.get("annulled")),
        "annul_reason": info.get("annul_reason"),
        "annulled_at": info.get("annulled_at"),
    }


def badge_text(entry: Any) -> str | None:
    """«LIVE 63' · 0-0»."""
    p = live_payload(entry)
    if p is None:
        return None
    minute = p.get("minute_label") or f"{p.get('minute')}'"
    if minute == "intervallo":
        minute = "intervallo"
    return f"LIVE {minute} · {p.get('score_home')}-{p.get('score_away')}"


def annulled_text(entry: Any) -> str | None:
    """«annullata dal Report: <motivo>» per le righe delle progressioni (CF 06/12/2026): la giocata resta nella
    progressione (i soldi sono stati puntati) ma fuori dal Report."""
    p = live_payload(entry)
    if p is None or not p["annulled"]:
        return None
    reason = (p.get("annul_reason") or "").strip()
    return f"annullata dal Report: {reason}" if reason else "annullata dal Report"


def in_report(entry: Any) -> bool:
    """Una giocata live «da verificare» o annullata resta fuori dal Report; anche una giocata registrata a posteriori
    da un amministratore (06/12/2026: conta solo nella progressione)."""
    from app.services.analyst.late_entries import is_late

    if is_late(entry):
        return False
    p = live_payload(entry)
    if p is None:
        return True
    return p["check"] == CHECK_OK and not p["annulled"]


def add_open(entry: Any, now: datetime) -> bool:
    """«Metti in progressione» per una giocata live: solo subito dopo il salvataggio."""
    if not is_live(entry):
        return False
    saved = _parse((getattr(entry, "live_json", None) or {}).get("saved_at"))
    return saved is not None and timedelta(0) <= now - saved <= ADD_WINDOW


# --- ricontrollo dopo 5 minuti ----------------------------------------------------------------------------------


def recheck_due(db: Session, now: datetime) -> list[AnalystEntry]:
    rows = db.execute(
        select(AnalystEntry).where(
            AnalystEntry.is_live.is_(True),
            AnalystEntry.kickoff.is_not(None),
            AnalystEntry.kickoff >= now - RECHECK_LOOKBACK,
        )
    ).scalars().all()
    out = []
    for e in rows:
        info = e.live_json or {}
        if info.get("rechecked_at") or info.get("annulled"):
            continue
        saved = _parse(info.get("saved_at"))
        if saved is not None and now - saved >= RECHECK_AFTER:
            out.append(e)
    return out


def run_recheck(db: Session, client: Any, now: datetime | None = None, *, daily_cap: int = DAILY_CALL_CAP) -> dict[str, Any]:
    """Rilegge le gare delle giocate live salvate da almeno 5 minuti e rifa' il controllo antitrucco con gli eventi
    arrivati nel frattempo. Il controllo puo' solo passare da «ok» a «da verificare», mai il contrario."""
    now = now or _now()
    out = {"due": 0, "calls": 0, "flagged": 0, "errors": 0, "skipped_cap": False}
    due = recheck_due(db, now)
    out["due"] = len(due)
    by_pid: dict[int, list[AnalystEntry]] = {}
    for e in due:
        if e.provider_fixture_id:
            by_pid.setdefault(int(e.provider_fixture_id), []).append(e)
    ids = sorted(by_pid)
    used = calls_today(db, now)
    for i in range(0, len(ids), 20):
        if used + out["calls"] >= daily_cap:
            out["skipped_cap"] = True
            break
        chunk = ids[i : i + 20]
        try:
            items = client.get_fixtures_by_ids(chunk)
        except Exception:  # noqa: BLE001
            logger.warning("giocate live: ricontrollo non scaricato", exc_info=True)
            out["errors"] += 1
            continue
        out["calls"] += 1
        by_id = {_int((it.get("fixture") or {}).get("id")): it for it in items}
        for pid in chunk:
            item = by_id.get(pid)
            if item is None:
                continue
            events = _events(item)
            for e in by_pid[pid]:
                info = dict(e.live_json or {})
                found = cheat_events(events, int(info.get("minute") or 0))
                info["rechecked_at"] = now.isoformat()
                if found and info.get("check") != CHECK_TO_VERIFY and not info.get("confirmed_by"):
                    info["check"] = CHECK_TO_VERIFY
                    info["check_reason"] = cheat_text(found) + " (ricontrollo dopo 5 minuti)"
                    out["flagged"] += 1
                e.live_json = info
    db.commit()
    return out


__all__ = [
    "ADD_WINDOW",
    "annulled_text",
    "CHECK_OK",
    "CHECK_TO_VERIFY",
    "LIVE_RULES_CHECKED",
    "LiveDataError",
    "MAX_MINUTE",
    "add_open",
    "badge_text",
    "build_live_json",
    "cheat_events",
    "fetch_state",
    "in_report",
    "is_live",
    "is_pt",
    "live_payload",
    "live_sign_state",
    "run_recheck",
    "save_block",
    "sign_block",
    "state_from_item",
]
