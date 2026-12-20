"""Cassa unica per analista (prompt di Giovanni del 20/12/2026, risposte alle 6 domande dello stesso giorno).

Le progressioni Segni X e Segni X PT non hanno piu' una cassa propria: usano la cassa della progressione normale
dell'analista (pagina «Tutte le casse»). Qui il ponte fra le due, senza tabelle nuove:
- le giocate Segni a soldi veri (riga con mode «reale», non tolta) entrano nei conti della progressione normale come
  righe in piu' del mese (giorno della partita): cassa, esposizione, tetto del giorno, calo, stop del mese, chiusura
  del mese. Le righe sulla carta non toccano la cassa;
- bank_at: la cassa chiusa dell'analista in un momento, per l'inizio dei cicli Segni (cassa del ciclo = 20% della
  cassa unica di quel momento, base = 2% della cassa del ciclo);
- senza progressione normale aperta le X e le X PT restano sulla carta («nessuna cassa aperta»).
Lo stop generale a 700 € delle Segni non c'e' piu': vale lo stop del mese della cassa unica (-20%, pausa automatica,
riapre il 1° del mese), che ferma anche le Segni.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystEntry
from app.models.analyst_progression import PROG_CLOSED, AnalystProgression, AnalystProgressionMonth
from app.models.analyst_segni import AnalystSegniEntry, AnalystSegniProgression
from app.services.analyst import progression as calc

MODE_REAL = "reale"
NO_BANK = "nessuna cassa aperta"
SEGNI_LABELS = {"X": "Segni X", "XPT": "Segni X PT"}
_EPOCH = datetime.min.replace(tzinfo=timezone.utc)
_has_tables: dict[Any, bool] = {}


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def enabled(db: Session) -> bool:
    """Le tabelle delle Segni ci sono (sempre in produzione; nei database di prova solo se create)."""
    bind = db.get_bind()
    hit = _has_tables.get(bind)
    if hit is None:
        try:
            # con la connessione della sessione: una connessione a parte, chiusa, annullerebbe le scritture in corso
            # (database di prova con una connessione sola)
            names = set(inspect(db.connection()).get_table_names())
            hit = {"analyst_segni_entries", "analyst_segni_progressions"} <= names
        except Exception:  # noqa: BLE001
            hit = False
        _has_tables[bind] = hit
    return hit


def normal_progression(db: Session, user_id: int) -> AnalystProgression | None:
    """La progressione normale aperta dell'analista (attiva, in pausa o in stop del mese): e' la sua cassa unica."""
    return db.execute(
        select(AnalystProgression).where(AnalystProgression.user_id == int(user_id), AnalystProgression.status != PROG_CLOSED)
        .order_by(AnalystProgression.opened_at.desc(), AnalystProgression.id.desc())
    ).scalars().first()


def segni_rows(
    db: Session, user_id: int, month: date | None = None, *, with_paper: bool = False
) -> list[tuple[AnalystSegniEntry, AnalystEntry, str]]:
    """Le giocate Segni a soldi veri dell'analista (non tolte), del mese indicato (giorno della partita): (riga, giocata,
    tipo). Ordine: giorno, calcio d'inizio, id. with_paper: anche quelle sulla carta (solo per mostrarle)."""
    if not enabled(db):
        return []
    q = (
        select(AnalystSegniEntry, AnalystEntry, AnalystSegniProgression.kind)
        .join(AnalystSegniProgression, AnalystSegniProgression.id == AnalystSegniEntry.progression_id)
        .join(AnalystEntry, AnalystEntry.id == AnalystSegniEntry.entry_id)
        .where(
            AnalystSegniProgression.user_id == int(user_id),
            AnalystSegniEntry.removed_at.is_(None),
        )
    )
    if not with_paper:
        q = q.where(AnalystSegniEntry.mode == MODE_REAL)
    if month is not None:
        q = q.where(AnalystSegniEntry.day >= month, AnalystSegniEntry.day < calc.next_month(month))
    out = [(pe, e, kind) for pe, e, kind in db.execute(q).all()]
    out.sort(key=lambda t: (t[0].day, _aware(t[0].kickoff) or _EPOCH, t[0].id))
    return out


def calc_rows(items: list[tuple[AnalystSegniEntry, AnalystEntry, str]]) -> list[calc.Row]:
    """Le righe Segni come righe dei conti della progressione normale (stessa forma di progression_db._calc_rows)."""
    return [
        calc.Row(
            day=pe.day,
            stake=calc.D(pe.stake),
            profit=None if pe.profit is None or pe.outcome is None else calc.D(pe.profit),
            kickoff=pe.kickoff,
            settled_at=pe.closed_at,
            extra={"segni": kind},
        )
        for pe, _, kind in items
    ]


def has_open(items: list[tuple[AnalystSegniEntry, AnalystEntry, str]]) -> bool:
    return any(pe.outcome is None for pe, _, _ in items)


def won(items: list[tuple[AnalystSegniEntry, AnalystEntry, str]]) -> int:
    return sum(1 for pe, _, _ in items if pe.outcome == "won")


def bank_at(db: Session, prog: AnalystProgression, at: datetime | None) -> Decimal:
    """Cassa unica chiusa in un momento: inizio del mese di quel momento + esiti chiusi fino a quel momento (normali e
    Segni a soldi veri), al centesimo. Prima dell'apertura della progressione: la cassa iniziale."""
    from app.services.analyst import progression_db as pdb

    when = _aware(at) or datetime.now(timezone.utc)
    month = calc.month_of(calc.rome_day(when))
    if month >= prog.month:
        month, start = prog.month, calc.D(prog.month_start_bank)
    else:
        m = db.execute(
            select(AnalystProgressionMonth).where(AnalystProgressionMonth.progression_id == prog.id, AnalystProgressionMonth.month == month)
        ).scalar_one_or_none()
        if m is None:
            return calc.q2(prog.initial_bank)
        start = calc.D(m.start_bank)
    rows = pdb.calc_rows_all(db, prog, pdb._rows(db, prog, month), month)
    total = start
    for r in rows:
        if r.profit is None:
            continue
        closed = _aware(r.settled_at) or _aware(r.kickoff) or _EPOCH
        if closed <= when:
            total += calc.D(r.profit)
    return calc.q2(total)
