"""Diario analisi, correttivi del 04/12/2026 (prompt 11): revisione delle eccezioni dopo la gara.

- analyst_entry_reviews.held: «Il motivo ha retto?» (si | no | in_parte), solo per le giocate salvate come eccezione;
- analyst_entry_reviews.held_note: nota libera sulla tenuta del motivo.
Solo due colonne nuove, vuote per le revisioni gia' scritte.

Revision ID: 20261205110000_eccezione_retto
Revises: 20261205100000_diario_calendario
Create Date: 2026-12-05 11:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261205110000_eccezione_retto"
down_revision: Union[str, Sequence[str], None] = "20261205100000_diario_calendario"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    have = {c["name"] for c in insp.get_columns("analyst_entry_reviews")}
    if "held" not in have:
        op.add_column("analyst_entry_reviews", sa.Column("held", sa.String(length=8), nullable=True))
    if "held_note" not in have:
        op.add_column("analyst_entry_reviews", sa.Column("held_note", sa.Text(), nullable=True))


def downgrade() -> None:
    # le revisioni non si cancellano: niente da togliere
    pass
