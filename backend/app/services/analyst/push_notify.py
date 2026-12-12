"""Notifiche push delle progressioni (09/12/2026).

Avvisi sul telefono o sul PC senza aprire il sito:
- added: nuova giocata messa in progressione;
- started: partita della giocata iniziata;
- goal: gol in una partita con giocata aperta (spento di base);
- won / lost / void: giocata chiusa, con utile e cassa dopo;
- day: riepilogo della giornata di un analista, quando tutte le sue giocate del giorno sono chiuse (dalle 22).

Gli avvisi li prepara e li manda il cron della chiusura in diretta (ogni 10 minuti), dopo il suo giro: legge solo il
database, nessuna chiamata API-Football in piu'. Ogni avviso ha una chiave (es. «started:123») salvata in
push_events: non parte mai due volte. Al primissimo giro (registro vuoto) gli avvisi gia' maturati si segnano senza
mandarli, per non svegliare nessuno con la storia degli ultimi giorni.

Chi riceve: l'analista solo le sue giocate; gli amministratori quelle degli analisti che scelgono di seguire
(di base tutti). Ognuno sceglie quali avvisi ricevere (push_prefs), per tutti i suoi dispositivi.
Web Push standard (VAPID): Chrome, Edge, Firefox, Android; su iPhone e iPad solo dal sito aggiunto alla Home
(iOS 16.4 o successivo).
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystEntry, AnalystSetting
from app.models.analyst_progression import PROG_CLOSED, AnalystProgression, AnalystProgressionEntry
from app.models.app_user import ROLE_ADMIN, AppUser
from app.models.push_notification import PushEvent, PushPrefs, PushSubscription
from app.services.analyst import progression as calc
from app.services.analyst import progression_combo as combo
from app.services.analyst import progression_db as pdb

logger = logging.getLogger(__name__)

ROME = ZoneInfo("Europe/Rome")
VAPID_KEY = "push_vapid"
EMERGENCY = "emergency"
EVENT_KINDS = ("added", "started", "goal", "settled", "day")
DEFAULT_EVENTS = {"added": True, "started": True, "goal": False, "settled": True, "day": True}
EVENT_LABELS = {
    "added": "Nuova giocata in progressione",
    "started": "Partita iniziata",
    "goal": "Gol nelle partite giocate",
    "settled": "Giocata vinta o persa",
    "day": "Riepilogo della giornata",
}
STARTED = frozenset({"1H", "HT", "2H", "ET", "BT", "P", "LIVE", "FT", "AET", "PEN"})
ADDED_WINDOW = timedelta(minutes=45)
STARTED_WINDOW = timedelta(hours=3)
GOAL_FRESH = timedelta(minutes=15)
SETTLED_WINDOW = timedelta(hours=3)
DAY_FROM_HOUR = 22  # riepilogo del giorno: dalle 22 (o il giorno dopo, se l'ultima partita e' finita tardi)
TTL_SECONDS = 3 * 3600
MAX_FAILS = 8


# --- chi e' -------------------------------------------------------------------------------------------------------


def owner_key_for(principal: Any) -> str | None:
    from app.core.user_auth import KIND_EMERGENCY_ADMIN

    if getattr(principal, "user", None) is not None:
        return f"user:{principal.user.id}"
    if getattr(principal, "kind", None) == KIND_EMERGENCY_ADMIN:
        return EMERGENCY
    return None


def _owner_user_id(owner_key: str) -> int | None:
    if owner_key.startswith("user:"):
        try:
            return int(owner_key[5:])
        except ValueError:
            return None
    return None


# --- chiavi VAPID -------------------------------------------------------------------------------------------------


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def generate_vapid() -> dict[str, str]:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    private_raw = key.private_numbers().private_value.to_bytes(32, "big")
    public_raw = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {"public": _b64url(public_raw), "private": _b64url(private_raw)}


def vapid_keys(db: Session, *, create: bool = False) -> dict[str, str] | None:
    """Chiavi dalle variabili, se ci sono; altrimenti dal database; con create=True le crea la prima volta."""
    from app.core.config import get_settings

    s = get_settings()
    if s.push_vapid_public_key and s.push_vapid_private_key:
        return {"public": s.push_vapid_public_key, "private": s.push_vapid_private_key}
    row = db.get(AnalystSetting, VAPID_KEY)
    if row is not None and (row.value_json or {}).get("public"):
        return dict(row.value_json)
    if not create:
        return None
    keys = generate_vapid()
    try:
        db.add(AnalystSetting(key=VAPID_KEY, value_json=keys))
        db.commit()
    except IntegrityError:  # creata nello stesso momento da un'altra richiesta: si usa quella
        db.rollback()
        row = db.get(AnalystSetting, VAPID_KEY)
        return dict(row.value_json) if row is not None else None
    return keys


# --- preferenze e iscrizioni --------------------------------------------------------------------------------------


def _is_admin_owner(db: Session, owner_key: str) -> bool:
    if owner_key == EMERGENCY:
        return True
    uid = _owner_user_id(owner_key)
    user = db.get(AppUser, uid) if uid else None
    return bool(user is not None and user.is_active and user.role == ROLE_ADMIN)


def normalize_prefs(raw: Any, is_admin: bool) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    ev_raw = raw.get("events") if isinstance(raw.get("events"), dict) else {}
    events = {k: bool(ev_raw.get(k, DEFAULT_EVENTS[k])) for k in EVENT_KINDS}
    follow: Any = "all"
    if is_admin:
        f = raw.get("follow", "all")
        if isinstance(f, list):
            follow = sorted({int(x) for x in f if str(x).lstrip("-").isdigit()})
    return {"events": events, "follow": follow if is_admin else "self"}


def get_prefs(db: Session, owner_key: str) -> dict[str, Any]:
    row = db.get(PushPrefs, owner_key)
    return normalize_prefs(row.prefs_json if row else None, _is_admin_owner(db, owner_key))


def save_prefs(db: Session, owner_key: str, raw: Any, now: datetime) -> dict[str, Any]:
    prefs = normalize_prefs(raw, _is_admin_owner(db, owner_key))
    row = db.get(PushPrefs, owner_key)
    if row is None:
        db.add(PushPrefs(owner_key=owner_key, prefs_json=prefs, updated_at=now))
    else:
        row.prefs_json = prefs
        row.updated_at = now
    db.commit()
    return prefs


def _hash(endpoint: str) -> str:
    return hashlib.sha256(endpoint.encode()).hexdigest()


def subscribe(db: Session, owner_key: str, sub: Any, user_agent: str | None, now: datetime) -> PushSubscription:
    if not isinstance(sub, dict):
        raise ValueError("Iscrizione non valida")
    endpoint = str(sub.get("endpoint") or "").strip()
    keys = sub.get("keys") if isinstance(sub.get("keys"), dict) else {}
    p256dh, auth = str(keys.get("p256dh") or "").strip(), str(keys.get("auth") or "").strip()
    if not endpoint.startswith("https://") or not p256dh or not auth or len(endpoint) > 2000 or len(p256dh) > 200 or len(auth) > 64:
        raise ValueError("Iscrizione non valida")
    h = _hash(endpoint)
    row = db.execute(select(PushSubscription).where(PushSubscription.endpoint_hash == h)).scalar_one_or_none()
    if row is None:
        row = PushSubscription(endpoint_hash=h, endpoint=endpoint, created_at=now, fail_count=0)
        db.add(row)
    row.owner_key = owner_key
    row.user_id = _owner_user_id(owner_key)
    row.p256dh, row.auth = p256dh, auth
    row.user_agent = (user_agent or "")[:300] or None
    row.disabled_at = None
    row.fail_count = 0
    db.commit()
    return row


def unsubscribe(db: Session, owner_key: str, endpoint: str, now: datetime) -> bool:
    row = db.execute(select(PushSubscription).where(PushSubscription.endpoint_hash == _hash(str(endpoint or "")))).scalar_one_or_none()
    if row is None or row.owner_key != owner_key:
        return False
    row.disabled_at = now
    db.commit()
    return True


def active_subs(db: Session, owner_key: str | None = None) -> list[PushSubscription]:
    q = select(PushSubscription).where(PushSubscription.disabled_at.is_(None))
    if owner_key is not None:
        q = q.where(PushSubscription.owner_key == owner_key)
    return list(db.execute(q).scalars().all())


# --- testi --------------------------------------------------------------------------------------------------------


def _eur(v: Any) -> str:
    return f"{calc.fmt_eur(v)} €"


def _signed(v: Any) -> str:
    d = calc.D(v)
    return ("+" if d > 0 else ("−" if d < 0 else "")) + _eur(abs(d))


def _quota(v: Any) -> str:
    return f"{calc.D(v):.2f}".replace(".", ",")


def _when(ko: datetime | None, now: datetime) -> str:
    if ko is None:
        return ""
    local = (ko if ko.tzinfo else ko.replace(tzinfo=timezone.utc)).astimezone(ROME)
    today = now.astimezone(ROME).date()
    if local.date() == today:
        day = "oggi"
    elif local.date() == today + timedelta(days=1):
        day = "domani"
    else:
        day = local.strftime("%d/%m")
    return f"{day} alle {local:%H:%M}"


def _match(e: AnalystEntry) -> str:
    return f"{e.home_team} – {e.away_team}"


def _play(e: AnalystEntry, pe: AnalystProgressionEntry) -> str:
    return f"{e.market_label} @{_quota(pe.quota)} · {_eur(pe.stake)}"


# --- avvisi maturati ----------------------------------------------------------------------------------------------


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _combo_events(
    db: Session, pe: AnalystProgressionEntry, e: AnalystEntry, name: str, base: dict[str, Any], bank: Any, singles: set[int], now: datetime
) -> list[dict[str, Any]]:
    """Avvisi di una schedina (12/12/2026): acquisto, inizio e gol di ogni gara, esito. Se una gara e' anche una
    singola in progressione, inizio e gol li manda gia' la singola."""
    out: list[dict[str, Any]] = []
    games = combo.title(db, pe, e)
    play = f"quota {_quota(pe.quota)} · {_eur(pe.stake)}"
    ko = _aware(pe.kickoff)
    added = _aware(pe.added_at)
    if pe.profit is None and added is not None and now - added <= ADDED_WINDOW and (ko is None or ko > now - timedelta(minutes=30)):
        out.append({**base, "key": f"added:{pe.id}", "kind": "added", "pref": "added",
                    "title": f"🎯 {name}: nuova schedina in progressione", "body": f"{games} · {play}" + (f" · {_when(ko, now)}" if ko else "")})
    for quota, x in combo.legs(db, pe) if pe.profit is None else []:
        if x.id in singles:
            continue
        obs = (x.live_settle_json or {}).get("obs") or {}
        status = str(obs.get("status") or "").upper()
        start = _aware(x.kickoff)
        started = status in STARTED or (not status and start is not None and timedelta(0) <= now - start <= timedelta(minutes=20))
        if start is not None and started and timedelta(0) <= now - start <= STARTED_WINDOW:
            out.append({**base, "key": f"started:{pe.id}:{x.id}", "kind": "started", "pref": "started",
                        "title": f"▶️ Schedina di {name}: gara iniziata", "body": f"{_match(x)} · {x.market_label} @{_quota(quota)}"})
        score = obs.get("score")
        seen = _aware(_parse(obs.get("at")))
        if score and score != "0-0" and seen is not None and now - seen <= GOAL_FRESH and status in STARTED:
            minute = obs.get("minute")
            out.append({**base, "key": f"goal:{pe.id}:{x.id}:{score}", "kind": "goal", "pref": "goal",
                        "title": f"⚽ {x.home_team} {score} {x.away_team}",
                        "body": (f"{minute}' · " if minute else "") + f"schedina di {name}: {x.market_label} @{_quota(quota)}"})
    settled = _aware(pe.settled_at)
    if pe.profit is not None and settled is not None and now - settled <= SETTLED_WINDOW:
        title = {"won": f"✅ {name} ha vinto la schedina", "lost": f"❌ {name} ha perso la schedina"}.get(pe.outcome or "", f"↩️ Schedina nulla per {name}")
        tail = f"{_eur(pe.stake)} tornano in cassa" if pe.outcome == "void" else _signed(pe.profit)
        if bank is not None and pe.outcome != "void":
            tail += f" · cassa {_eur(bank)}"
        out.append({**base, "key": f"settled:{pe.id}", "kind": pe.outcome or "void", "pref": "settled", "title": title,
                    "body": f"{games} · quota {_quota(pe.quota)} · {tail}"})
    return out


