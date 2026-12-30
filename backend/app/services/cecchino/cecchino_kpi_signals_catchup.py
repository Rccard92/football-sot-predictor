"""Segnali KPI: recupero dei giorni senza attivazioni (Word unico di Giovanni del 30/12/2026, punto 1).

Dal congelamento del 05/12/2026 la scansione non salvava piu' i segnali KPI e la loro copia v3/v3.1: dal 07/12 la
diagnostica era vuota. La scansione li salva di nuovo; qui si ricreano i giorni rimasti vuoti, dal pannello KPI e
dall'anteprima v3/v3.1 gia' salvati con la partita (nessuna chiamata API, nessun dato inventato).

Si puo' rifare senza danni: lavora solo sui giorni con partite idonee e nessuna attivazione, un giorno alla volta.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.cecchino_kpi_signal_activation import CecchinoKpiSignalActivation
from app.models.cecchino_today_fixture import ELIGIBILITY_ELIGIBLE, CecchinoTodayFixture

logger = logging.getLogger(__name__)

CATCHUP_FROM = date(2026, 12, 7)


def _today() -> date:
    return datetime.now(timezone.utc).astimezone(ZoneInfo("Europe/Rome")).date()


def daily_counts(db: Session, date_from: date, date_to: date) -> list[dict[str, Any]]:
    """Diagnostica giorno per giorno: partite idonee, attivazioni salvate, con la copia v3, gia' valutate."""
    fixtures = dict(
        db.execute(
            select(CecchinoTodayFixture.scan_date, func.count(CecchinoTodayFixture.id))
            .where(
                CecchinoTodayFixture.scan_date >= date_from,
                CecchinoTodayFixture.scan_date <= date_to,
                CecchinoTodayFixture.eligibility_status == ELIGIBILITY_ELIGIBLE,
                CecchinoTodayFixture.kpi_panel_json.isnot(None),
            )
            .group_by(CecchinoTodayFixture.scan_date)
        ).all()
    )
    A = CecchinoKpiSignalActivation
    rows = db.execute(
        select(
            A.scan_date,
            func.count(A.id),
            func.count(func.distinct(A.today_fixture_id)),
            func.count(A.id).filter(A.evaluation_status.in_(("won", "lost"))),
        )
        .where(A.scan_date >= date_from, A.scan_date <= date_to, A.is_current.is_(True))
        .group_by(A.scan_date)
    ).all()
    signals = {d: (int(n), int(f), int(done)) for d, n, f, done in rows}
    out = []
    day = date_from
    while day <= date_to:
        n, f, done = signals.get(day, (0, 0, 0))
        out.append({"day": day.isoformat(), "eligible_fixtures": int(fixtures.get(day, 0)), "signals": n, "fixtures_with_signals": f, "evaluated": done})
        day += timedelta(days=1)
    return out


def missing_days(db: Session, date_from: date, date_to: date) -> list[date]:
    """Giorni con partite idonee e nessun segnale salvato."""
    return [date.fromisoformat(d["day"]) for d in daily_counts(db, date_from, date_to) if d["eligible_fixtures"] and not d["signals"]]


def catch_up(db: Session, *, date_from: date | None = None, date_to: date | None = None) -> dict[str, Any]:
    """Ricrea i giorni vuoti, uno alla volta (la memoria si libera a ogni giorno)."""
    from app.services.cecchino.cecchino_kpi_signals import backfill_kpi_signals

    start, end = date_from or CATCHUP_FROM, date_to or _today()
    done: dict[str, Any] = {}
    for day in missing_days(db, start, end):
        res = backfill_kpi_signals(db, date_from=day, date_to=day, only_missing=True, evaluate_after=True)
        done[day.isoformat()] = {k: res.get(k) for k in ("fixtures", "created", "failed")}
        db.expunge_all()
    return done


def run_in_background(delay_s: int = 180) -> None:
    """All'avvio, in sottofondo: ricrea i giorni rimasti vuoti. Senza giorni vuoti costa due conteggi."""
    import time

    from app.core.database import SessionLocal

    time.sleep(delay_s)
    db = SessionLocal()
    try:
        done = catch_up(db)
        if done:
            logger.info("Segnali KPI: giorni ricreati %s", done)
    except Exception:  # noqa: BLE001 - il recupero non deve mai fermare l'avvio
        logger.exception("Segnali KPI: recupero dei giorni vuoti fallito")
        db.rollback()
    finally:
        db.close()
