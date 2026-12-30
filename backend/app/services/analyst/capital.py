"""Fine mese e Registro del capitale (Word unico di Giovanni del 30/12/2026, punto 10, con le risposte dello stesso giorno).

- Alla chiusura del mese la cassa va avanti com'e' («Continua», la scelta che vale se nessuno sceglie).
- «Riporta a 1.000 €», solo amministratori: se la cassa e' sotto 1.000 si ricarica la differenza; se e' sopra si toglie
  la parte oltre 1.000, prima a recuperare le ricariche dell'anno, poi 30% amministratori, 50% analista, 20% riserva
  per le ricariche. Lo strumento calcola e mostra la divisione: niente e' pagato senza l'approvazione del proprietario.
- La scelta si puo' fare quando il mese vecchio e' chiuso (nessuna giocata vera aperta) e fino alla prima giocata vera
  del mese nuovo.
- Ricariche: al massimo 600 € per analista per anno solare, dal 2027. L'anno e' quello del mese chiuso: la ricarica per
  dicembre 2026 non conta nel tetto del 2027. La riserva si mostra, ma non allarga il tetto.
- La cassa di prova delle Segni segue la stessa scelta, con righe sue («prova») e senza tetto.
Le righe del registro non si cancellano mai.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_progression import (
    MONTH_APPROVED,
    MONTH_TO_APPROVE,
    PROG_CLOSED,
    AnalystCapitalMove,
    AnalystProgression,
    AnalystProgressionMonth,
)
from app.services.analyst import cassa_unica as cu
from app.services.analyst import progression as calc

TARGET = Decimal("1000.00")
YEAR_CAP = Decimal("600.00")
CAP_FROM_YEAR = 2027
KIND_REAL, KIND_PAPER = "reale", "prova"
CONTINUE, BRING_BACK = "continua", "riporta"
CHOICE_LABELS = {CONTINUE: "Continua con la cassa attuale", BRING_BACK: "Riporta a 1.000 €"}
CAP_REACHED = "tetto ricariche raggiunto"
THREE_IN_A_ROW = "3 ricariche di fila"
ZERO = Decimal("0.00")


def _money(v: Any) -> str:
    return f"{calc.q2(v):.2f}"


# --- calcolo puro ---------------------------------------------------------------------------------------------------


@dataclass
class BringBack:
    """Cosa succede con «Riporta a 1.000 €»."""

    deposit: Decimal = ZERO
    withdrawal: Decimal = ZERO
    recovered: Decimal = ZERO
    admin_share: Decimal = ZERO
    analyst_share: Decimal = ZERO
    reserve_share: Decimal = ZERO
    new_bank: Decimal = TARGET


def bring_back(end_bank: Any, *, to_recover: Any = 0, deposit_left: Any = None, admin_pct: Any = 30, analyst_pct: Any = 50) -> BringBack:
    """Sotto 1.000: ricarica della differenza, al massimo quella che resta nell'anno (deposit_left, None = nessun tetto).
    Sopra 1.000: la parte oltre recupera prima le ricariche dell'anno, il resto si divide (la riserva prende i centesimi)."""
    end = calc.q2(end_bank)
    if end < TARGET:
        need = TARGET - end
        dep = need if deposit_left is None else min(need, max(ZERO, calc.q2(deposit_left)))
        return BringBack(deposit=dep, new_bank=end + dep)
    over = end - TARGET
    back = min(over, max(ZERO, calc.q2(to_recover)))
    rest = over - back
    admin = calc.q2(rest * calc.D(admin_pct) / 100)
    analyst = calc.q2(rest * calc.D(analyst_pct) / 100)
    return BringBack(withdrawal=over, recovered=back, admin_share=admin, analyst_share=analyst, reserve_share=rest - admin - analyst)


# --- letture --------------------------------------------------------------------------------------------------------


def moves(db: Session, user_id: int, kind: str = KIND_REAL) -> list[AnalystCapitalMove]:
    return list(
        db.execute(
            select(AnalystCapitalMove).where(AnalystCapitalMove.user_id == int(user_id), AnalystCapitalMove.kind == kind).order_by(AnalystCapitalMove.month)
        ).scalars()
    )


