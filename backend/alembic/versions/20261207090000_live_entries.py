"""Giocate LIVE del Diario (correzioni di Giovanni del 06/12/2026, punto 10).

Due colonne nuove e vuote su analyst_entries: is_live (giocata salvata a gara in corso) e live_json (minuto,
risultato e ora del salvataggio, controllo antitrucco, conferma o annullamento). Nessun dato toccato: le giocate
pre-gara restano con is_live e live_json NULL.

Revision ID: 20261207090000_live_entries
Revises: 20261206180000_live_settle
Create Date: 2026-12-07 09:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261207090000_live_entries"
down_revision: Union[str, Sequence[str], None] = "20261206180000_live_settle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "analyst_entries"
JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(TABLE)}
    if "is_live" not in cols:
        op.add_column(TABLE, sa.Column("is_live", sa.Boolean(), nullable=True))
    if "live_json" not in cols:
        op.add_column(TABLE, sa.Column("live_json", JSON, nullable=True))


def downgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(TABLE)}
    if "live_json" in cols:
        op.drop_column(TABLE, "live_json")
    if "is_live" in cols:
        op.drop_column(TABLE, "is_live")
