"""API delle progressioni Segni X e Segni X PT (prompt del 16/12/2026, risposte di Giovanni del 17/12/2026).

Letture (sola GET, stessa autenticazione del Diario):
- /analyst-journal/progressioni-segni-x e /analyst-journal/progressioni-segni-xpt: righe, cicli e stato di ogni
  progressione del tipo, per il controllo del mattino del CF (punto 7);
- /analyst-journal/segni: le progressioni Segni della pagina Progressioni.
Scritture, tutte nel registro. Dal 20/12/2026 le giocate X e X PT entrano da sole al salvataggio del Diario e la
progressione si apre da sola alla prima (segni_auto.py): l'analista toglie (prima del via, con il motivo) le sue
giocate; l'amministratore cambia solo modalita' (carta o soldi veri), esposizione e pausa.
L'analista vede e tocca solo le sue progressioni; gli amministratori vedono tutto.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.user_auth import Principal
from app.models.analyst_journal import AnalystEntry
from app.models.analyst_segni import AnalystSegniProgression
from app.routes.analyst_journal import journal_principal
from app.services.analyst import segni as S
from app.services.analyst import segni_db as sdb
from app.services.analyst.journal import settle_entries
from app.services.analyst.progression_db import ProgressionError
from app.services.analyst.progression_refresh import refresh_before_stake

router = APIRouter(prefix="/analyst-journal", tags=["analyst-segni"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uid(principal: Principal) -> int | None:
    return principal.user.id if principal.user is not None else None


def _admin(principal: Principal) -> None:
    if not principal.is_admin:
        raise HTTPException(status_code=403, detail="Solo gli amministratori")


def _run(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except ProgressionError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from None
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Operazione già fatta (doppio clic?)") from None


def _kind(raw: str) -> str:
    return _run(sdb.kind_of, raw)


def _scope(principal: Principal) -> int | None:
    """Quali progressioni si leggono: tutte per l'amministratore, le proprie per l'analista."""
    if principal.is_admin:
        return None
    uid = _uid(principal)
    if uid is None:
        raise HTTPException(status_code=403, detail="Nessun analista")
    return uid


def _mine(db: Session, principal: Principal, kind: str) -> AnalystSegniProgression:
    uid = _uid(principal)
    prog = sdb.progression(db, uid, kind) if uid is not None else None
    if prog is None:
        raise HTTPException(status_code=404, detail=f"{S.KINDS[kind]['title']} non attiva: la attiva l'amministratore")
    return prog


def _by_id(db: Session, pid: int) -> AnalystSegniProgression:
    prog = db.get(AnalystSegniProgression, pid)
    if prog is None:
        raise HTTPException(status_code=404, detail="Progressione non trovata")
    return prog


def _entry(db: Session, entry_id: Any) -> AnalystEntry:
    try:
        e = db.get(AnalystEntry, int(entry_id))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="entry_id mancante") from None
    if e is None:
        raise HTTPException(status_code=404, detail="Giocata non trovata")
    return e


def _reason(body: dict[str, Any], key: str) -> str | None:
    text = str(body.get(key) or "").strip()
    return text or None


# --- letture -----------------------------------------------------------------------------------------------------


@router.get("/progressioni-segni-x")
def read_segni_x(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Sola lettura (punto 7 del 16/12): righe, cicli e stato delle progressioni Segni X."""
    settle_entries(db, user_id=_scope(principal))
    return sdb.api_read(db, S.KIND_X, _scope(principal))


