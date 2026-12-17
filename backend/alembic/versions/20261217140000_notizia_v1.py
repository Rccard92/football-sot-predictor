"""Notizia dell'ultima ora (Parte B del prompt unico del 16/12/2026).

- analyst_entries.news_json, colonna nuova e vuota: risposta alla domanda unica, proposta del tool, riassunto della
  ricerca «Cerca notizie», versione «notizia v1». answers_json (le tre domande di prima) resta com'e'.
- analyst_news_searches, tabella nuova e vuota: una riga per clic su «Cerca notizie».
Nessun dato esistente toccato.

Revision ID: 20261217140000_notizia_v1
Revises: 20261217100000_segni_x
Create Date: 2026-12-17 14:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "20261217140000_notizia_v1"
down_revision: Union[str, Sequence[str], None] = "20261217100000_segni_x"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    offline = context.is_offline_mode()
    insp = None if offline else sa.inspect(op.get_bind())
    if offline or "news_json" not in {c["name"] for c in insp.get_columns("analyst_entries")}:
        op.add_column("analyst_entries", sa.Column("news_json", sa.JSON(), nullable=True))
    if offline or "analyst_news_searches" not in set(insp.get_table_names()):
        op.create_table(
            "analyst_news_searches",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("user_id", sa.BigInteger(), nullable=False),
            sa.Column("today_fixture_id", sa.BigInteger(), nullable=False),
            sa.Column("market_key", sa.String(length=32), nullable=True),
            sa.Column("at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("summary_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["app_users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_analyst_news_searches_user_id", "analyst_news_searches", ["user_id"])
        op.create_index("ix_analyst_news_searches_today_fixture_id", "analyst_news_searches", ["today_fixture_id"])


def downgrade() -> None:
    op.drop_index("ix_analyst_news_searches_today_fixture_id", table_name="analyst_news_searches")
    op.drop_index("ix_analyst_news_searches_user_id", table_name="analyst_news_searches")
    op.drop_table("analyst_news_searches")
    op.drop_column("analyst_entries", "news_json")