def collect(db: Session, now: datetime) -> list[dict[str, Any]]:
    """Tutti gli avvisi maturati adesso (anche quelli gia' mandati: li scarta notify_round con la chiave)."""
    from app.services.analyst.progression_board import first_names

    progs = list(db.execute(select(AnalystProgression).where(AnalystProgression.status != PROG_CLOSED)).scalars().all())
    nm = first_names(db, {p.user_id for p in progs})
    today = calc.rome_day(now)
    yesterday = today - timedelta(days=1)
    local_now = now.astimezone(ROME)
    out: list[dict[str, Any]] = []
    for prog in progs:
        name = nm.get(prog.user_id) or "Analista"
        rows_month = pdb._rows(db, prog, prog.month)
        crow = pdb._calc_rows(rows_month)
        after = {pe.id: a for (pe, _), a in zip(rows_month, calc.running_banks(prog.month_start_bank, crow))}
        rows = rows_month
        if yesterday < prog.month:
            rows = pdb._rows(db, prog, calc.month_of(yesterday)) + rows_month
        # anche le giocate di giorni prima chiuse adesso (es. rinviata del 7/12 annullata il 10/12)
        rows = [
            (pe, e) for pe, e in rows
            if pe.day >= yesterday or (pe.settled_at is not None and now - _aware(pe.settled_at) <= SETTLED_WINDOW)
        ]
        base = {"analyst_user_id": prog.user_id, "url": "/"}
        singles = {e.id for pe, e in rows if not combo.is_combo(pe)}

        for pe, e in rows:
            if combo.is_combo(pe):
                out.extend(_combo_events(db, pe, e, name, base, after.get(pe.id), singles, now))
                continue
            ko = _aware(pe.kickoff)
            obs = (e.live_settle_json or {}).get("obs") or {}
            status = str(obs.get("status") or "").upper()
            added = _aware(pe.added_at)
            if pe.profit is None and added is not None and now - added <= ADDED_WINDOW and (ko is None or ko > now - timedelta(minutes=30)):
                out.append({**base, "key": f"added:{pe.id}", "kind": "added", "pref": "added",
                            "title": f"🎯 {name}: nuova giocata in progressione",
                            "body": f"{_match(e)} · {_play(e, pe)}" + (f" · {_when(ko, now)}" if ko else "")})
            started = status in STARTED or (not status and ko is not None and timedelta(0) <= now - ko <= timedelta(minutes=20))
            if ko is not None and started and timedelta(0) <= now - ko <= STARTED_WINDOW:
                out.append({**base, "key": f"started:{pe.id}", "kind": "started", "pref": "started",
                            "title": f"▶️ Partita di {name} iniziata",
                            "body": f"{_match(e)} · {_play(e, pe)}"})
            score = obs.get("score")
            seen = _aware(_parse(obs.get("at")))
            if score and score != "0-0" and seen is not None and now - seen <= GOAL_FRESH and status in STARTED:
                minute = obs.get("minute")
                out.append({**base, "key": f"goal:{pe.id}:{score}", "kind": "goal", "pref": "goal",
                            "title": f"⚽ {e.home_team} {score} {e.away_team}",
                            "body": (f"{minute}' · " if minute else "") + f"giocata di {name}: {e.market_label} @{_quota(pe.quota)}"})
            settled = _aware(pe.settled_at)
            if pe.profit is not None and settled is not None and now - settled <= SETTLED_WINDOW:
                result = e.result_ft or (e.live_settle_json or {}).get("score")
                bank = after.get(pe.id)
                tail = f" · cassa {_eur(bank)}" if bank is not None else ""
                if pe.outcome == "won":
                    title = f"✅ {name} ha vinto"
                elif pe.outcome == "lost":
                    title = f"❌ {name} ha perso"
                else:
                    title = f"↩️ Giocata nulla per {name}"
                match = f"{e.home_team} {result} {e.away_team}" if result else _match(e)
                if pe.outcome == "void":
                    from app.services.analyst.live_settle import VOID_LABELS

                    why = VOID_LABELS.get(str((e.live_settle_json or {}).get("void_status") or ""), "rinviata o annullata")
                    body = f"{_match(e)} · {e.market_label} @{_quota(pe.quota)} · partita {why}: {_eur(pe.stake)} tornano in cassa"
                else:
                    body = f"{match} · {e.market_label} @{_quota(pe.quota)} · {_signed(pe.profit)}{tail}"
                out.append({**base, "key": f"settled:{pe.id}", "kind": pe.outcome or "void", "pref": "settled",
                            "title": title, "body": body})

        for day in (yesterday, today):
            day_rows = [pe for pe, _ in rows if pe.day == day]
            if not day_rows or any(pe.profit is None for pe in day_rows):
                continue
            if day == today and local_now.hour < DAY_FROM_HOUR:
                continue
            last = max((_aware(pe.settled_at) for pe in day_rows if pe.settled_at), default=None)
            if last is None or now - last > timedelta(hours=12):
                continue
            won = sum(1 for pe in day_rows if pe.outcome == "won")
            lost = sum(1 for pe in day_rows if pe.outcome == "lost")
            profit = sum((calc.D(pe.profit) for pe in day_rows), Decimal(0))
            end_bank = dict(calc.day_end_banks(prog.month_start_bank, crow)).get(day)
            label = "oggi" if day == today else f"{day:%d/%m}"
            body = f"{won} vinte, {lost} perse · {_signed(profit)} {label}"
            if end_bank is not None:
                body += f" · cassa {_eur(end_bank)}"
            out.append({**base, "key": f"day:{prog.id}:{day.isoformat()}", "kind": "day", "pref": "day",
                        "title": f"📊 Giornata di {name}: {won} su {len(day_rows)}", "body": body})
    return out


