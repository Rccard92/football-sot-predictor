"""Lettura della partita dell'analista AI della V5 (19/12/2026, docs/v5/LETTURA_PARTITA_PIANO.md).

Una colonna nuova e vuota (lettura_json in cecchino_v5_analyst_reports) e una tabella nuova e vuota
(cecchino_v5_analyst_proposals: i consigli «giocherei» con la probabilita' della V5). Nessun dato esistente toccato.

Revision ID: 20261219120000_v5_lettura
Revises: 20261218100000_ritocchi_17dic
Create Date: 2026-12-19 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261219120000_v5_lettura"
down_revision: Union[str, Sequence[str], None] = "20261218100000_ritocchi_17dic"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REPORTS = "cecchino_v5_analyst_reports"
PROPOSALS = "cecchino_v5_analyst_proposals"


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing = set(insp.get_table_names())
    if REPORTS in existing and "lettura_json" not in {c["name"] for c in insp.get_columns(REPORTS)}:
        op.add_column(REPORTS, sa.Column("lettura_json", sa.JSON(), nullable=True))
    if PROPOSALS not in existing:
        op.create_table(
            PROPOSALS,
            sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
            sa.Column("fixture_id", sa.BigInteger(), nullable=False),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("play_id", sa.BigInteger(), nullable=True),
            sa.Column("market_key", sa.String(64), nullable=False),
            sa.Column("label", sa.String(160), nullable=False),
            sa.Column("probability", sa.Float(), nullable=False),
            sa.Column("model", sa.String(16), nullable=True),
            sa.Column("reason", sa.String(300), nullable=True),
            sa.Column("author", sa.String(64), nullable=False),
            sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_cecchino_v5_analyst_proposals_fixture", PROPOSALS, ["fixture_id"])
        op.create_index("ix_cecchino_v5_analyst_proposals_day", PROPOSALS, ["day"])


def downgrade() -> None:
    # dati raccolti: la tabella si toglie solo se vuota, la colonna resta (mai cancellare dati)
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    if PROPOSALS in existing and not bind.execute(sa.text(f"SELECT 1 FROM {PROPOSALS} LIMIT 1")).first():
        op.drop_table(PROPOSALS)