def year_totals(db: Session, user_id: int, year: int, *, skip_month: date | None = None) -> dict[str, Decimal | None]:
    """Ricariche, recuperi e quanto resta nell'anno (cassa vera). left = None: nessun tetto (anni prima del 2027)."""
    rows = [m for m in moves(db, user_id) if m.month.year == year and m.month != skip_month]
    dep = sum((calc.D(m.deposit) for m in rows), ZERO)
    rec = sum((calc.D(m.recovered) for m in rows), ZERO)
    res = sum((calc.D(m.reserve_share) for m in rows), ZERO)
    return {
        "deposited": dep,
        "recovered": rec,
        "to_recover": max(ZERO, dep - rec),
        "reserve": res,
        "left": max(ZERO, YEAR_CAP - dep) if year >= CAP_FROM_YEAR else None,
    }


def deposits_in_a_row(items: list[AnalystCapitalMove]) -> int:
    """Quanti degli ultimi mesi chiusi, di fila, hanno avuto una ricarica."""
    n = 0
    for m in reversed(items):
        if calc.D(m.deposit) <= 0:
            break
        n += 1
    return n


def _real_plays(db: Session, prog: AnalystProgression, month: date) -> list[Any]:
    """Giocate vere del mese (normali, doppie e Segni a soldi veri), non tolte."""
    from app.services.analyst import progression_db as pdb

    return [pe for pe, _ in pdb._rows(db, prog, month)] + [pe for pe, _, _ in cu.segni_rows(db, prog.user_id, month)]


def _open(pe: Any) -> bool:
    return pe.profit is None or pe.outcome is None


def choice_state(db: Session, prog: AnalystProgression, now: datetime, rules: dict[str, Any]) -> dict[str, Any] | None:
    """I due pulsanti di fine mese: None quando non c'e' niente da scegliere."""
    current = calc.month_of(calc.rome_day(now))
    if prog.status == PROG_CLOSED:
        return None
    if prog.month < current:
        n = sum(1 for pe in _real_plays(db, prog, prog.month) if _open(pe))
        return {
            "month": prog.month.isoformat(), "can_choose": False, "open_plays": n, "choice": None, "decided": False,
            "reason": f"aspetta: {n} giocat{'a aperta' if n == 1 else 'e aperte'}", "preview": None,
        }
    last = next((m for m in reversed(moves(db, prog.user_id)) if calc.next_month(m.month) == prog.month), None)
    if last is None:
        return None
    locked = bool(_real_plays(db, prog, prog.month))
    paid = last.approved_at is not None and calc.D(last.withdrawal) > 0
    y = year_totals(db, prog.user_id, last.month.year, skip_month=last.month)
    pv = bring_back(last.end_bank, to_recover=y["to_recover"], deposit_left=y["left"], admin_pct=rules["admin_pct"], analyst_pct=rules["analyst_pct"])
    if locked and last.decided_at is None and last.choice == CONTINUE:
        reason = "La prima giocata del mese nuovo è già entrata: la cassa continua"
    elif locked:
        reason = "La prima giocata del mese nuovo è già entrata: la scelta non si cambia più"
    elif paid:
        reason = "La divisione è già stata approvata"
    else:
        reason = None
    blocked_deposit = calc.D(last.end_bank) < TARGET and y["left"] is not None and y["left"] <= 0
    return {
        "month": last.month.isoformat(),
        "can_choose": reason is None,
        "can_bring_back": reason is None and not blocked_deposit,
        "open_plays": 0,
        "choice": last.choice,
        "decided": last.decided_at is not None or locked,
        "reason": reason or (CAP_REACHED if blocked_deposit else None),
        "preview": {k: _money(v) for k, v in pv.__dict__.items()},
    }


# --- chiusura del mese e scelta -------------------------------------------------------------------------------------


