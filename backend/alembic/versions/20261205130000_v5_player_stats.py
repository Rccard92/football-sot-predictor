"""V5 fase 2 (05/12/2026): tiri, falli e cartellini per giocatore e partita.

- cecchino_v4_player_minutes: otto colonne nuove, vuote per le righe gia' scaricate (arrivano dalla stessa chiamata
  /fixtures/players che gia' si faceva, prima venivano scartate).
- cecchino_v4_fixtures.player_stats_fetched_at: partita gia' completata con le statistiche dei giocatori.
Solo colonne nuove, nessun dato toccato.

Revision ID: 20261205130000_v5_player_stats
Revises: 20261205110000_eccezione_retto
Create Date: 2026-12-05 13:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261205130000_v5_player_stats"
down_revision: Union[str, Sequence[str], None] = "20261205110000_eccezione_retto"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PLAYER_COLUMNS = ("shots_total", "shots_on", "fouls_committed", "fouls_drawn", "yellow", "red", "passes_key", "dribbles_success")


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    have = {c["name"] for c in insp.get_columns("cecchino_v4_player_minutes")}
    for name in PLAYER_COLUMNS:
        if name not in have:
            op.add_column("cecchino_v4_player_minutes", sa.Column(name, sa.Integer(), nullable=True))
    fixture_cols = {c["name"] for c in insp.get_columns("cecchino_v4_fixtures")}
    if "player_stats_fetched_at" not in fixture_cols:
        op.add_column("cecchino_v4_fixtures", sa.Column("player_stats_fetched_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("cecchino_v4_fixtures", "player_stats_fetched_at")
    for name in PLAYER_COLUMNS:
        op.drop_column("cecchino_v4_player_minutes", name)
