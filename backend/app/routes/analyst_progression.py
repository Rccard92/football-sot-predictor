"""API delle Progressioni del Diario (Prompt P di Giovanni, 05/12/2026).

Letture (Prompt P punto 8, sola GET, stessa autenticazione): elenco, una progressione con righe/giorni/grafico,
storico dei mesi. Scritture, tutte nel registro: attivazione, aggiunta con i 5 controlli rifatti qui, tolta con
motivo, richiesta e approvazione della %, pausa/riattiva/chiudi, approvazione delle chiusure, regole.
L'analista vede e tocca solo la sua progressione; gli amministratori vedono tutto e sono i soli ad approvare.
"""

from __future__ import annotations

import io
from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.user_auth import Principal
from app.models.analyst_journal import AnalystEntry
from app.models.analyst_progression import PROG_CLOSED, AnalystProgression
from app.routes.analyst_journal import _health_token, _writer, journal_principal
from app.services.analyst import day_limits
from app.services.analyst import progression as calc
from app.services.analyst import progression_db as pdb
from app.services.analyst.journal import settle_entries
from app.services.analyst.progression_refresh import refresh_before_stake, status as refresh_status

router = APIRouter(prefix="/analyst-journal/progressions", tags=["analyst-progressions"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _start_month(raw: Any) -> date | None:
    """«2026-11» o «2026-11-01» -> 1° novembre 2026 (ricostruzione dei mesi passati); vuoto -> parte da oggi."""
    if raw in (None, ""):
        return None
    try:
        text = str(raw).strip()
        return date.fromisoformat(text + "-01" if len(text) == 7 else text).replace(day=1)
    except ValueError:
        raise HTTPException(status_code=400, detail="Mese di partenza non valido (AAAA-MM)") from None


def _admin(principal: Principal) -> None:
    if not principal.is_admin:
        raise HTTPException(status_code=403, detail="Solo gli amministratori")


def _uid(principal: Principal) -> int | None:
    return principal.user.id if principal.user is not None else None


def _visible(db: Session, principal: Principal, pid: int) -> AnalystProgression:
    prog = db.get(AnalystProgression, pid)
    if prog is None:
        raise HTTPException(status_code=404, detail="Progressione non trovata")
    if not principal.is_admin and (principal.user is None or prog.user_id != principal.user.id):
        raise HTTPException(status_code=403, detail="Progressione di un altro analista")
    return prog


def _own(db: Session, principal: Principal, pid: int) -> AnalystProgression:
    prog = _visible(db, principal, pid)
    if principal.user is None or prog.user_id != principal.user.id:
        raise HTTPException(status_code=403, detail="Solo l'analista della progressione può farlo")
    return prog


def _own_or_admin(db: Session, principal: Principal, pid: int) -> AnalystProgression:
    """Doppie (Giovanni, 01/01/2027): le crea e le toglie l'analista o un amministratore per lui; il Registro dice chi."""
    return _visible(db, principal, pid) if principal.is_admin else _own(db, principal, pid)


def _run(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except pdb.ProgressionError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from None
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Operazione già fatta (doppio clic?)") from None


def _refresh(db: Session, user_id: int | None, now: datetime) -> None:
    """Prima di ogni lettura: esiti delle giocate, righe delle progressioni e chiusure dei mesi passati."""
    settle_entries(db, user_id=user_id, now=now)
    pdb.ensure_month_closes(db, now)


# --- letture -----------------------------------------------------------------------------------------------


@router.get("")
def list_progressions(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    now = _now()
    _refresh(db, None if principal.is_admin else _uid(principal), now)
    rules = pdb.load_rules(db)
    me = _uid(principal)
    mine = None
    if me is not None:
        prog = db.execute(
            select(AnalystProgression).where(AnalystProgression.user_id == me).order_by(AnalystProgression.opened_at.desc())
        ).scalars().first()
        if prog is not None:
            mine = pdb.summary(db, prog, now, rules, pdb.names(db, {prog.user_id}))
    out: dict[str, Any] = {"mine": mine, "is_admin": principal.is_admin, "rules": rules}
    # 17/12/2026: tetto di giocate al giorno (campo aggiunto). L'analista vede il suo, l'amministratore tutti.
    limits = day_limits.load(db)
    out["day_limits"] = {str(k): v for k, v in limits.items() if principal.is_admin or k == me}
    if principal.is_admin:
        out["admin"] = pdb.admin_overview(db, now)
    return out


def _cap_reason(body: dict[str, Any]) -> str | None:
    """Motivo per entrare oltre il tetto di giocate al giorno (17/12/2026), se scritto."""
    text = str(body.get("cap_reason") or "").strip()
    return text or None


@router.get("/rules")
def get_rules(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"rules": pdb.load_rules(db)}


@router.get("/recent")
def recent(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Riquadro «In progressione» della Dashboard: giocate in progressione (aperte prima) e quante sono in gioco."""
    now = _now()
    uid = None if principal.is_admin else _uid(principal)
    if not principal.is_admin and uid is None:
        return {"has_progression": False, "open_count": 0, "rows": []}
    _refresh(db, uid, now)
    return pdb.recent_rows(db, uid, now)


@router.get("/cron/close", dependencies=[Depends(_health_token)])
def cron_close(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Cron leggero delle 00:05 (chiave DIARIO_HEALTH_TOKEN): esiti e chiusure dei mesi. Si puo' rifare."""
    now = _now()
    settle_entries(db, now=now)
    from app.services.analyst.live_settle import reconcile_live_settled

    reconciled = reconcile_live_settled(db, now)
    return {"closed": pdb.ensure_month_closes(db, now), "live_reconciled": reconciled}


@router.get("/{pid}")
def get_progression(pid: int, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    prog = _visible(db, principal, pid)
    now = _now()
    _refresh(db, prog.user_id, now)
    db.refresh(prog)
    out = pdb.detail(db, prog, now)
    out["can_admin"] = principal.is_admin
    out["is_owner"] = principal.user is not None and principal.user.id == prog.user_id
    out["refresh"] = refresh_status(db, now)  # 12/12/2026: ora dell'ultimo controllo delle partite
    return out


@router.get("/{pid}/months")
def get_months(pid: int, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    prog = _visible(db, principal, pid)
    now = _now()
    _refresh(db, prog.user_id, now)
    db.refresh(prog)
    out = pdb.months(db, prog, now)
    out["can_admin"] = principal.is_admin
    return out


@router.get("/{pid}/months/{month}/rows")
def get_month_rows(pid: int, month: date, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    prog = _visible(db, principal, pid)
    return {"rows": pdb.month_rows(db, prog, calc.month_of(month))}


@router.get("/{pid}/months/export")
def export_months(pid: int, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> StreamingResponse:
    """«Scarica Excel» (P3-12): storico dei mesi con tutte le colonne e le giocate di ogni mese."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    prog = _visible(db, principal, pid)
    now = _now()
    data = pdb.months(db, prog, now)
    wb = Workbook()
    ws = wb.active
    ws.title = "Mesi"
    head = ["Mese", "%", "Giocate", "Vinte", "Inizio", "Fine", "Soglia", "Utile da dividere", "Calo max %", "Amministratori",
            "Reinvestito", "Analista", "Cassa che riparte", "Da recuperare", "Stato", "Approvata da", "Approvata il"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
    num = lambda v: None if v is None else float(v)  # noqa: E731
    for m in data["months"]:
        ws.append([
            m["month"][:7], num(m["pct"]), m["plays"], m["won"], num(m["start_bank"]), num(m["end_bank"]), num(m["hwm_before"]),
            num(m["distributable"]), num(m["max_drawdown_pct"]), num(m["admin_share"]), num(m["reinvest"]), num(m["analyst_share"]),
            num(m["next_bank"]), num(m["to_recover"]), m["status_label"], m["approved_by"], (m["approved_at"] or "")[:16],
        ])
    rows = wb.create_sheet("Giocate")
    rows.append(["Mese", "Data", "Gara", "Campionato", "Segno", "Quota", "Cassa al salvataggio", "Puntata", "Esito", "Utile", "Cassa dopo", "Eccezione", "Live", "Calcolo dello stake"])
    for c in rows[1]:
        c.font = Font(bold=True)
    for m in data["months"]:
        for r in pdb.month_rows(db, prog, date.fromisoformat(m["month"])):
            rows.append([
                m["month"][:7], r["day"], r["title"], r["league_name"], r["market_label"], num(r["quota"]),
                num(r["bank_morning"]), num(r["stake"]), r["state"], num(r["profit"]), num(r["bank_after"]), r["exception_reason"] or "",
                " · ".join(x for x in (r.get("live_badge"), r.get("live_annulled"), r.get("late_note")) if x),
                " · ".join(x for x in (r.get("stake_formula"), r.get("stake_note")) if x),
            ])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    name = (data["progression"]["user_name"] or "analista").replace(" ", "_")
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="progressione_{name}_{now:%Y%m%d}.xlsx"'},
    )


@router.get("/{pid}/check/{entry_id}")
def check_entry(
    pid: int, entry_id: int, cap_reason: str | None = None, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Il riquadro di conferma (P2b): puntata, vincita possibile, i 5 controlli ed esposizione dopo."""
    prog = _visible(db, principal, pid)
    entry = db.get(AnalystEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Giocata non trovata")
    now = _now()
    refresh_before_stake(db, now)  # 12/12/2026: la puntata parte dalla cassa di adesso
    _refresh(db, prog.user_id, now)
    db.refresh(prog)
    return pdb.check_entry(db, prog, entry, now, cap_reason)


@router.get("/{pid}/combo-options")
def combo_options(pid: int, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Giocate salvate che possono fare da gamba di una doppia (finestra «Crea doppia», 02/01/2027)."""
    return pdb.combo_options(db, _visible(db, principal, pid), _now())


@router.get("/{pid}/stake-preview")
def stake_preview(pid: int, quota: str, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Stake secondo la quota (07/12/2026) che la progressione darebbe adesso: lo usa il modulo «Aggiungi al diario»."""
    prog = _visible(db, principal, pid)
    now = _now()
    _refresh(db, prog.user_id, now)
    db.refresh(prog)
    return _run(pdb.stake_preview, db, prog, quota.replace(",", "."), now)


# --- scritture dell'analista --------------------------------------------------------------------------------


@router.post("/{pid}/entries")
def add_entry(pid: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    prog = _own(db, principal, pid)
    try:
        entry_id = int(body.get("entry_id"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="entry_id mancante") from None
    entry = db.get(AnalystEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Giocata non trovata")
    settle_entries(db, user_id=prog.user_id)
    return {"added": _run(pdb.add_entry, db, prog, entry, _uid(principal), None, _cap_reason(body))}


@router.post("/{pid}/entries/{entry_id}/remove")
def remove_entry(pid: int, entry_id: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    prog = _own(db, principal, pid)
    _run(pdb.remove_entry, db, prog, entry_id, str(body.get("reason") or ""), _uid(principal))
    return {"removed": True}


@router.post("/{pid}/combos/check")
def check_combo(pid: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Conferma della schedina da 2 gare (12/12/2026): quota totale, puntata e controlli. Non scrive nulla."""
    prog = _visible(db, principal, pid)
    now = _now()
    refresh_before_stake(db, now)
    _refresh(db, prog.user_id, now)
    db.refresh(prog)
    return _run(pdb.check_combo, db, prog, body.get("entry_ids"), body.get("quota"), now, _cap_reason(body))


@router.post("/{pid}/combos")
def add_combo(pid: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    prog = _own_or_admin(db, principal, pid)
    settle_entries(db, user_id=prog.user_id)
    return {
        "added": _run(
            pdb.add_combo, db, prog, body.get("entry_ids"), body.get("quota"), _uid(principal), None, _cap_reason(body), bookmaker=body.get("bookmaker")
        )
    }


@router.post("/{pid}/combos/{row_id}/remove")
def remove_combo(pid: int, row_id: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    prog = _own_or_admin(db, principal, pid)
    _run(pdb.remove_entry, db, prog, None, str(body.get("reason") or ""), _uid(principal), row_id=row_id)
    return {"removed": True}


@router.post("/{pid}/combos/{row_id}/stake")
def set_combo_stake(pid: int, row_id: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    _admin(principal)
    prog = _visible(db, principal, pid)
    _run(pdb.set_stake, db, prog, None, str(body.get("stake") or "").replace(",", "."), str(body.get("reason") or ""), _uid(principal), row_id=row_id)
    return {"ok": True}


@router.post("/{pid}/pct-request")
def pct_request(pid: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    prog = _visible(db, principal, pid)
    if not principal.is_admin and prog.user_id != _uid(principal):
        raise HTTPException(status_code=403, detail="Progressione di un altro analista")
    _run(pdb.request_pct, db, prog, body.get("pct"), _uid(principal), principal.is_admin)
    return {"ok": True}


# --- scritture degli amministratori ---------------------------------------------------------------------------


@router.post("")
def open_progression(body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    _admin(principal)
    writer = _writer(principal, db)
    try:
        analyst_id = int(body.get("user_id"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="user_id mancante") from None
    prog = _run(pdb.open_progression, db, analyst_id, body.get("initial_bank"), body.get("pct"), writer.id, None, _start_month(body.get("start_month")))
    return {"id": prog.id}


@router.post("/{pid}/entries/{entry_id}/stake")
def set_stake(pid: int, entry_id: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Lo stake e' calcolato e bloccato: lo cambia solo l'amministratore, con il motivo nel Registro (07/12/2026, punto 3)."""
    _admin(principal)
    prog = _visible(db, principal, pid)
    _run(pdb.set_stake, db, prog, entry_id, str(body.get("stake") or "").replace(",", "."), str(body.get("reason") or ""), _uid(principal))
    return {"ok": True}


@router.post("/{pid}/pct-approve")
def pct_approve(pid: int, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    _admin(principal)
    prog = _visible(db, principal, pid)
    _run(pdb.approve_pct, db, prog, _uid(principal))
    return {"ok": True}


@router.post("/{pid}/pct")
def pct_set(pid: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """L'amministratore cambia la percentuale: vale dalla prossima giocata, fino a fine mese (30/12/2026, punto 11)."""
    _admin(principal)
    prog = _visible(db, principal, pid)
    _run(pdb.set_pct, db, prog, body.get("pct"), _uid(principal))
    return {"pct": f"{calc.D(prog.pct):g}"}


@router.post("/{pid}/capital")
def capital_choice(pid: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Fine mese: «riporta» (a 1.000 €) o «continua» (30/12/2026, punto 10). Solo amministratori."""
    from app.services.analyst import capital

    _admin(principal)
    prog = _visible(db, principal, pid)
    row = _run(capital.choose, db, prog, str(body.get("choice") or ""), _uid(principal))
    return {"choice": row.choice, "new_bank": f"{row.new_bank:.2f}"}


@router.post("/{pid}/{action}")
def change_status(pid: int, action: str, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    if action not in ("pause", "resume", "close"):
        raise HTTPException(status_code=404, detail="Azione sconosciuta")
    _admin(principal)
    prog = _visible(db, principal, pid)
    if prog.status == PROG_CLOSED:
        raise HTTPException(status_code=409, detail="Progressione chiusa")
    _run(pdb.set_status, db, prog, action, _uid(principal))
    return {"status": prog.status}


@router.post("/months/{mid}/approve")
def approve_month(mid: int, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    _admin(principal)
    m = _run(pdb.approve_month, db, mid, _uid(principal))
    return {"id": m.id, "status": m.status}


@router.patch("/day-limits")
def patch_day_limit(body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Tetto di giocate con soldi veri al giorno per un analista (risposta 5 di Giovanni, 17/12/2026). Vuoto = nessuno."""
    _admin(principal)
    try:
        uid = int(body.get("user_id"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="user_id mancante") from None
    before = day_limits.limit_for(db, uid)
    try:
        after = day_limits.save(db, uid, body.get("limit"), _uid(principal))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    who = pdb.names(db, {uid}).get(uid, f"analista {uid}")
    pdb.log(db, None, _uid(principal), "tetto_giorno", f"Tetto di giocate al giorno di {who}: {before or 'nessuno'} → {after or 'nessuno'}")
    db.commit()
    return {"user_id": uid, "limit": after}


@router.patch("/rules")
def patch_rules(body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    _admin(principal)
    return {"rules": _run(pdb.save_rules, db, body, _uid(principal))}
