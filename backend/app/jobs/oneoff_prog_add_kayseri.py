"""Una tantum (07/12/2026, richiesta di Antonio): Kayserispor – Bodrum FK, Over PT 0.5 a 1.30, giocata di Giovanni
il 06/12 sul bookmaker ma mai salvata nel Diario. La si registra nel Diario e nella progressione di Giovanni
come eccezione segnata («registrata dopo l'inizio»), con cassa del mattino 1.000 € e puntata 20 € (2%).
Esito dal Today: primo tempo 2-1, finale 2-4 -> vinta, +6,00 €. Idempotente: se la giocata c'e' gia' non fa nulla.

Uso: python -m app.jobs.oneoff_prog_add_kayseri
"""

from __future__ import annotations

import logging
import sys
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.analyst_journal import AnalystEntry
from app.models.analyst_progression import AnalystProgression, AnalystProgressionEntry
from app.services.analyst import progression_db as pdb

logger = logging.getLogger(__name__)

TODAY_FIXTURE_ID = 78514
PROVIDER_FIXTURE_ID = 1585855
GIOVANNI = 1
PROGRESSION_ID = 1
REASON = "Registrata dopo l'inizio: giocata sul bookmaker il 06/12 e non salvata nel Diario; inserita dall'admin il 07/12 su richiesta di Antonio."


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
    db = SessionLocal()
    try:
        exists = db.execute(
            select(AnalystEntry.id).where(AnalystEntry.user_id == GIOVANNI, AnalystEntry.today_fixture_id == TODAY_FIXTURE_ID)
        ).first()
        if exists:
            logger.info("oneoff_prog_add_kayseri: gia' presente (entry %s), niente da fare", exists[0])
            return 0
        prog = db.get(AnalystProgression, PROGRESSION_ID)
        if prog is None or prog.user_id != GIOVANNI:
            logger.error("oneoff_prog_add_kayseri: progressione %s non di Giovanni", PROGRESSION_ID)
            return 1
        now = datetime.now(timezone.utc)
        kickoff = datetime(2026, 12, 6, 10, 30, tzinfo=timezone.utc)
        e = AnalystEntry(
            user_id=GIOVANNI,
            today_fixture_id=TODAY_FIXTURE_ID,
            provider_fixture_id=PROVIDER_FIXTURE_ID,
            match_date=date(2026, 12, 6),
            kickoff=kickoff,
            league_name="1. Lig",
            country_name="Turkey",
            home_team="Kayserispor",
            away_team="Bodrum FK",
            source="tabella",
            market_key="OVER_PT_0_5",
            market_label="Over PT 0.5",
            quota=1.30,
            outcome="won",
            result_ht="2-1",
            result_ft="2-4",
            profit_units=0.3,
            settled_at=now,
            is_exception=True,
            exception_reason=REASON,
            notes=REASON,
        )
        db.add(e)
        db.flush()
        pe = AnalystProgressionEntry(
            progression_id=prog.id,
            entry_id=e.id,
            active_key=e.id,
            day=date(2026, 12, 6),
            kickoff=kickoff,
            quota=Decimal("1.30"),
            pct=prog.pct,
            bank_morning=Decimal("1000.00"),
            stake=Decimal("20"),
            is_exception=True,
            exception_reason=REASON,
            added_at=now,
            added_by=None,
            outcome="won",
            profit=Decimal("6.00"),
            settled_at=now,
        )
        db.add(pe)
        pdb.log(
            db, prog.id, None, "aggiunta",
            f"L'admin mette in progressione per Giovanni Kayserispor – Bodrum FK, Over PT 0.5 a 1,30 (20,00 €), vinta +6,00 €. Eccezione: {REASON}",
            now,
        )
        db.commit()
        logger.info("oneoff_prog_add_kayseri: entry %s, riga progressione %s", e.id, pe.id)
        return 0
    except Exception:  # noqa: BLE001
        logger.exception("oneoff_prog_add_kayseri fallito")
        db.rollback()
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
