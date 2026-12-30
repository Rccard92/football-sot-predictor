"""Cassa di PROVA delle Segni X e X PT (Word unico di Giovanni del 30/12/2026, punto 8).

Una sola per analista, comune a X e X PT. Parte uguale alla cassa vera nel momento del passaggio e si muove solo con i
risultati delle giocate in prova. Esposizione e stop del mese hanno le stesse percentuali della cassa vera, calcolate
sulla cassa di prova. Non tocca cassa vera, esposizione vera, tetto del giorno e stop del mese vero.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_segni import AnalystPaperBank, AnalystSegniEntry, AnalystSegniProgression
from app.services.analyst import cassa_unica as cu
from app.services.analyst import progression as calc

MODE_PAPER = "carta"


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def get(db: Session, user_id: int) -> AnalystPaperBank | None:
    return db.execute(select(AnalystPaperBank).where(AnalystPaperBank.user_id == int(user_id))).scalar_one_or_none()


def open_bank(db: Session, user_id: int, now: datetime) -> AnalystPaperBank | None:
    """La cassa di prova dell'analista; se manca nasce adesso, uguale alla cassa vera. None senza cassa vera aperta."""
    bank = get(db, user_id)
    if bank is not None:
        return bank
    nprog = cu.normal_progression(db, user_id)
    if nprog is None:
        return None
    real = cu.bank_at(db, nprog, now)
    bank = AnalystPaperBank(user_id=int(user_id), started_at=now, start_bank=real, month=calc.month_of(calc.rome_day(now)), month_start_bank=real)
    db.add(bank)
    db.flush()
    return bank


def rows(db: Session, bank: AnalystPaperBank, month: Any = None) -> list[AnalystSegniEntry]:
    """Giocate in prova entrate da quando la cassa di prova esiste (quelle sulla carta di prima non la muovono)."""
    q = (
        select(AnalystSegniEntry)
        .join(AnalystSegniProgression, AnalystSegniProgression.id == AnalystSegniEntry.progression_id)
        .where(
            AnalystSegniProgression.user_id == bank.user_id,
            AnalystSegniEntry.mode == MODE_PAPER,
            AnalystSegniEntry.removed_at.is_(None),
            AnalystSegniEntry.added_at >= bank.started_at,
        )
    )
    if month is not None:
        q = q.where(AnalystSegniEntry.day >= month, AnalystSegniEntry.day < calc.next_month(month))
    return list(db.execute(q.order_by(AnalystSegniEntry.added_at, AnalystSegniEntry.id)).scalars())


@dataclass
class PaperState:
    bank: Decimal  # cassa di prova chiusa
    exposure: Decimal
    cap: Decimal
    stop: Decimal
    month_start: Decimal

    @property
    def available(self) -> Decimal:
        return calc.q2(self.bank - self.exposure)

    @property
    def stopped(self) -> bool:
        return self.bank <= self.stop


def _sum(items: list[AnalystSegniEntry]) -> Decimal:
    return sum((calc.D(pe.profit) for pe in items if pe.outcome is not None and pe.profit is not None), Decimal(0))


def state(db: Session, user_id: int, rules: dict[str, Any]) -> PaperState | None:
    bank = get(db, user_id)
    if bank is None:
        return None
    mine = rows(db, bank, bank.month)
    value = calc.q2(calc.D(bank.month_start_bank) + _sum(mine))
    return PaperState(
        bank=value,
        exposure=calc.q2(sum((calc.D(pe.stake) for pe in rows(db, bank) if pe.outcome is None), Decimal(0))),
        cap=calc.exposure_cap(value, rules["exposure_cap_pct"]),
        stop=calc.stop_level(bank.month_start_bank, rules["stop_pct"]),
        month_start=calc.D(bank.month_start_bank),
    )


def bank_at(db: Session, bank: AnalystPaperBank, at: datetime | None) -> Decimal:
    """Cassa di prova chiusa in un momento (inizio dei cicli in prova)."""
    from app.services.analyst import capital as cap

    when = _aware(at) or datetime.now(timezone.utc)
    month = calc.month_of(calc.rome_day(when))
    if month >= bank.month:
        month, start = bank.month, calc.D(bank.month_start_bank)
    else:
        move = next((m for m in cap.moves(db, bank.user_id, cap.KIND_PAPER) if m.month == month), None)
        start = calc.D(move.start_bank) if move is not None else calc.D(bank.start_bank)
    done = [pe for pe in rows(db, bank, month) if pe.closed_at is not None and _aware(pe.closed_at) <= when]
    return calc.q2(start + _sum(done))


def ensure_month_closes(db: Session, user_id: int, now: datetime) -> int:
    """Chiude i mesi finiti della cassa di prova, quando non ci sono giocate in prova aperte; poi segue la scelta della
    cassa vera, se e' gia' stata fatta."""
    from app.services.analyst import capital as cap

    bank = get(db, user_id)
    closed = 0
    current = calc.month_of(calc.rome_day(now))
    while bank is not None and bank.month < current:
        mine = rows(db, bank, bank.month)
        if any(pe.outcome is None for pe in mine):
            break
        month = bank.month
        end = calc.q2(calc.D(bank.month_start_bank) + _sum(mine))
        cap.open_move(db, user_id, cap.KIND_PAPER, month, bank.month_start_bank, end)
        bank.month, bank.month_start_bank = calc.next_month(month), end
        real = next((m for m in cap.moves(db, user_id) if m.month == month and m.decided_at is not None), None)
        if real is not None:
            cap.paper_choice(db, user_id, month, real.choice, real.decided_by, now)
        db.flush()
        closed += 1
    return closed
