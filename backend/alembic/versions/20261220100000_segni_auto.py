"""Progressioni Segni automatiche (Giovanni e amministratore, 20/12/2026).

- analyst_entries.segni_json, colonna nuova e vuota: dove e' finita una giocata X o X PT al salvataggio
  (progressione Segni, oppure sulla carta con il motivo). Le giocate gia' salvate restano com'erano (None).
Nessun dato esistente toccato.

Revision ID: 20261220100000_segni_auto
Revises: 20261219120000_v5_lettura
Create Date: 2026-12-20 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "20261220100000_segni_auto"
down_revision: Union[str, Sequence[str], None] = "20261219120000_v5_lettura"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    offline = context.is_offline_mode()
    cols = set() if offline else {c["name"] for c in sa.inspect(op.get_bind()).get_columns("analyst_entries")}
    if offline or "segni_json" not in cols:
        op.add_column("analyst_entries", sa.Column("segni_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("analyst_entries", "segni_json")
