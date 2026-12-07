"""Analista AI della V5 (08/12/2026, docs/v5/esami/ANALISTA_AI_PREREGISTRAZIONE.md).

Due tabelle nuove e vuote: cecchino_v5_analyst_reports (controlli, sintesi e fonti di una partita) e
cecchino_v5_analyst_verdicts (giudizio su una giocata sigillata della scheda). Nessun dato esistente toccato.

Revision ID: 20261208090000_v5_analyst
Revises: 20261207160000_v5_found_quotes
Create Date: 2026-12-08 09:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261208090000_v5_analyst"
down_revision: Union[str, Sequence[str], None] = "20261207160000_v5_found_quotes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REPORTS = "cecchino_v5_analyst_reports"
VERDICTS = "cecchino_v5_analyst_verdicts"


def _pk() -> sa.Column:
    return sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True)


def upgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if REPORTS not in existing:
        op.create_table(
            REPORTS,
            _pk(),
            sa.Column("fixture_id", sa.BigInteger(), nullable=False),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("checks_json", sa.JSON(), nullable=False),
            sa.Column("summary", sa.String(1000), nullable=False),
            sa.Column("sources_json", sa.JSON(), nullable=True),
            sa.Column("exposure_json", sa.JSON(), nullable=True),
            sa.Column("author", sa.String(64), nullable=False),
            sa.Column("revisions", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("fixture_id", name="uq_cecchino_v5_analyst_reports_fixture"),
        )
        op.create_index("ix_cecchino_v5_analyst_reports_day", REPORTS, ["day"])
    if VERDICTS not in existing:
        op.create_table(
            VERDICTS,
            _pk(),
            sa.Column("play_id", sa.BigInteger(), nullable=False),
            sa.Column("fixture_id", sa.BigInteger(), nullable=False),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("verdict", sa.String(16), nullable=False),
            sa.Column("reason", sa.String(16), nullable=False),
            sa.Column("note", sa.String(500), nullable=True),
            sa.Column("author", sa.String(64), nullable=False),
            sa.Column("revisions", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("play_id", name="uq_cecchino_v5_analyst_verdicts_play"),
        )
        op.create_index("ix_cecchino_v5_analyst_verdicts_fixture_id", VERDICTS, ["fixture_id"])
        op.create_index("ix_cecchino_v5_analyst_verdicts_day", VERDICTS, ["day"])


def downgrade() -> None:
    # tabelle nuove: si tolgono solo se vuote (mai cancellare dati raccolti)
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    for table in (VERDICTS, REPORTS):
        if table in existing and not bind.execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first():
            op.drop_table(table)