def open_move(db: Session, user_id: int, kind: str, month: date, start: Any, end: Any) -> AnalystCapitalMove:
    """La riga del mese chiuso, che nasce con «continua». Si puo' rifare: la riga gia' scritta resta."""
    row = db.execute(
        select(AnalystCapitalMove).where(AnalystCapitalMove.user_id == int(user_id), AnalystCapitalMove.kind == kind, AnalystCapitalMove.month == month)
    ).scalar_one_or_none()
    if row is None:
        s, e = calc.q2(start), calc.q2(end)
        row = AnalystCapitalMove(
            user_id=int(user_id), kind=kind, month=month, start_bank=s, result=e - s, end_bank=e, choice=CONTINUE, deposit=ZERO, withdrawal=ZERO,
            new_bank=e, recovered=ZERO, admin_share=ZERO, analyst_share=ZERO, reserve_share=ZERO,
        )
        db.add(row)
        db.flush()
    return row


def _write(row: AnalystCapitalMove, choice: str, pv: BringBack | None, by: int | None, now: datetime) -> None:
    row.choice = choice
    pv = pv or BringBack(new_bank=calc.q2(row.end_bank))
    for k, v in pv.__dict__.items():
        setattr(row, k, calc.q2(v))
    row.decided_by, row.decided_at = by, now
    row.approved_by = row.approved_at = None


def paper_choice(db: Session, user_id: int, month: date, choice: str, by: int | None, now: datetime) -> None:
    """La cassa di prova segue la scelta della cassa vera: riga sua, senza tetto e senza divisione."""
    from app.services.analyst import paper_bank as pb

    bank = pb.get(db, user_id)
    row = next((m for m in moves(db, user_id, KIND_PAPER) if m.month == month), None)
    if bank is None or row is None or bank.month != calc.next_month(month):
        return
    end = calc.q2(row.end_bank)
    pv = None
    if choice == BRING_BACK:
        pv = BringBack(deposit=max(ZERO, TARGET - end), withdrawal=max(ZERO, end - TARGET))
    _write(row, choice, pv, by, now)
    bank.month_start_bank = row.new_bank


def choose(db: Session, prog: AnalystProgression, choice: str, by: int | None, now: datetime | None = None) -> AnalystCapitalMove:
    """«Riporta a 1.000 €» o «Continua con la cassa attuale» (solo amministratori: lo controlla la route)."""
    from app.services.analyst import progression_db as pdb

    now = now or datetime.now(timezone.utc)
    if choice not in CHOICE_LABELS:
        raise pdb.ProgressionError(400, "Scelta non valida")
    pdb.ensure_month_closes(db, now, prog.id)
    rules = pdb.load_rules(db)
    st = choice_state(db, prog, now, rules)
    if st is None:
        raise pdb.ProgressionError(409, "Nessun mese chiuso da scegliere")
    if not st["can_choose"]:
        raise pdb.ProgressionError(409, st["reason"] or "La scelta non è disponibile")
    if choice == BRING_BACK and not st["can_bring_back"]:
        raise pdb.ProgressionError(409, CAP_REACHED)
    month = date.fromisoformat(st["month"])
    row = next(m for m in moves(db, prog.user_id) if m.month == month)
    pv = None
    if choice == BRING_BACK:
        y = year_totals(db, prog.user_id, month.year, skip_month=month)
        pv = bring_back(row.end_bank, to_recover=y["to_recover"], deposit_left=y["left"], admin_pct=rules["admin_pct"], analyst_pct=rules["analyst_pct"])
    _write(row, choice, pv, by, now)
    prog.month_start_bank = row.new_bank
    prog.hwm = TARGET
    m = db.execute(
        select(AnalystProgressionMonth).where(AnalystProgressionMonth.progression_id == prog.id, AnalystProgressionMonth.month == month)
    ).scalar_one_or_none()
    to_pay = calc.D(row.withdrawal) > 0
    if m is not None:
        m.distributable = calc.D(row.withdrawal) - calc.D(row.recovered)
        m.admin_share, m.analyst_share, m.reinvest, m.next_bank = row.admin_share, row.analyst_share, row.reserve_share, row.new_bank
        m.hwm_after = TARGET
        m.status = MONTH_TO_APPROVE if to_pay else MONTH_APPROVED
        m.approved_by, m.approved_at = (None, None) if to_pay else (by, now)
    who = pdb.names(db, {prog.user_id}).get(prog.user_id, "l'analista")
    pdb.log(db, prog.id, by, "capitale", _choice_text(row, who), now)
    paper_choice(db, prog.user_id, month, choice, by, now)
    db.commit()
    return row