def _parse(ts: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(ts))
    except (TypeError, ValueError):
        return None


# --- invio --------------------------------------------------------------------------------------------------------


def _recipients(db: Session, analyst_user_id: int | None, pref: str) -> list[PushSubscription]:
    subs = active_subs(db)
    if not subs:
        return []
    owners = {s.owner_key for s in subs}
    rows = {r.owner_key: r.prefs_json for r in db.execute(select(PushPrefs).where(PushPrefs.owner_key.in_(owners))).scalars()}
    uids = {u for u in (_owner_user_id(o) for o in owners) if u}
    users = {u.id: u for u in db.execute(select(AppUser).where(AppUser.id.in_(uids))).scalars()} if uids else {}
    ok_owner: set[str] = set()
    for o in owners:
        uid = _owner_user_id(o)
        if o == EMERGENCY:
            is_admin = True
        else:
            user = users.get(uid) if uid else None
            if user is None or not user.is_active:
                continue
            is_admin = user.role == ROLE_ADMIN
        prefs = normalize_prefs(rows.get(o), is_admin)
        if not prefs["events"].get(pref):
            continue
        if is_admin:
            if prefs["follow"] != "all" and analyst_user_id not in prefs["follow"]:
                continue
        elif uid != analyst_user_id:
            continue
        ok_owner.add(o)
    return [s for s in subs if s.owner_key in ok_owner]


