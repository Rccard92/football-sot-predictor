"""Correzioni una tantum del Word unico del 30/12/2026 (punti 3, 4, 5 e 8): si fanno una volta, alla pubblicazione.

- registro delle progressioni al centesimo (puntata e utile delle righe del mese in corso);
- schede uguali al registro: puntata e utile mancanti o diversi. Ogni valore cambiato lascia una rettifica con valore di
  prima, valore nuovo, motivo e ora (analyst_entry_changes), e una riga nel Registro della progressione;
- le tre progressioni Segni passano in prova, con la cassa di prova uguale alla cassa vera di quel momento;
- tetto di giocate consigliate di Giovanni: 3 al giorno.
Niente si cancella. Il segno «fatto» sta in analyst_settings.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_capitolato import AnalystEntryChange
from app.models.analyst_journal import AnalystEntry, AnalystSetting
from app.models.analyst_progression import PROG_CLOSED, AnalystProgression
from app.models.app_user import AppUser
from app.services.analyst import cassa_unica as cu
from app.services.analyst import day_limits
from app.services.analyst import progression as calc
from app.services.analyst import progression_combo as combo
from app.services.analyst import progression_db as pdb
from app.services.analyst import segni as S
from app.services.analyst import segni_db as sdb

DONE_KEY = "word_unico_30dic"
GIOVANNI, GIOVANNI_LIMIT = 1, 3
WHY_ROUND = "Registro al centesimo (Word unico del 30/12/2026, punto 4)"
WHY_ENTRY = "La scheda prende puntata e utile dal registro della progressione (Word unico del 30/12/2026, punti 3 e 4)"


def done(db: Session) -> bool:
    return db.get(AnalystSetting, DONE_KEY) is not None


def _txt(v: Any) -> str | None:
    return None if v is None else f"{calc.D(v).normalize():f}"


def _change(db: Session, entry_id: int, field: str, old: Any, new: Any, why: str) -> None:
    db.add(AnalystEntryChange(entry_id=entry_id, user_id=None, field=field, old_value=_txt(old), new_value=_txt(new), after_kickoff=True, reason=why))


def _align(db: Session, e: AnalystEntry, stake: Any, profit: Any) -> bool:
    """Scheda = registro. True se qualcosa e' cambiato."""
    touched = False
    new_stake = float(calc.q2(stake))
    if e.stake is None or calc.q2(e.stake) != calc.q2(stake):
        _change(db, e.id, "stake", e.stake, new_stake, WHY_ENTRY)
        e.stake = new_stake
        touched = True
    if profit is not None and (e.profit is None or calc.q2(e.profit) != calc.q2(profit)):
        _change(db, e.id, "profit", e.profit, float(calc.q2(profit)), WHY_ENTRY)
        e.profit = float(calc.q2(profit))
        touched = True
    return touched


def fix_register(db: Session, prog: AnalystProgression, now: datetime) -> dict[str, Any]:
    rows = pdb._rows(db, prog)
    before = after = Decimal(0)
    rounded = aligned = 0
    for pe, e in rows:
        if pe.day >= prog.month:
            before += calc.D(pe.profit)
        s2 = calc.q2(pe.stake)
        p2 = None if pe.profit is None else calc.q2(pe.profit)
        if calc.D(pe.stake) != s2 or (p2 is not None and calc.D(pe.profit) != p2):
            if calc.D(pe.stake) != s2:
                _change(db, pe.entry_id, "registro_puntata", pe.stake, s2, WHY_ROUND)
                pe.stake = s2
            if p2 is not None and calc.D(pe.profit) != p2:
                _change(db, pe.entry_id, "registro_utile", pe.profit, p2, WHY_ROUND)
                pe.profit = p2
            rounded += 1
        if pe.day >= prog.month:
            after += calc.D(pe.profit)
        if not combo.is_combo(pe) and _align(db, e, pe.stake, pe.profit):
            aligned += 1
    for spe, e, _kind in cu.segni_rows(db, prog.user_id):
        if _align(db, e, spe.stake, spe.profit):
            aligned += 1
    if rounded or aligned:
        pdb.log(
            db, prog.id, None, "rettifica",
            f"Rettifica del 30/12/2026: {rounded} righe del registro portate al centesimo, {aligned} schede allineate al registro. "
            f"Utile delle giocate del mese da {calc.D(before).normalize():f} € a {calc.fmt_eur(after)} €.",
            now,
        )
    return {"rounded": rounded, "aligned": aligned, "before": str(before), "after": str(after)}


def run_once(db: Session, now: datetime | None = None) -> dict[str, Any] | None:
    """Tutto insieme, in una sola transazione. None se e' gia' stato fatto."""
    if done(db):
        return None
    now = now or datetime.now(timezone.utc)
    out: dict[str, Any] = {"at": now.isoformat(), "register": {}, "segni": []}
    for prog in list(db.execute(select(AnalystProgression).where(AnalystProgression.status != PROG_CLOSED)).scalars()):
        out["register"][str(prog.id)] = fix_register(db, prog, now)
    db.flush()
    if cu.enabled(db):
        for sp in sdb.all_progressions(db):
            if sp.mode == S.MODE_REAL and cu.normal_progression(db, sp.user_id) is not None:
                sdb.set_mode(db, sp, S.MODE_PAPER, None, now, commit=False)
                out["segni"].append(sp.id)
    if db.get(AppUser, GIOVANNI) is not None and day_limits.limit_for(db, GIOVANNI) is None:
        day_limits.save(db, GIOVANNI, GIOVANNI_LIMIT, None)
        who = pdb.names(db, {GIOVANNI}).get(GIOVANNI, "l'analista")
        pdb.log(db, None, None, "tetto_giorno", f"Giocate consigliate al giorno di {who}: nessuno → {GIOVANNI_LIMIT}", now)
        out["limit"] = GIOVANNI_LIMIT
    db.add(AnalystSetting(key=DONE_KEY, value_json=out, updated_by=None))
    db.commit()
    return out