def _choice_text(row: AnalystCapitalMove, who: str) -> str:
    name = calc.month_name(row.month)
    if row.choice == CONTINUE:
        return f"{name} di {who}: si continua con la cassa attuale, {calc.fmt_eur(row.new_bank)} €."
    if calc.D(row.deposit) > 0:
        return f"{name} di {who}: ricarica di {calc.fmt_eur(row.deposit)} €, la cassa riparte da {calc.fmt_eur(row.new_bank)} €."
    if calc.D(row.withdrawal) > 0:
        return (
            f"{name} di {who}: cassa riportata a {calc.fmt_eur(row.new_bank)} €, tolti {calc.fmt_eur(row.withdrawal)} €. "
            f"Recupero ricariche {calc.fmt_eur(row.recovered)} €, amministratori {calc.fmt_eur(row.admin_share)} €, "
            f"analista {calc.fmt_eur(row.analyst_share)} €, riserva {calc.fmt_eur(row.reserve_share)} €. Da approvare: niente è ancora pagato."
        )
    return f"{name} di {who}: la cassa è già a {calc.fmt_eur(row.new_bank)} €."


def lock_choice(db: Session, prog: AnalystProgression, now: datetime) -> None:
    """Prima giocata vera del mese nuovo: se nessuno ha scelto vale «continua», e si scrive."""
    row = next((m for m in reversed(moves(db, prog.user_id)) if calc.next_month(m.month) == prog.month), None)
    if row is None or row.decided_at is not None:
        return
    row.decided_at = now
    m = db.execute(
        select(AnalystProgressionMonth).where(AnalystProgressionMonth.progression_id == prog.id, AnalystProgressionMonth.month == row.month)
    ).scalar_one_or_none()
    if m is not None and m.status != MONTH_APPROVED:
        m.status, m.approved_at = MONTH_APPROVED, now
    from app.services.analyst import progression_db as pdb

    pdb.log(db, prog.id, None, "capitale", f"{calc.month_name(row.month)}: nessuna scelta prima della prima giocata, la cassa continua.", now)


def approve(db: Session, prog_user_id: int, month: date, by: int | None, now: datetime) -> None:
    """Il proprietario approva la divisione del mese (con approve_month)."""
    row = next((m for m in moves(db, prog_user_id) if m.month == month), None)
    if row is not None:
        row.approved_by, row.approved_at = by, now
        if row.decided_at is None:
            row.decided_by, row.decided_at = by, now


# --- pagina «Registro del capitale» e API ------------------------------------------------------------------------------


def _row(m: AnalystCapitalMove) -> dict[str, Any]:
    out = {
        "month": m.month.isoformat(),
        "choice": m.choice,
        "choice_label": CHOICE_LABELS.get(m.choice, m.choice),
        "decided": m.decided_at is not None,
        "approved": m.approved_at is not None,
        "to_approve": calc.D(m.withdrawal) > 0 and m.approved_at is None and m.kind == KIND_REAL,
        "open": False,
    }
    for k in ("start_bank", "result", "end_bank", "deposit", "withdrawal", "new_bank", "recovered", "admin_share", "analyst_share", "reserve_share"):
        out[k] = _money(getattr(m, k))
    return out


