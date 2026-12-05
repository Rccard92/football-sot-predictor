"""Quote dei mercati giocatore (05/12/2026).

- cecchino_v4_player_odds: tiri, tiri in porta, falli, parate e marcatori per giocatore dalle stesse risposte /odds
  gia' scaricate (nessuna chiamata in piu'). Solo una tabella nuova, nessun dato toccato.

Revision ID: 20261205190000_v4_player_odds
Revises: 20261205160000_v4_fixture_full
Create Date: 2026-12-05 19:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261205190000_v4_player_odds"
down_revision: Union[str, Sequence[str], None] = "20261205160000_v4_fixture_full"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "cecchino_v4_player_odds"
JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if TABLE in insp.get_table_names():
        return
    op.create_table(
        TABLE,
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("fixture_id", sa.BigInteger(), sa.ForeignKey("cecchino_v4_fixtures.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bookmaker_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("taken_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("bets_json", JSON, nullable=False),
        sa.Column("lines_json", JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_cecchino_v4_player_odds_fixture_taken", TABLE, ["fixture_id", "taken_at"])


def downgrade() -> None:
    op.drop_index("ix_cecchino_v4_player_odds_fixture_taken", table_name=TABLE)
    op.drop_table(TABLE)
