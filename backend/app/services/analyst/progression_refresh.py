"""Cassa in tempo reale (12/12/2026, richiesta di Giovanni, intervalli scelti con Antonio per spendere poco).

La pagina Progressione rilegge la cassa dal database ogni minuto (nessuna chiamata API-Football). Qui si decide quando
chiedere le partite al fornitore mentre qualcuno guarda la pagina o sta per comprare:

- solo se c'e' una giocata in progressione che puo' gia' decidersi (live_settle.due_for_check: un 1X2 non prima di 100
  minuti dal via, un mercato del primo tempo solo finche' e' aperto);
- un solo controllo per tutti ogni 2 minuti: il turno si prenota nel database, quindi due pagine aperte, o una pagina e
  il cron, non raddoppiano le chiamate. «Aggiorna ora» puo' anticiparlo, mai sotto il minuto;
- a pagina chiusa resta il cron ogni 10 minuti, che ha sempre le sue chiamate (CRON_RESERVE).

Un errore del fornitore non blocca mai la pagina ne' l'acquisto: resta la cassa dell'ultimo controllo.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystSetting
from app.services.analyst import live_settle

logger = logging.getLogger(__name__)

KEY = "progression_last_check"
AUTO_EVERY = timedelta(minutes=2)
MANUAL_EVERY = timedelta(minutes=1)
CRON_RESERVE = 100
CALL_TIMEOUT_S = 8.0


def _stored(row: AnalystSetting | None) -> datetime | None:
    return live_settle._parse((row.value_json or {}).get("at")) if row is not None else None


def last_check(db: Session) -> datetime | None:
    return _stored(db.get(AnalystSetting, KEY, populate_existing=True))


def claim(db: Session, now: datetime, every: timedelta) -> bool:
    """Prenota il turno: vero per uno solo, e solo se l'ultimo controllo e' piu' vecchio di every."""
    row = db.get(AnalystSetting, KEY, populate_existing=True)
    value = {"at": now.isoformat()}
    if row is None:
        db.add(AnalystSetting(key=KEY, value_json=value, updated_at=now))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            return False
        return True
    at = _stored(row)
    if at is not None and now - at < every:
        return False
    res = db.execute(
        update(AnalystSetting)
        .where(AnalystSetting.key == KEY, AnalystSetting.updated_at == row.updated_at)
        .values(value_json=value, updated_at=now)
        .execution_options(synchronize_session=False)
    )
    won = res.rowcount == 1
    db.commit()
    return won


def status(db: Session, now: datetime) -> dict[str, Any]:
    """Per la pagina: ora dell'ultimo controllo e quante giocate aperte hanno la partita iniziata."""
    at = last_check(db)
    return {
        "last_check": at.isoformat() if at else None,
        "in_play": len(live_settle.open_progression_entries(db, now)),
        "every_seconds": int(AUTO_EVERY.total_seconds()),
    }


def refresh(db: Session, now: datetime, *, manual: bool = False, client: Any = None) -> dict[str, Any]:
    """Controlla le partite se serve. checked = chiamata fatta adesso; reason = perche' no."""
    from app.core.config import get_settings

    settings = get_settings()
    out: dict[str, Any] = {"checked": False, "settled": 0, "reason": None}
    entries = live_settle.open_progression_entries(db, now)
    due = [
        e for e in entries
        if live_settle.due_for_check(e, now) or (manual and live_settle.due_for_watch(e, now))
    ]
    if not settings.analyst_live_settle_enabled:
        out["reason"] = "in pausa"
    elif not due:
        out["reason"] = "nessuna partita da controllare adesso"
    elif not claim(db, now, MANUAL_EVERY if manual else AUTO_EVERY):
        out["reason"] = "controllato da poco"
    else:
        if client is None:
            from app.services.api_football_client import ApiFootballClient
            from app.services.api_usage_context import ApiUsageContext

            client = ApiFootballClient(
                timeout_s=CALL_TIMEOUT_S, usage_context=ApiUsageContext(job_id=live_settle.JOB_ID), single_attempt=True
            )
        cap = max(0, int(settings.analyst_live_settle_daily_cap) - CRON_RESERVE)
        try:
            res = live_settle.run_live_settle(db, client, now, daily_cap=cap)
            out["checked"] = res["calls"] > 0
            out["settled"] = res["settled"]
            if res["skipped_cap"]:
                out["reason"] = "tetto di chiamate del giorno raggiunto: il controllo continua ogni 10 minuti"
            elif res["errors"]:
                out["reason"] = "il fornitore non ha risposto"
        except Exception:  # noqa: BLE001 - la pagina e l'acquisto vanno avanti con la cassa di prima
            logger.exception("controllo delle partite dalla pagina fallito")
            db.rollback()
            out["reason"] = "controllo non riuscito"
    out.update(status(db, now))
    return out


def refresh_before_stake(db: Session, now: datetime) -> None:
    """Prima della conferma di una giocata: se una partita in corso e' da controllare, la cassa si aggiorna ora."""
    try:
        refresh(db, now)
    except Exception:  # noqa: BLE001
        logger.exception("controllo prima della puntata fallito")
        db.rollback()
