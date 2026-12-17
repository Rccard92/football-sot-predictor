"""Progressioni Segni X e Segni X PT (prompt del 16/12/2026).

Tre tabelle nuove e vuote: analyst_segni_progressions, analyst_segni_entries, analyst_segni_log.
Nessun dato esistente toccato.

Revision ID: 20261217100000_segni_x
Revises: 20261212150000_prog_schedine
Create Date: 2026-12-17 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "20261217100000_segni_x"
down_revision: Union[str, Sequence[str], None] = "20261212150000_prog_schedine"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _stamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    # stampa SQL a secco (--sql): nessuna connessione da ispezionare, si scrive tutto
    existing = set() if context.is_offline_mode() else set(sa.inspect(op.get_bind()).get_table_names())
    if "analyst_segni_progressions" not in existing:
        op.create_table(
            "analyst_segni_progressions",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("app_users.id"), nullable=False),
            sa.Column("kind", sa.String(4), nullable=False),
            sa.Column("initial_bank", sa.Numeric(14, 2), nullable=False),
            sa.Column("mode", sa.String(8), nullable=False),
            sa.Column("exposure_pct", sa.Numeric(5, 2), nullable=False),
            sa.Column("manual_pause", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("resumed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("opened_by", sa.BigInteger(), nullable=True),
            *_stamps(),
            sa.UniqueConstraint("user_id", "kind", name="uq_analyst_segni_user_kind"),
        )
        op.create_index("ix_analyst_segni_progressions_user_id", "analyst_segni_progressions", ["user_id"])
    if "analyst_segni_entries" not in existing:
        op.create_table(
            "analyst_segni_entries",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("progression_id", sa.BigInteger(), sa.ForeignKey("analyst_segni_progressions.id"), nullable=False),
            sa.Column("entry_id", sa.BigInteger(), sa.ForeignKey("analyst_entries.id"), nullable=False),
            sa.Column("active_key", sa.BigInteger(), nullable=True),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("kickoff", sa.DateTime(timezone=True), nullable=True),
            sa.Column("quota", sa.Numeric(8, 3), nullable=False),
            sa.Column("bookmaker", sa.String(40), nullable=True),
            sa.Column("mode", sa.String(8), nullable=False),
            sa.Column("stake", sa.Numeric(14, 2), nullable=False),
            sa.Column("chain_stake", sa.Numeric(14, 2), nullable=False),
            sa.Column("cycle_no", sa.Integer(), nullable=False),
            sa.Column("cycle_base", sa.Numeric(14, 2), nullable=False),
            sa.Column("bank_at_insert", sa.Numeric(14, 2), nullable=False),
            sa.Column("is_exception", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("exception_reason", sa.Text(), nullable=True),
            sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("added_by", sa.BigInteger(), nullable=True),
            sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("removed_by", sa.BigInteger(), nullable=True),
            sa.Column("remove_reason", sa.Text(), nullable=True),
            sa.Column("outcome", sa.String(12), nullable=True),
            sa.Column("profit", sa.Numeric(14, 2), nullable=True),
            sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
            *_stamps(),
            sa.UniqueConstraint("active_key", name="uq_analyst_segni_entries_active_key"),
        )
        op.create_index("ix_analyst_segni_entries_progression_id", "analyst_segni_entries", ["progression_id"])
        op.create_index("ix_analyst_segni_entries_entry_id", "analyst_segni_entries", ["entry_id"])
        op.create_index("ix_analyst_segni_entries_day", "analyst_segni_entries", ["day"])
    if "analyst_segni_log" not in existing:
        op.create_table(
            "analyst_segni_log",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("progression_id", sa.BigInteger(), nullable=True),
            sa.Column("user_id", sa.BigInteger(), nullable=True),
            sa.Column("action", sa.String(24), nullable=False),
            sa.Column("detail", sa.Text(), nullable=False),
            sa.Column("at", sa.DateTime(timezone=True), nullable=False),
            *_stamps(),
        )
        op.create_index("ix_analyst_segni_log_progression_id", "analyst_segni_log", ["progression_id"])
        op.create_index("ix_analyst_segni_log_at", "analyst_segni_log", ["at"])
    _seed_day_limit()


def _seed_day_limit() -> None:
    """Risposta 5 di Giovanni (17/12/2026): tetto di 5 giocate al giorno per Cristian. Solo se l'impostazione non
    esiste ancora (l'amministratore la cambia dalla pagina Progressioni)."""
    if context.is_offline_mode():
        return  # stampa SQL a secco: il seme richiede di leggere il database
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if not {"analyst_settings", "app_users"} <= tables:
        return
    if bind.execute(sa.text("SELECT 1 FROM analyst_settings WHERE key = 'progression_day_limits'")).first():
        return
    uid = bind.execute(
        sa.text("SELECT id FROM app_users WHERE lower(first_name) = 'cristian' AND lower(last_name) = 'siriano' ORDER BY id LIMIT 1")
    ).scalar()
    if uid is None:
        return
    bind.execute(
        sa.text("INSERT INTO analyst_settings (key, value_json) VALUES ('progression_day_limits', CAST(:v AS JSON))"),
        {"v": '{"%d": 5}' % int(uid)},
    )


def downgrade() -> None:
    # tabelle nuove: si possono togliere solo se vuote (mai perdere giocate)
    bind = op.get_bind()
    for table in ("analyst_segni_log", "analyst_segni_entries", "analyst_segni_progressions"):
        if bind.execute(sa.text(f"SELECT COUNT(*) FROM {table}")).scalar():
            raise RuntimeError(f"{table} contiene dati: downgrade rifiutato")
    op.drop_table("analyst_segni_log")
    op.drop_table("analyst_segni_entries")
    op.drop_table("analyst_segni_progressions")