def _send_one(sub: PushSubscription, payload: dict[str, Any], keys: dict[str, str], subject: str) -> str:
    """«ok», «gone» (iscrizione scaduta: si spegne) o «fail»."""
    from pywebpush import WebPushException, webpush

    try:
        webpush(
            subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=keys["private"],
            vapid_claims={"sub": subject},
            ttl=TTL_SECONDS,
            timeout=10,
        )
        return "ok"
    except WebPushException as exc:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        logger.warning("push non consegnata (%s): %s", code, str(exc)[:200])
        return "gone" if code in (404, 410) else "fail"
    except Exception:  # noqa: BLE001 - un dispositivo non ferma gli altri
        logger.warning("push non consegnata", exc_info=True)
        return "fail"


def deliver(db: Session, subs: list[PushSubscription], payload: dict[str, Any], now: datetime, sender: Any = None) -> tuple[int, int]:
    from app.core.config import get_settings

    keys = vapid_keys(db)
    if keys is None or not subs:
        return 0, 0
    send = sender or _send_one
    subject = get_settings().push_vapid_subject
    sent = failed = 0
    for sub in subs:
        res = send(sub, payload, keys, subject)
        if res == "ok":
            sent += 1
            sub.last_ok_at = now
            sub.fail_count = 0
        else:
            failed += 1
            sub.fail_count = (sub.fail_count or 0) + 1
            if res == "gone" or sub.fail_count >= MAX_FAILS:
                sub.disabled_at = now
    return sent, failed


