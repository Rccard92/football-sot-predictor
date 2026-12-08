"""Progressioni: stake secondo la quota (prompt di Giovanni del 07/12/2026, risposte dell'08/12/2026).

Cinque colonne nuove e vuote su analyst_progression_entries: coef_quota, coef_calo, calo_pct, calo_peak (i numeri
usati per lo stake al salvataggio) e stake_note (motivo dell'amministratore se cambia lo stake). Nessun dato
toccato: le giocate gia' salvate restano con il loro stake e le colonne NULL.

Revision ID: 20261208200000_prog_stake_quota
Revises: 20261208180000_v5_market_reports
Create Date: 2026-12-08 20:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261208200000_prog_stake_quota"
down_revision: Union[str, Sequence[str], None] = "20261208180000_v5_market_reports"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "analyst_progression_entries"
COLUMNS = (
    ("coef_quota", sa.Numeric(10, 6)),
    ("coef_calo", sa.Numeric(4, 2)),
    ("calo_pct", sa.Numeric(6, 2)),
    ("calo_peak", sa.Numeric(14, 2)),
    ("stake_note", sa.Text()),
)


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(TABLE)}
    for name, type_ in COLUMNS:
        if name not in cols:
            op.add_column(TABLE, sa.Column(name, type_, nullable=True))


def downgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(TABLE)}
    for name, _ in reversed(COLUMNS):
        if name in cols:
            op.drop_column(TABLE, name)
