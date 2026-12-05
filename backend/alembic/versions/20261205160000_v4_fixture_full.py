"""Partite complete della stagione in corso (05/12/2026).

- cecchino_v4_fixture_full: per ogni partita finita la risposta completa di /fixtures?ids= (arbitro, eventi,
  formazioni con allenatori e panchine, statistiche di squadra e di ogni giocatore). Solo una tabella nuova,
  nessun dato toccato.

Revision ID: 20261205160000_v4_fixture_full
Revises: 20261205130000_v5_player_stats
Create Date: 2026-12-05 16:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261205160000_v4_fixture_full"
down_revision: Union[str, Sequence[str], None] = "20261205130000_v5_player_stats"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "cecchino_v4_fixture_full"


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if TABLE in insp.get_table_names():
        return
    op.create_table(
        TABLE,
        sa.Column("fixture_id", sa.BigInteger(), sa.ForeignKey("cecchino_v4_fixtures.id"), primary_key=True),
        sa.Column("api_fixture_id", sa.BigInteger(), nullable=False),
        sa.Column("payload_json", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_cecchino_v4_fixture_full_api_fixture_id", TABLE, ["api_fixture_id"])


def downgrade() -> None:
    op.drop_index("ix_cecchino_v4_fixture_full_api_fixture_id", table_name=TABLE)
    op.drop_table(TABLE)
