"""Chiusura in diretta delle giocate in progressione (06/12/2026).

Due colonne nuove e vuote su analyst_entries: settle_source ("live" quando l'esito e' deciso a partita in corso)
e live_settle_json (minuto, punteggio visto, ultima osservazione e ricontrollo con il finale ufficiale).
Nessun dato toccato.

Revision ID: 20261206180000_live_settle
Revises: 20261206100000_v4_probabili
Create Date: 2026-12-06 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261206180000_live_settle"
down_revision: Union[str, Sequence[str], None] = "20261206100000_v4_probabili"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "analyst_entries"
JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(TABLE)}
    if "settle_source" not in cols:
        op.add_column(TABLE, sa.Column("settle_source", sa.String(length=8), nullable=True))
    if "live_settle_json" not in cols:
        op.add_column(TABLE, sa.Column("live_settle_json", JSON, nullable=True))


def downgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(TABLE)}
    if "live_settle_json" in cols:
        op.drop_column(TABLE, "live_settle_json")
    if "settle_source" in cols:
        op.drop_column(TABLE, "settle_source")
