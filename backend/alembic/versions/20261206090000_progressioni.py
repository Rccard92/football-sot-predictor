"""Progressioni del Diario analisi (Prompt P di Giovanni, 05/12/2026).

Quattro tabelle nuove: analyst_progressions, analyst_progression_entries, analyst_progression_months,
analyst_progression_log. Solo create_table e create_index: nessuna tabella esistente toccata, le vecchie
progressioni (analyst_cycles) restano com'erano.

Revision ID: 20261206090000_progressioni
Revises: 20261205190000_v4_player_odds
Create Date: 2026-12-06 09:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261206090000_progressioni"
down_revision: Union[str, Sequence[str], None] = "20261205190000_v4_player_odds"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

EUR = sa.Numeric(14, 2)
EXACT = sa.Numeric(16, 6)
PCT = sa.Numeric(5, 2)


def _ts() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "analyst_progressions" not in tables:
        op.create_table(
            "analyst_progressions",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("app_users.id"), nullable=False),
            sa.Column("open_key", sa.BigInteger(), nullable=True, unique=True),
            sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("opened_by", sa.BigInteger(), sa.ForeignKey("app_users.id"), nullable=True),
            sa.Column("initial_bank", EUR, nullable=False),
            sa.Column("pct", PCT, nullable=False),
            sa.Column("pct_next", PCT, nullable=True),
            sa.Column("pct_next_requested_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("pct_next_requested_by", sa.BigInteger(), nullable=True),
            sa.Column("pct_next_approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("pct_next_approved_by", sa.BigInteger(), nullable=True),
            sa.Column("status", sa.String(12), nullable=False),
            sa.Column("month", sa.Date(), nullable=False),
            sa.Column("month_start_bank", EUR, nullable=False),
            sa.Column("hwm", EUR, nullable=False),
            sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("rebuilt_from", sa.Date(), nullable=True),
            *_ts(),
        )
        op.create_index("ix_analyst_progressions_user_id", "analyst_progressions", ["user_id"])
    if "analyst_progression_entries" not in tables:
        op.create_table(
            "analyst_progression_entries",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("progression_id", sa.BigInteger(), sa.ForeignKey("analyst_progressions.id"), nullable=False),
            sa.Column("entry_id", sa.BigInteger(), sa.ForeignKey("analyst_entries.id"), nullable=False),
            sa.Column("active_key", sa.BigInteger(), nullable=True, unique=True),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("kickoff", sa.DateTime(timezone=True), nullable=True),
            sa.Column("quota", sa.Numeric(8, 3), nullable=False),
            sa.Column("pct", PCT, nullable=False),
            sa.Column("bank_morning", EUR, nullable=False),
            sa.Column("stake", EXACT, nullable=False),
            sa.Column("is_exception", sa.Boolean(), nullable=False),
            sa.Column("exception_reason", sa.Text(), nullable=True),
            sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("added_by", sa.BigInteger(), nullable=True),
            sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("removed_by", sa.BigInteger(), nullable=True),
            sa.Column("remove_reason", sa.Text(), nullable=True),
            sa.Column("outcome", sa.String(12), nullable=True),
            sa.Column("profit", EXACT, nullable=True),
            sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
            *_ts(),
        )
        op.create_index("ix_analyst_progression_entries_progression_id", "analyst_progression_entries", ["progression_id"])
        op.create_index("ix_analyst_progression_entries_entry_id", "analyst_progression_entries", ["entry_id"])
        op.create_index("ix_analyst_progression_entries_day", "analyst_progression_entries", ["day"])
    if "analyst_progression_months" not in tables:
        op.create_table(
            "analyst_progression_months",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("progression_id", sa.BigInteger(), sa.ForeignKey("analyst_progressions.id"), nullable=False),
            sa.Column("month", sa.Date(), nullable=False),
            sa.Column("pct", PCT, nullable=False),
            sa.Column("start_bank", EUR, nullable=False),
            sa.Column("end_bank", EUR, nullable=False),
            sa.Column("hwm_before", EUR, nullable=False),
            sa.Column("distributable", EUR, nullable=False),
            sa.Column("admin_share", EUR, nullable=False),
            sa.Column("reinvest", EUR, nullable=False),
            sa.Column("analyst_share", EUR, nullable=False),
            sa.Column("next_bank", EUR, nullable=False),
            sa.Column("hwm_after", EUR, nullable=False),
            sa.Column("to_recover", EUR, nullable=False),
            sa.Column("max_drawdown_pct", sa.Numeric(6, 1), nullable=True),
            sa.Column("plays", sa.Integer(), nullable=False),
            sa.Column("won", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(16), nullable=False),
            sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("approved_by", sa.BigInteger(), nullable=True),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            *_ts(),
            sa.UniqueConstraint("progression_id", "month", name="uq_analyst_prog_months_prog_month"),
        )
        op.create_index("ix_analyst_progression_months_progression_id", "analyst_progression_months", ["progression_id"])
    if "analyst_progression_log" not in tables:
        op.create_table(
            "analyst_progression_log",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("progression_id", sa.BigInteger(), nullable=True),
            sa.Column("user_id", sa.BigInteger(), nullable=True),
            sa.Column("action", sa.String(24), nullable=False),
            sa.Column("detail", sa.Text(), nullable=False),
            sa.Column("at", sa.DateTime(timezone=True), nullable=False),
            *_ts(),
        )
        op.create_index("ix_analyst_progression_log_progression_id", "analyst_progression_log", ["progression_id"])
        op.create_index("ix_analyst_progression_log_at", "analyst_progression_log", ["at"])


def downgrade() -> None:
    # le progressioni sono storico di cassa: non si cancellano tornando indietro
    pass
