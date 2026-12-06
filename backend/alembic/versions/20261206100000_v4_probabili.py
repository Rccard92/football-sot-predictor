"""Probabili formazioni SportAPI per le partite V4 (06/12/2026).

- cecchino_v4_sportapi_events: partita V4 -> evento SportAPI (event_id vuoto = non trovato, si riprova piu' tardi).
- cecchino_v4_probable_lineups: fotografie delle formazioni SportAPI (probabili o confermate) con titolari, panchina,
  assenti e id API-Football collegati per nome. Una riga nuova solo quando i titolari cambiano.
Solo tabelle nuove, nessun dato toccato.

Revision ID: 20261206100000_v4_probabili
Revises: 20261206090000_progressioni
Create Date: 2026-12-06 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261206100000_v4_probabili"
down_revision: Union[str, Sequence[str], None] = "20261206090000_progressioni"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

EVENTS = "cecchino_v4_sportapi_events"
LINEUPS = "cecchino_v4_probable_lineups"
JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _fk() -> sa.ForeignKey:
    return sa.ForeignKey("cecchino_v4_fixtures.id", ondelete="CASCADE")


def upgrade() -> None:
    names = sa.inspect(op.get_bind()).get_table_names()
    if EVENTS not in names:
        op.create_table(
            EVENTS,
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("fixture_id", sa.BigInteger(), _fk(), nullable=False),
            sa.Column("event_id", sa.BigInteger(), nullable=True),
            sa.Column("matched_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("match_json", JSON, nullable=True),
            sa.UniqueConstraint("fixture_id", name="uq_cecchino_v4_sportapi_events_fixture"),
        )
    if LINEUPS not in names:
        op.create_table(
            LINEUPS,
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("fixture_id", sa.BigInteger(), _fk(), nullable=False),
            sa.Column("event_id", sa.BigInteger(), nullable=False),
            sa.Column("confirmed", sa.Boolean(), nullable=False),
            sa.Column("taken_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("lineups_json", JSON, nullable=False),
            sa.Column("payload_json", JSON, nullable=True),
        )
        op.create_index("ix_cecchino_v4_probable_lineups_fixture", LINEUPS, ["fixture_id", "taken_at"])


def downgrade() -> None:
    op.drop_index("ix_cecchino_v4_probable_lineups_fixture", table_name=LINEUPS)
    op.drop_table(LINEUPS)
    op.drop_table(EVENTS)
