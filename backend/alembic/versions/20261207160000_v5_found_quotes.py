"""Quote trovate per i consigli della scheda V5 (07/12/2026, docs/v5/esami/SCHEDA_PROVA_PREREGISTRAZIONE.md).

Tabella nuova e vuota cecchino_v5_found_quotes: la quota che un utente ha trovato sul proprio bookmaker per un
consiglio della scheda, prima del calcio d'inizio. Nessun dato esistente toccato.

Revision ID: 20261207160000_v5_found_quotes
Revises: 20261207090000_live_entries
Create Date: 2026-12-07 16:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261207160000_v5_found_quotes"
down_revision: Union[str, Sequence[str], None] = "20261207090000_live_entries"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "cecchino_v5_found_quotes"


def upgrade() -> None:
    if TABLE in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        TABLE,
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("play_id", sa.BigInteger(), nullable=False),
        sa.Column("user_key", sa.String(32), nullable=False),
        sa.Column("user_label", sa.String(80), nullable=True),
        sa.Column("quota", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("play_id", "user_key", name="uq_cecchino_v5_found_quotes_play_user"),
    )
    op.create_index("ix_cecchino_v5_found_quotes_play_id", TABLE, ["play_id"])


def downgrade() -> None:
    # tabella nuova: si toglie solo se vuota (mai cancellare dati raccolti)
    bind = op.get_bind()
    if TABLE in sa.inspect(bind).get_table_names() and not bind.execute(sa.text(f"SELECT 1 FROM {TABLE} LIMIT 1")).first():
        op.drop_index("ix_cecchino_v5_found_quotes_play_id", table_name=TABLE)
        op.drop_table(TABLE)
