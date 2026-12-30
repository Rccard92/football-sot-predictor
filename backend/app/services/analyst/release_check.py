"""Controlli di rilascio (Word unico di Giovanni del 30/12/2026, punto 7).

All'avvio di una versione nuova, in sottofondo e in sola lettura sui dati veri:
1. Salute dei dati: nessun controllo che andava bene oggi con la versione di prima e adesso da' errore;
2. tabella dei formati: tutti i campionati ammessi delle gare di oggi hanno la riga, e le righe non sono diminuite;
3. Tabelle A e B del Report non vuote;
4. cassa di ogni progressione = inizio del mese + somma del registro;
5. puntata della scheda = puntata del registro.

GET /api/health/release risponde 200 se tutto passa, 503 altrimenti: Railway lo legge prima di mettere online la
versione nuova; finche' risponde 503 resta online quella di prima. RELEASE_CHECK_SKIP=1 salta il blocco (emergenze).
"""

from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystEntry, AnalystSetting
from app.models.analyst_progression import PROG_CLOSED, AnalystProgression, AnalystProgressionEntry
from app.services.analyst import cassa_unica as cu
from app.services.analyst import progression as calc
from app.services.analyst.version import VERSION

logger = logging.getLogger(__name__)

HEALTH_KEY = "release_health"  # ultimo risultato della Salute dei dati di oggi, con la versione che l'ha calcolato
FORMATS_KEY = "release_formats"  # righe della tabella dei formati dell'ultima versione online
_state: dict[str, Any] = {"status": "in corso", "checks": [], "version": VERSION}


def _setting(db: Session, key: str) -> dict[str, Any]:
    row = db.get(AnalystSetting, key)
    return dict(row.value_json or {}) if row is not None else {}


def _save(db: Session, key: str, value: dict[str, Any]) -> None:
    row = db.get(AnalystSetting, key)
    if row is None:
        db.add(AnalystSetting(key=key, value_json=value, updated_by=None))
    else:
        row.value_json = value


def remember_health(db: Session, day: str, checks: list[dict[str, Any]]) -> None:
    """La Salute dei dati appena calcolata per oggi: e' il confronto per la prossima versione."""
    value = {"day": day, "version": VERSION, "ok": sorted(c["key"] for c in checks if c["status"] != "errore")}
    if _setting(db, HEALTH_KEY) != value:
        _save(db, HEALTH_KEY, value)
        db.commit()


def health_regressions(before: dict[str, Any], day: str, checks: list[dict[str, Any]]) -> list[str]:
    """Controlli che oggi andavano bene con la versione di prima e adesso danno errore. Un controllo nuovo, o un errore
    che c'era gia', non ferma il rilascio."""
    if before.get("day") != day or before.get("version") == VERSION:
        return []
    ok = set(before.get("ok") or [])
    return [str(c.get("label") or c["key"]) for c in checks if c["status"] == "errore" and c["key"] in ok]


def register_mismatches(db: Session) -> list[str]:
    """Schede con la puntata diversa dal registro (righe vere, singole, non tolte)."""
    out = []
    q = (
        select(AnalystEntry.id, AnalystEntry.stake, AnalystProgressionEntry.stake)
        .join(AnalystProgressionEntry, AnalystProgressionEntry.active_key == AnalystEntry.id)
        .where(AnalystProgressionEntry.removed_at.is_(None), AnalystProgressionEntry.legs_json.is_(None))
    )
    for eid, a, b in db.execute(q).all():
        if a is None or calc.q2(a) != calc.q2(b):
            out.append(f"giocata {eid}: scheda {'vuota' if a is None else f'{calc.q2(a):.2f}'}, registro {calc.q2(b):.2f}")
    return out


def bank_mismatches(db: Session, now: datetime) -> list[str]:
    """Cassa di ogni progressione rifatta dalle righe del registro, con una somma indipendente."""
    from app.models.analyst_segni import AnalystSegniEntry, AnalystSegniProgression
    from app.services.analyst import progression_db as pdb

    out = []
    rules = pdb.load_rules(db)
    for prog in db.execute(select(AnalystProgression).where(AnalystProgression.status != PROG_CLOSED)).scalars():
        end = calc.next_month(prog.month)
        total = calc.D(prog.month_start_bank) + calc.D(
            db.execute(
                select(func.coalesce(func.sum(AnalystProgressionEntry.profit), 0)).where(
                    AnalystProgressionEntry.progression_id == prog.id, AnalystProgressionEntry.removed_at.is_(None), pdb._REAL_ROW,
                    AnalystProgressionEntry.day >= prog.month, AnalystProgressionEntry.day < end,
                )
            ).scalar()
        )
        if cu.enabled(db):
            total += calc.D(
                db.execute(
                    select(func.coalesce(func.sum(AnalystSegniEntry.profit), 0))
                    .join(AnalystSegniProgression, AnalystSegniProgression.id == AnalystSegniEntry.progression_id)
                    .where(
                        AnalystSegniProgression.user_id == prog.user_id, AnalystSegniEntry.mode == cu.MODE_REAL, AnalystSegniEntry.removed_at.is_(None),
                        AnalystSegniEntry.outcome.is_not(None), AnalystSegniEntry.day >= prog.month, AnalystSegniEntry.day < end,
                    )
                ).scalar()
            )
        shown = calc.q2(pdb.state(db, prog, now, rules).bank_now)
        if abs(shown - calc.q2(total)) > Decimal("0.00"):
            out.append(f"progressione {prog.id}: mostra {shown:.2f}, registro {calc.q2(total):.2f}")
    return out


