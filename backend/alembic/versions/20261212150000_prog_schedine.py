"""Schedine in progressione (risposte di Giovanni del 12/12/2026): due gare del Diario in un'unica puntata.

Due colonne nuove e vuote su analyst_progression_entries: legs_json (le gambe: id della giocata e quota presa) e
combo_key (stessa coppia di giocate una volta sola, come active_key per le singole). Nessun dato esistente toccato.

Revision ID: 20261212150000_prog_schedine
Revises: 20261209120000_push_notif
Create Date: 2026-12-12 15:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261212150000_prog_schedine"
down_revision: Union[str, Sequence[str], None] = "20261209120000_push_notif"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "analyst_progression_entries"
INDEX = "uq_analyst_prog_entries_combo_key"


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    columns = {c["name"] for c in insp.get_columns(TABLE)}
    if "legs_json" not in columns:
        op.add_column(TABLE, sa.Column("legs_json", sa.JSON(), nullable=True))
    if "combo_key" not in columns:
        op.add_column(TABLE, sa.Column("combo_key", sa.String(60), nullable=True))
    if INDEX not in {i["name"] for i in insp.get_indexes(TABLE)}:
        op.create_index(INDEX, TABLE, ["combo_key"], unique=True)


def downgrade() -> None:
    # si tolgono solo se nessuna schedina e' stata salvata (mai perdere dati)
    bind = op.get_bind()
    if not bind.execute(sa.text(f"select 1 from {TABLE} where legs_json is not null limit 1")).first():
        op.drop_index(INDEX, table_name=TABLE)
        op.drop_column(TABLE, "combo_key")
        op.drop_column(TABLE, "legs_json")
