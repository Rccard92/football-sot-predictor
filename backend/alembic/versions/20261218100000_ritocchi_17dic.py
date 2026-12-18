"""Ritocchi del Diario del 17/12/2026 (versione 2 del 18/12).

- analyst_entries.storico_json e data_check_json, colonne nuove e vuote: storico del segno al salvataggio e «dati da
  verificare» con i motivi. Le giocate gia' salvate restano com'erano (None).
- analyst_sign_daily, tabella nuova e vuota: archivio della tabella del Diario per giorno, segno, fascia di scarto e
  fascia di quota (storico della scheda e Tabella B del Report). Si riempie la notte dai dati gia' salvati.
Nessun dato esistente toccato.

Revision ID: 20261218100000_ritocchi_17dic
Revises: 20261217140000_notizia_v1
Create Date: 2026-12-18 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "20261218100000_ritocchi_17dic"
down_revision: Union[str, Sequence[str], None] = "20261217140000_notizia_v1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    offline = context.is_offline_mode()
    insp = None if offline else sa.inspect(op.get_bind())
    cols = set() if offline else {c["name"] for c in insp.get_columns("analyst_entries")}
    for name in ("storico_json", "data_check_json"):
        if offline or name not in cols:
            op.add_column("analyst_entries", sa.Column(name, sa.JSON(), nullable=True))
    if offline or "analyst_sign_daily" not in set(insp.get_table_names()):
        op.create_table(
            "analyst_sign_daily",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("market_key", sa.String(length=16), nullable=False),
            sa.Column("scarto_band", sa.String(length=8), nullable=False),
            sa.Column("quota_band", sa.String(length=8), nullable=False),
            sa.Column("n", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("won", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("profit_sum", sa.Float(), nullable=False, server_default="0"),
            sa.Column("profit_sq", sa.Float(), nullable=False, server_default="0"),
            sa.Column("clv_n", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("clv_sum", sa.Float(), nullable=False, server_default="0"),
            sa.Column("exp_sum", sa.Float(), nullable=False, server_default="0"),
            sa.Column("exp_won", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("day", "market_key", "scarto_band", "quota_band", name="uq_analyst_sign_daily_cell"),
        )
        op.create_index("ix_analyst_sign_daily_day", "analyst_sign_daily", ["day"])


def downgrade() -> None:
    op.drop_index("ix_analyst_sign_daily_day", table_name="analyst_sign_daily")
    op.drop_table("analyst_sign_daily")
    op.drop_column("analyst_entries", "data_check_json")
    op.drop_column("analyst_entries", "storico_json")
