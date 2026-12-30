"""Schedine in progressione (12/12/2026): letture comuni a cassa, chiusura in diretta, home e notifiche.

Una schedina e' una riga di analyst_progression_entries con legs_json: due giocate del Diario (le gambe) e una sola
puntata. Le gambe restano giocate normali del Diario, con il loro esito: da li' si ricava quello della schedina.
I calcoli puri (quota totale, gambe nulle, esito) sono in progression.py.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystEntry
from app.models.analyst_progression import AnalystProgressionEntry
from app.services.analyst import progression as calc

SETTLED = ("won", "lost", "void")


def is_combo(pe: AnalystProgressionEntry) -> bool:
    return bool(pe.legs_json)


def leg_ids(pe: AnalystProgressionEntry) -> list[int]:
    return [int(leg["entry_id"]) for leg in pe.legs_json or []]


def combo_key(entry_ids: list[int]) -> str:
    return "-".join(str(i) for i in sorted(entry_ids))


def legs(db: Session, pe: AnalystProgressionEntry) -> list[tuple[Decimal, AnalystEntry]]:
    """(quota presa, giocata) di ogni gamba, nell'ordine del via."""
    out: list[tuple[Decimal, AnalystEntry]] = []
    for leg in pe.legs_json or []:
        e = db.get(AnalystEntry, int(leg["entry_id"]))
        if e is not None:
            out.append((calc.D(leg["quota"]), e))
    return out


def entries_of(db: Session, pe: AnalystProgressionEntry, e: AnalystEntry) -> list[AnalystEntry]:
    """Le giocate di una riga: una per la singola, le gambe per la schedina."""
    return [x for _, x in legs(db, pe)] if is_combo(pe) else [e]


def _outcomes(db: Session, pe: AnalystProgressionEntry) -> list[tuple[Decimal, str | None]]:
    return [(q, x.outcome if x.outcome in SETTLED else None) for q, x in legs(db, pe)]


def row_result(db: Session, pe: AnalystProgressionEntry, e: AnalystEntry) -> tuple[str | None, Decimal | None]:
    """Esito e utile di una riga dagli esiti delle sue giocate; (None, None) finche' non e' decisa."""
    if is_combo(pe):
        return calc.combo_result(pe.stake, pe.quota, _outcomes(db, pe))
    if e.outcome not in SETTLED:
        return None, None
    return e.outcome, calc.outcome_profit(pe.stake, pe.quota, e.outcome)


def paying_quota(db: Session, pe: AnalystProgressionEntry) -> Decimal:
    """Quota che paga la riga se vince: quella presa, o quella ridotta se una gamba e' nulla (vale 1)."""
    return calc.combo_effective_quota(pe.quota, _outcomes(db, pe)) if is_combo(pe) else calc.D(pe.quota)


def clv(db: Session, pe: AnalystProgressionEntry) -> tuple[float | None, float | None]:
    """(CLV, probabilita' attesa) della doppia dalla chiusura delle due gare; una gamba nulla non conta."""
    return calc.combo_clv((q, x.closing_prob, x.outcome) for q, x in legs(db, pe))


def active_combos(db: Session, *, open_only: bool = False, progression_ids: set[int] | None = None) -> list[AnalystProgressionEntry]:
    """Schedine non tolte (combo_key torna NULL quando si tolgono)."""
    q = select(AnalystProgressionEntry).where(AnalystProgressionEntry.combo_key.is_not(None))
    if open_only:
        q = q.where(AnalystProgressionEntry.profit.is_(None))
    if progression_ids is not None:
        q = q.where(AnalystProgressionEntry.progression_id.in_(progression_ids))
    return list(db.execute(q.order_by(AnalystProgressionEntry.id)).scalars().all())


def rows_with_entry(db: Session, entry_id: int) -> list[AnalystProgressionEntry]:
    """Righe attive che dipendono da una giocata: la singola e le schedine che la contengono."""
    singles = db.execute(
        select(AnalystProgressionEntry).where(
            AnalystProgressionEntry.entry_id == entry_id,
            AnalystProgressionEntry.removed_at.is_(None),
            AnalystProgressionEntry.combo_key.is_(None),
        )
    ).scalars().all()
    return list(singles) + [pe for pe in active_combos(db) if entry_id in leg_ids(pe)]


def title(db: Session, pe: AnalystProgressionEntry, e: AnalystEntry) -> str:
    return " + ".join(f"{x.home_team} – {x.away_team}" for x in entries_of(db, pe, e))


def text(db: Session, pe: AnalystProgressionEntry, e: AnalystEntry) -> str:
    """Testo del Registro: «Casa – Ospite, Over 1,5» o «doppia Casa – Ospite (Over 1,5 a 1,36) + …»."""
    if not is_combo(pe):
        return f"{e.home_team} – {e.away_team}, {e.market_label}"
    return "doppia " + " + ".join(f"{x.home_team} – {x.away_team} ({x.market_label} a {calc.fmt_quota(q)})" for q, x in legs(db, pe))
