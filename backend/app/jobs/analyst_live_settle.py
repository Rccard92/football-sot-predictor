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
    from app.services.api_football_client import ApiFootballClient
    from app.services.api_usage_context import ApiUsageContext

    db = SessionLocal()
    try:
        client = ApiFootballClient(usage_context=ApiUsageContext(job_id=JOB_ID))
        result = run_live_settle(db, client, daily_cap=int(settings.analyst_live_settle_daily_cap))
        logger.info("analyst_live_settle %s", json.dumps(result, default=str, ensure_ascii=False))
        return 0
    except Exception:  # noqa: BLE001
        logger.exception("analyst_live_settle fallito")
        db.rollback()
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