def run(db: Session, now: datetime | None = None, *, before_fix: bool = False) -> dict[str, Any]:
    """Tutti i controlli. Non scrive niente finche' non passano. before_fix: le schede non sono ancora state allineate
    (word_unico_30dic), quindi le differenze con il registro sono quelle da correggere e non fermano."""
    from app.routes.analyst_journal import _health
    from app.services.analyst.formats import FORMATS, format_of
    from app.services.analyst.storico import table_a, table_b
    from app.services.analyst.table import day_rows

    now = now or datetime.now(timezone.utc)
    today = calc.rome_day(now)
    health = _health(db, today)["checks"]
    missing = sorted({f"{r.get('country')} · {r.get('league')}" for r in day_rows(db, today) if format_of(r.get("country"), r.get("league")) is None})
    before_rows = int(_setting(db, FORMATS_KEY).get("rows") or 0)
    formats_bad = [f"senza riga: {x}" for x in missing]
    if len(FORMATS) < before_rows:
        formats_bad.append(f"righe diminuite da {before_rows} a {len(FORMATS)}")
    entries = list(db.execute(select(AnalystEntry).where(AnalystEntry.outcome.in_(("won", "lost")))).scalars())
    empty = [n for n, t in (("A", table_a(entries)), ("B", table_b(db))) if not t["rows"]]
    results = [
        ("salute_dati", "Salute dei dati senza errori nuovi", health_regressions(_setting(db, HEALTH_KEY), today.isoformat(), health)),
        ("formati", "Tabella dei formati completa", formats_bad),
        ("tabelle_ab", "Tabelle A e B non vuote", [f"Tabella {n} vuota" for n in empty]),
        ("cassa", "Cassa uguale alla somma del registro", bank_mismatches(db, now)),
        ("puntate", "Puntata della scheda uguale al registro", [] if before_fix else register_mismatches(db)),
    ]
    checks = [{"key": k, "label": label, "ok": not items, "items": items[:25]} for k, label, items in results]
    ok = all(c["ok"] for c in checks)
    if ok:
        _save(db, FORMATS_KEY, {"rows": len(FORMATS), "version": VERSION})
        db.commit()
        remember_health(db, today.isoformat(), health)
    return {"status": "ok" if ok else "bloccato", "checks": checks, "version": VERSION, "at": now.isoformat()}


def skipped() -> bool:
    return (os.getenv("RELEASE_CHECK_SKIP") or "").strip() in ("1", "true", "si")


def current() -> dict[str, Any]:
    return {**_state, "skipped": skipped()}


def passed() -> bool:
    return skipped() or _state["status"] in ("ok", "spento")


def disable() -> None:
    """Servizi senza i lavori del Diario (prove, sviluppo): niente controlli, niente blocco."""
    _state["status"] = "spento"


def _run_in_background() -> None:
    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        from app.services.analyst import word_unico_30dic as fix

        pending = not fix.done(db)
        result = run(db, before_fix=pending)
        if pending and result["status"] == "ok":  # le correzioni una tantum solo se il resto passa, poi si ricontrolla
            logger.info("Word unico 30/12: %s", fix.run_once(db))
            result = run(db)
    except Exception as exc:  # noqa: BLE001 - un controllo che non riesce a girare e' un controllo che non passa
        logger.exception("Controlli di rilascio non riusciti")
        db.rollback()
        result = {"status": "bloccato", "version": VERSION, "checks": [{"key": "errore", "label": "Controlli non riusciti", "ok": False, "items": [type(exc).__name__]}]}
    finally:
        db.close()
    _state.update(result)
    logger.info("Controlli di rilascio %s: %s", result["status"], [c["key"] for c in result["checks"] if not c["ok"]])


def start() -> None:
    threading.Thread(target=_run_in_background, name="release-check", daemon=True).start()