def _with_net(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Capitale netto (1.000 + ricariche - prelievi) e risultato totale, mese per mese e nel TOTALE."""
    net, total, dep, wit = TARGET, ZERO, ZERO, ZERO
    for r in rows:
        dep += Decimal(r["deposit"])
        wit += Decimal(r["withdrawal"])
        total += Decimal(r["result"])
        net = TARGET + dep - wit
        r["net_capital"], r["total_result"] = _money(net), _money(total)
    return rows, {
        "deposit": _money(dep), "withdrawal": _money(wit), "net_capital": _money(net), "total_result": _money(total),
        "bank": rows[-1]["new_bank"] if rows else _money(TARGET),
        **{k: _money(sum((Decimal(r[k]) for r in rows), ZERO)) for k in ("recovered", "admin_share", "analyst_share", "reserve_share")},
    }


def _open_row(month: date, start: Any, bank: Any) -> dict[str, Any]:
    zero = _money(0)
    return {
        "month": month.isoformat(), "choice": None, "choice_label": "in corso", "decided": False, "approved": False, "to_approve": False, "open": True,
        "start_bank": _money(start), "result": _money(calc.q2(bank) - calc.q2(start)), "end_bank": _money(bank), "deposit": zero, "withdrawal": zero,
        "new_bank": _money(bank), "recovered": zero, "admin_share": zero, "analyst_share": zero, "reserve_share": zero,
    }


def year_payload(db: Session, user_id: int, year: int) -> dict[str, Any]:
    y = year_totals(db, user_id, year)
    left = y["left"]
    streak = deposits_in_a_row(moves(db, user_id))
    warnings = []
    if left is not None and left <= 0:
        warnings.append({"key": "cap", "tone": "red", "text": CAP_REACHED})
    if streak >= 3:
        warnings.append({"key": "streak", "tone": "yellow", "text": THREE_IN_A_ROW if streak == 3 else f"{streak} ricariche di fila"})
    return {
        "year": year,
        "cap": _money(YEAR_CAP) if left is not None else None,
        "deposited": _money(y["deposited"]),
        "left": None if left is None else _money(left),
        "to_recover": _money(y["to_recover"]),
        "reserve": _money(y["reserve"]),
        "in_a_row": streak,
        "warnings": warnings,
    }


def payload(db: Session, user_id: int | None, now: datetime) -> dict[str, Any]:
    """GET /api/analyst-journal/capital: registro per analista, cassa vera e cassa di prova, con il TOTALE."""
    from app.services.analyst import paper_bank as pb
    from app.services.analyst import progression_db as pdb

    q = select(AnalystProgression).where(AnalystProgression.status != PROG_CLOSED).order_by(AnalystProgression.user_id)
    if user_id is not None:
        q = q.where(AnalystProgression.user_id == int(user_id))
    progs = list(db.execute(q).scalars())
    rules = pdb.load_rules(db)
    nm = pdb.names(db, {p.user_id for p in progs})
    year = calc.rome_day(now).year
    out = []
    for p in progs:
        st = pdb.state(db, p, now, rules)
        rows, total = _with_net([_row(m) for m in moves(db, p.user_id)] + [_open_row(p.month, p.month_start_bank, st.bank_now)])
        item: dict[str, Any] = {
            "user_id": p.user_id, "user_name": nm.get(p.user_id), "progression_id": p.id, "rows": rows, "total": total,
            "year": year_payload(db, p.user_id, year), "choice": choice_state(db, p, now, rules), "paper": None,
        }
        bank = pb.get(db, p.user_id)
        if bank is not None:
            ps = pb.state(db, p.user_id, rules)
            prow, ptot = _with_net([_row(m) for m in moves(db, p.user_id, KIND_PAPER)] + [_open_row(bank.month, bank.month_start_bank, ps.bank)])
            item["paper"] = {"rows": prow, "total": ptot, "started_at": pdb._aware(bank.started_at).isoformat(), "start_bank": _money(bank.start_bank)}
        out.append(item)
    return {"generated_at": now.isoformat(), "target": _money(TARGET), "year_cap": _money(YEAR_CAP), "analysts": out}


__all__ = ["BringBack", "bring_back", "choice_state", "choose", "payload"]