def notify_round(db: Session, now: datetime | None = None, *, sender: Any = None) -> dict[str, Any]:
    """Un giro: prepara gli avvisi maturati, salva quelli nuovi e li manda a chi li vuole."""
    now = now or datetime.now(timezone.utc)
    out = {"candidates": 0, "new": 0, "sent": 0, "failed": 0, "bootstrap": False}
    cands = collect(db, now)
    out["candidates"] = len(cands)
    first_round = not db.execute(select(func.count()).select_from(PushEvent)).scalar()
    if first_round:
        out["bootstrap"] = True
        db.add(PushEvent(event_key="bootstrap", kind="bootstrap", title="Notifiche attivate", body="Primo giro", created_at=now, sent=0, failed=0))
    known = set()
    if cands:
        known = set(db.execute(select(PushEvent.event_key).where(PushEvent.event_key.in_([c["key"] for c in cands]))).scalars())
    for c in cands:
        if c["key"] in known:
            continue
        known.add(c["key"])
        ev = PushEvent(event_key=c["key"], kind=c["kind"], analyst_user_id=c["analyst_user_id"], title=c["title"][:160],
                       body=c["body"], url=c.get("url"), created_at=now, sent=0, failed=0)
        db.add(ev)
        out["new"] += 1
        if first_round:
            continue
        payload = {"title": ev.title, "body": ev.body, "url": ev.url or "/", "tag": ev.event_key, "kind": ev.kind}
        sent, failed = deliver(db, _recipients(db, ev.analyst_user_id, c["pref"]), payload, now, sender)
        ev.sent, ev.failed = sent, failed
        out["sent"] += sent
        out["failed"] += failed
    db.commit()
    return out


