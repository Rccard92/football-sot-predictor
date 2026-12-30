"""Word unico di Giovanni del 30/12/2026: solo aggiunte, nessun dato esistente toccato.

- analyst_paper_banks: cassa di prova delle Segni, una per analista (punto 8);
- analyst_capital_moves: Registro del capitale, una riga per analista, cassa e mese (punto 10);
- analyst_segni_progressions.paper_spans: periodi in prova;
- analyst_progression_entries.mode / paper_reason: doppia sulla carta (punto 9). NULL = reale;
- analyst_entries.tool_version / advice_json: versione e consigli al salvataggio (punti 7 e 12);
- analyst_entry_changes.reason: motivo della rettifica.

Revision ID: 20261230120000_word_unico_30dic
Revises: 20261220180000_cassa_unica
Create Date: 2026-12-30 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "20261230120000_word_unico_30dic"
down_revision: Union[str, Sequence[str], None] = "20261220180000_cassa_unica"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
_EUR = sa.Numeric(12, 2)
COLUMNS = (
    ("analyst_segni_progressions", "paper_spans", sa.JSON()),
    ("analyst_progression_entries", "mode", sa.String(8)),
    ("analyst_progression_entries", "paper_reason", sa.String(120)),
    ("analyst_entries", "tool_version", sa.String(24)),
    ("analyst_entries", "advice_json", sa.JSON()),
    ("analyst_entry_changes", "reason", sa.Text()),
)


def _stamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    offline = context.is_offline_mode()
    insp = None if offline else sa.inspect(op.get_bind())
    tables = set() if insp is None else set(insp.get_table_names())
    if "analyst_paper_banks" not in tables:
        op.create_table(
            "analyst_paper_banks",
            sa.Column("id", _PK, primary_key=True, autoincrement=True),
            sa.Column("user_id", _PK, sa.ForeignKey("app_users.id"), nullable=False, unique=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("start_bank", _EUR, nullable=False),
            sa.Column("month", sa.Date(), nullable=False),
            sa.Column("month_start_bank", _EUR, nullable=False),
            *_stamps(),
        )
    if "analyst_capital_moves" not in tables:
        op.create_table(
            "analyst_capital_moves",
            sa.Column("id", _PK, primary_key=True, autoincrement=True),
            sa.Column("user_id", _PK, sa.ForeignKey("app_users.id"), nullable=False),
            sa.Column("kind", sa.String(8), nullable=False),
            sa.Column("month", sa.Date(), nullable=False),
            sa.Column("start_bank", _EUR, nullable=False),
            sa.Column("result", _EUR, nullable=False),
            sa.Column("end_bank", _EUR, nullable=False),
            sa.Column("choice", sa.String(12), nullable=False),
            sa.Column("deposit", _EUR, nullable=False),
            sa.Column("withdrawal", _EUR, nullable=False),
            sa.Column("new_bank", _EUR, nullable=False),
            sa.Column("recovered", _EUR, nullable=False),
            sa.Column("admin_share", _EUR, nullable=False),
            sa.Column("analyst_share", _EUR, nullable=False),
            sa.Column("reserve_share", _EUR, nullable=False),
            sa.Column("decided_by", _PK, nullable=True),
            sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("approved_by", _PK, nullable=True),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            *_stamps(),
            sa.UniqueConstraint("user_id", "kind", "month", name="uq_analyst_capital_user_kind_month"),
        )
        op.create_index("ix_analyst_capital_moves_user_id", "analyst_capital_moves", ["user_id"])
    for table, name, kind in COLUMNS:
        have = set() if insp is None else {c["name"] for c in insp.get_columns(table)}
        if name not in have:
            op.add_column(table, sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    for table, name, _kind in reversed(COLUMNS):
        op.drop_column(table, name)
    op.drop_table("analyst_capital_moves")
    op.drop_table("analyst_paper_banks")
