"""Segnalazioni «non c'è su Bet365» delle giocate della V5 (08/12/2026, app/services/cecchino_v5/bet365_markets.py).

Tabella nuova e vuota cecchino_v5_market_reports: l'utente, quando va a giocare e su Bet365 quel mercato non c'e' per
quel campionato, lo segnala dalla scheda della partita. Una riga per giocata e utente; annullare non cancella la riga.
Nessun dato esistente toccato.

Revision ID: 20261208180000_v5_market_reports
Revises: 20261208090000_v5_analyst
Create Date: 2026-12-08 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261208180000_v5_market_reports"
down_revision: Union[str, Sequence[str], None] = "20261208090000_v5_analyst"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "cecchino_v5_market_reports"


def upgrade() -> None:
    if TABLE in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        TABLE,
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("play_id", sa.BigInteger(), nullable=False),
        sa.Column("fixture_id", sa.BigInteger(), nullable=False),
        sa.Column("league_code", sa.String(8), nullable=False),
        sa.Column("market", sa.String(24), nullable=False),
        sa.Column("market_key", sa.String(80), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("user_key", sa.String(32), nullable=False),
        sa.Column("user_label", sa.String(80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("play_id", "user_key", name="uq_cecchino_v5_market_reports_play_user"),
    )
    op.create_index("ix_cecchino_v5_market_reports_play_id", TABLE, ["play_id"])


def downgrade() -> None:
    # tabella nuova: si toglie solo se vuota (mai cancellare dati raccolti)
    bind = op.get_bind()
    if TABLE in sa.inspect(bind).get_table_names() and not bind.execute(sa.text(f"SELECT 1 FROM {TABLE} LIMIT 1")).first():
        op.drop_index("ix_cecchino_v5_market_reports_play_id", table_name=TABLE)
        op.drop_table(TABLE)
