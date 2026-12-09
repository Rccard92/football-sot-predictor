"""Notifiche push delle progressioni (09/12/2026).

Tre tabelle nuove e vuote: push_subscriptions (dispositivi iscritti), push_prefs (cosa vuole ricevere ognuno),
push_events (avvisi gia' preparati, per non mandarli due volte). Nessun dato esistente toccato.

Revision ID: 20261209120000_push_notif
Revises: 20261208200000_prog_stake_quota
Create Date: 2026-12-09 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261209120000_push_notif"
down_revision: Union[str, Sequence[str], None] = "20261208200000_prog_stake_quota"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "push_subscriptions" not in existing:
        op.create_table(
            "push_subscriptions",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("owner_key", sa.String(40), nullable=False),
            sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("app_users.id"), nullable=True),
            sa.Column("endpoint_hash", sa.String(64), nullable=False),
            sa.Column("endpoint", sa.Text(), nullable=False),
            sa.Column("p256dh", sa.String(200), nullable=False),
            sa.Column("auth", sa.String(64), nullable=False),
            sa.Column("user_agent", sa.String(300), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_ok_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("fail_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("endpoint_hash", name="uq_push_subscriptions_endpoint_hash"),
        )
        op.create_index("ix_push_subscriptions_owner_key", "push_subscriptions", ["owner_key"])
    if "push_prefs" not in existing:
        op.create_table(
            "push_prefs",
            sa.Column("owner_key", sa.String(40), primary_key=True),
            sa.Column("prefs_json", sa.JSON(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
    if "push_events" not in existing:
        op.create_table(
            "push_events",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("event_key", sa.String(80), nullable=False),
            sa.Column("kind", sa.String(16), nullable=False),
            sa.Column("analyst_user_id", sa.BigInteger(), nullable=True),
            sa.Column("title", sa.String(160), nullable=False),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("url", sa.String(200), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("sent", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("failed", sa.Integer(), nullable=False, server_default="0"),
            sa.UniqueConstraint("event_key", name="uq_push_events_event_key"),
        )
        op.create_index("ix_push_events_analyst_user_id", "push_events", ["analyst_user_id"])
        op.create_index("ix_push_events_created_at", "push_events", ["created_at"])


def downgrade() -> None:
    # tabelle nuove: in discesa si tolgono solo se vuote (mai perdere dati)
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    for table in ("push_events", "push_prefs", "push_subscriptions"):
        if table in existing and not bind.execute(sa.text(f"select 1 from {table} limit 1")).first():
            op.drop_table(table)
