"""Diario analisi, correttivi del 04/12/2026 (prompt 10): calendario ufficiale della stagione dal fornitore.

- analyst_season_calendars: tutte le gare del campionato nella stagione (una chiamata per campionato a settimana),
  per le giornate totali per girone, le gare rimaste esatte e la pausa invernale. Solo una tabella nuova.

Revision ID: 20261205100000_diario_calendario
Revises: 20261203100000_diario_blocco_a
Create Date: 2026-12-05 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261205100000_diario_calendario"
down_revision: Union[str, Sequence[str], None] = "20261203100000_diario_blocco_a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "analyst_season_calendars" in insp.get_table_names():
        return
    op.create_table(
        "analyst_season_calendars",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("league_id", sa.BigInteger(), nullable=False),
        sa.Column("season_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("games", sa.Integer(), nullable=True),
        sa.Column("games_json", sa.JSON(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("league_id", "season_id", name="uq_analyst_season_calendars_league_season"),
    )


def downgrade() -> None:
    # niente si cancella (regola del progetto)
    pass
