"""Cron della chiusura in diretta delle giocate in progressione (06/12/2026).

Uso (Railway cron ogni 10 minuti):
  python -m app.jobs.analyst_live_settle
Se non ci sono giocate aperte in progressione con partita iniziata, esce senza chiamate API-Football.
ANALYST_LIVE_SETTLE_ENABLED=false lo mette in pausa; ANALYST_LIVE_SETTLE_DAILY_CAP e' il tetto di chiamate al giorno.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone

from app.core.config import get_settings
from app.core.database import SessionLocal

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
    settings = get_settings()
    if not settings.analyst_live_settle_enabled:
        logger.info("analyst_live_settle in pausa (ANALYST_LIVE_SETTLE_ENABLED=false)")
        return 0
    from app.services.analyst.live_settle import JOB_ID, run_live_settle
    from app.services.analyst.progression_refresh import MANUAL_EVERY, claim
    from app.services.api_football_client import ApiFootballClient
    from app.services.api_usage_context import ApiUsageContext

    db = SessionLocal()
    try:
        client = ApiFootballClient(usage_context=ApiUsageContext(job_id=JOB_ID))
        # 12/12/2026: turno condiviso con la pagina Progressione, che a partite in corso controlla ogni 2 minuti
        if claim(db, datetime.now(timezone.utc), MANUAL_EVERY):
            result = run_live_settle(db, client, daily_cap=int(settings.analyst_live_settle_daily_cap))
            logger.info("analyst_live_settle %s", json.dumps(result, default=str, ensure_ascii=False))
        else:
            logger.info("analyst_live_settle: partite appena controllate dalla pagina Progressione")
        # rinviate/annullate e altre chiusure del Diario anche senza aprire la pagina (09/12/2026)
        try:
            from app.services.analyst.live_settle import settle_from_journal

            logger.info("analyst_live_settle diario %s", json.dumps(settle_from_journal(db), default=str, ensure_ascii=False))
        except Exception:  # noqa: BLE001 - non ferma il resto del giro
            logger.exception("chiusura del Diario fallita")
            db.rollback()
        # giocate LIVE del Diario (06/12/2026, punto 10): ricontrollo antitrucco 5 minuti dopo il salvataggio
        try:
            from app.services.analyst.live_entries import JOB_ID as LIVE_JOB_ID
            from app.services.analyst.live_entries import run_recheck

            recheck = run_recheck(db, ApiFootballClient(usage_context=ApiUsageContext(job_id=LIVE_JOB_ID)))
            logger.info("analyst_live_entry recheck %s", json.dumps(recheck, default=str, ensure_ascii=False))
        except Exception:  # noqa: BLE001 - il ricontrollo non ferma la chiusura in diretta
            logger.exception("analyst_live_entry recheck fallito")
            db.rollback()
        # notifiche push delle progressioni (09/12/2026): solo database, nessuna chiamata API-Football
        if settings.push_enabled:
            try:
                from app.services.analyst.push_notify import notify_round

                logger.info("progressioni push %s", json.dumps(notify_round(db), default=str, ensure_ascii=False))
            except Exception:  # noqa: BLE001 - le notifiche non fermano la chiusura in diretta
                logger.exception("progressioni push fallite")
                db.rollback()
        return 0
    except Exception:  # noqa: BLE001
        logger.exception("analyst_live_settle fallito")
        db.rollback()
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