def send_test(db: Session, owner_key: str, now: datetime, sender: Any = None) -> tuple[int, int]:
    subs = active_subs(db, owner_key)
    payload = {"title": "🔔 Notifiche attive", "body": "Da adesso gli avvisi delle progressioni arrivano qui.", "url": "/", "tag": "test"}
    out = deliver(db, subs, payload, now, sender)
    db.commit()
    return out


def recent_events(db: Session, owner_key: str, limit: int = 20) -> list[dict[str, Any]]:
    """Ultimi avvisi che questa persona puo' vedere (l'analista solo i suoi)."""
    q = select(PushEvent).where(PushEvent.kind != "bootstrap").order_by(PushEvent.created_at.desc(), PushEvent.id.desc())
    if not _is_admin_owner(db, owner_key):
        q = q.where(PushEvent.analyst_user_id == _owner_user_id(owner_key))
    return [
        {"key": ev.event_key, "kind": ev.kind, "title": ev.title, "body": ev.body, "at": _aware(ev.created_at).isoformat()}
        for ev in db.execute(q.limit(limit)).scalars()
    ]


def analysts_for(db: Session, owner_key: str) -> list[dict[str, Any]]:
    from app.services.analyst.progression_board import first_names

    q = select(AnalystProgression.user_id).where(AnalystProgression.status != PROG_CLOSED)
    if not _is_admin_owner(db, owner_key):
        q = q.where(AnalystProgression.user_id == _owner_user_id(owner_key))
    ids = set(db.execute(q).scalars())
    nm = first_names(db, ids)
    return [{"user_id": i, "name": nm.get(i)} for i in sorted(ids)]


def is_admin_owner(db: Session, owner_key: str) -> bool:
    return _is_admin_owner(db, owner_key)


