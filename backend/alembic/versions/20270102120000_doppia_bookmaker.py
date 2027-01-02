"""Doppie visibili (Giovanni, 01/01/2027): il bookmaker dove si gioca la doppia. Solo una colonna in piu', vuota.

Revision ID: 20270102120000_doppia_bookmaker
Revises: 20261230120000_word_unico_30dic
Create Date: 2027-01-02 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "20270102120000_doppia_bookmaker"
down_revision: Union[str, Sequence[str], None] = "20261230120000_word_unico_30dic"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "analyst_progression_entries"


def _has_column() -> bool:
    return any(c["name"] == "bookmaker" for c in sa.inspect(op.get_bind()).get_columns(TABLE))


def upgrade() -> None:
    if context.is_offline_mode() or not _has_column():
        op.add_column(TABLE, sa.Column("bookmaker", sa.String(40), nullable=True))


def downgrade() -> None:
    op.drop_column(TABLE, "bookmaker")