@router.get("/progressioni-segni-xpt")
def read_segni_xpt(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Sola lettura (punto 7 del 16/12): righe, cicli e stato delle progressioni Segni X PT."""
    settle_entries(db, user_id=_scope(principal))
    return sdb.api_read(db, S.KIND_XPT, _scope(principal))


@router.get("/segni")
def segni_board(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    scope = _scope(principal)
    settle_entries(db, user_id=scope)
    out = sdb.board(db, scope)
    out["is_admin"] = principal.is_admin
    if principal.is_admin:
        # chi si puo' attivare: gli utenti attivi (l'amministratore sceglie l'analista)
        from sqlalchemy import select

        from app.models.app_user import AppUser

        users = db.execute(select(AppUser.id, AppUser.first_name, AppUser.last_name).where(AppUser.is_active.is_(True)).order_by(AppUser.first_name)).all()
        out["candidates"] = [{"user_id": uid, "user_name": f"{fn} {ln}".strip()} for uid, fn, ln in users]
        from app.services.analyst import day_limits

        out["day_limits"] = {str(k): v for k, v in day_limits.load(db).items()}
    return out


@router.get("/segni/{kind}/check/{entry_id}")
def segni_check(
    kind: str, entry_id: int, cap_reason: str | None = None, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Riquadro di conferma: puntata calcolata dal tool e controlli. Non scrive nulla."""
    k = _kind(kind)
    prog = _mine(db, principal, k)
    now = _now()
    refresh_before_stake(db, now)  # la puntata parte dagli esiti chiusi di adesso
    settle_entries(db, user_id=prog.user_id, now=now)
    return sdb.check_entry(db, prog, _entry(db, entry_id), now, cap_reason)


# --- scritture dell'analista ---------------------------------------------------------------------------------------


AUTO_ONLY = "Dal 20/12 le X e le X PT entrano da sole nella progressione Segni al salvataggio del Diario"


@router.get("/segni/preview")
def segni_preview(
    today_fixture_id: int,
    market_key: str,
    quota: float,
    exception: bool = False,
    exception_reason: str | None = None,
    cap_reason: str | None = None,
    principal: Principal = Depends(journal_principal),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Finestra di salvataggio (20/12/2026): dove andrebbe una X o una X PT e con quale puntata. Non scrive nulla."""
    from app.models.cecchino_today_fixture import CecchinoTodayFixture
    from app.services.analyst.journal import fixture_fields
    from app.services.analyst.segni_auto import preview

    uid = _uid(principal)
    fx = db.get(CecchinoTodayFixture, int(today_fixture_id))
    if uid is None or fx is None or not quota > 1:
        return {"segni": None}
    now = _now()
    refresh_before_stake(db, now)
    settle_entries(db, user_id=uid, now=now)
    out = preview(
        db, user_id=uid, fields=fixture_fields(fx), market_key=market_key, quota=quota, exception=exception,
        exception_reason=" ".join((exception_reason or "").split()) or None, cap_reason=" ".join((cap_reason or "").split()) or None, now=now,
    )
    return {"segni": out}


@router.post("/segni/{kind}/entries")
def segni_add(kind: str, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Non si aggiunge piu' a mano (20/12/2026): la giocata entra da sola al salvataggio."""
    raise HTTPException(status_code=410, detail=AUTO_ONLY)


@router.post("/segni/{kind}/entries/{entry_id}/remove")
def segni_remove(kind: str, entry_id: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    k = _kind(kind)
    prog = _mine(db, principal, k)
    _run(sdb.remove_entry, db, prog, entry_id, str(body.get("reason") or ""), _uid(principal))
    return {"removed": True}


# --- scritture degli amministratori ----------------------------------------------------------------------------------


@router.post("/segni/open")
def segni_open(body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Non si apre piu' a mano (20/12/2026): nasce da sola alla prima X o X PT salvata, con cassa 1.000 €."""
    _admin(principal)
    raise HTTPException(status_code=410, detail="Le progressioni Segni si aprono da sole alla prima giocata X o X PT salvata")


@router.patch("/segni/{pid}/exposure")
def segni_exposure(pid: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    _admin(principal)
    prog = _by_id(db, pid)
    _run(sdb.set_exposure, db, prog, body.get("pct"), _uid(principal))
    return {"exposure_pct": S.fmt_pct(prog.exposure_pct)}


@router.patch("/segni/{pid}/mode")
def segni_mode(pid: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    _admin(principal)
    prog = _by_id(db, pid)
    _run(sdb.set_mode, db, prog, str(body.get("mode") or ""), _uid(principal))
    return {"mode": prog.mode}


@router.post("/segni/{pid}/{action}")
def segni_status(pid: int, action: str, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    if action not in ("pause", "resume"):
        raise HTTPException(status_code=404, detail="Azione sconosciuta")
    _admin(principal)
    prog = _by_id(db, pid)
    _run(sdb.set_pause, db, prog, action, _uid(principal))
    return {"ok": True}
