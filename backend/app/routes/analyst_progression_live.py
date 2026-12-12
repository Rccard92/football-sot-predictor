"""«Progressioni live» della home e notifiche push (09/12/2026).

Stesso prefisso delle Progressioni (stessi permessi: scheda progressioni o diario), ma registrato PRIMA del router
delle progressioni: le sue rotte generiche /{pid} e /{pid}/{action} catturerebbero /board e /push/...
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.user_auth import Principal
from app.routes.analyst_journal import journal_principal
from app.services.analyst import push_notify as push
from app.services.analyst.journal import settle_entries
from app.services.analyst.progression_board import board
from app.services.analyst.progression_refresh import refresh

router = APIRouter(prefix="/analyst-journal/progressions", tags=["analyst-progressions-live"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _owner(principal: Principal) -> str:
    key = push.owner_key_for(principal)
    if key is None:
        raise HTTPException(status_code=403, detail="Notifiche disponibili solo con un accesso personale")
    return key


@router.get("/board")
def get_board(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    now = _now()
    uid = None if principal.is_admin else (principal.user.id if principal.user is not None else None)
    if not principal.is_admin and uid is None:
        return {"now": now.isoformat(), "has_progression": False, "analysts": [], "live": [], "upcoming": [], "closed": []}
    settle_entries(db, user_id=uid, now=now)
    return board(db, uid, now)


@router.post("/refresh")
def refresh_live(manual: bool = False, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Cassa in tempo reale (12/12/2026): controlla le partite in corso se l'ultimo controllo e' vecchio. Una sola
    chiamata per tutti: se un'altra pagina lo ha appena fatto torna solo l'ora dell'ultimo controllo."""
    return refresh(db, _now(), manual=manual)


@router.get("/push/config")
def push_config(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    from app.core.config import get_settings

    owner = _owner(principal)
    enabled = bool(get_settings().push_enabled)
    keys = push.vapid_keys(db, create=True) if enabled else None
    return {
        "enabled": enabled and keys is not None,
        "public_key": keys["public"] if keys else None,
        "prefs": push.get_prefs(db, owner),
        "is_admin": push.is_admin_owner(db, owner),
        "devices": len(push.active_subs(db, owner)),
        "analysts": push.analysts_for(db, owner),
        "event_labels": push.EVENT_LABELS,
        "recent": push.recent_events(db, owner),
    }


@router.post("/push/subscribe")
def push_subscribe(
    request: Request,
    payload: dict[str, Any] = Body(...),
    principal: Principal = Depends(journal_principal),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    owner = _owner(principal)
    try:
        push.subscribe(db, owner, payload.get("subscription"), request.headers.get("user-agent"), _now())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return {"ok": True, "devices": len(push.active_subs(db, owner))}


@router.post("/push/unsubscribe")
def push_unsubscribe(
    payload: dict[str, Any] = Body(...), principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)
) -> dict[str, Any]:
    owner = _owner(principal)
    done = push.unsubscribe(db, owner, str(payload.get("endpoint") or ""), _now())
    return {"ok": done, "devices": len(push.active_subs(db, owner))}


@router.post("/push/prefs")
def push_prefs(
    payload: dict[str, Any] = Body(...), principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)
) -> dict[str, Any]:
    owner = _owner(principal)
    return {"prefs": push.save_prefs(db, owner, payload, _now())}


@router.post("/push/test")
def push_test(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    owner = _owner(principal)
    sent, failed = push.send_test(db, owner, _now())
    return {"sent": sent, "failed": failed, "devices": len(push.active_subs(db, owner))}
