"""Diario analisi, blocco A del 03/12/2026: punti ufficiali della classifica e giocate sulla carta escluse.

- analyst_league_zones.points_json: punti ufficiali per squadra (penalita' = ufficiali - 3V - N);
- analyst_paper_plays.excluded_reason: la giocata sulla carta resta, ma non conta (errore dei dati);
- Mansfield Town - Stockport County (League One, 01/12/2026) registrata come ipotesi 2 per un falso fine campionato
  (calendario fermo prima della pausa): esclusa, decisione di Giovanni del 03/12/2026. Nessuna riga si cancella.

Revision ID: 20261203100000_diario_blocco_a
Revises: 20261126100000_diario_24nov
Create Date: 2026-12-03 10:00:00.000000

"""

from datetime import date
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261203100000_diario_blocco_a"
down_revision: Union[str, Sequence[str], None] = "20261126100000_diario_24nov"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

EXCLUDED = "errore dei dati: falso fine campionato (calendario fermo prima della pausa), decisione del 03/12/2026"


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    zones = {c["name"] for c in insp.get_columns("analyst_league_zones")}
    if "points_json" not in zones:
        op.add_column("analyst_league_zones", sa.Column("points_json", sa.JSON(), nullable=True))
    paper = {c["name"] for c in insp.get_columns("analyst_paper_plays")}
    if "excluded_reason" not in paper:
        op.add_column("analyst_paper_plays", sa.Column("excluded_reason", sa.String(200), nullable=True))
    op.get_bind().execute(
        sa.text(
            "UPDATE analyst_paper_plays SET excluded_reason = :why "
            "WHERE kind = 'ipotesi_2' AND home_team = 'Mansfield Town' AND away_team = 'Stockport County' "
            "AND match_date = :day AND excluded_reason IS NULL"
        ),
        {"why": EXCLUDED, "day": date(2026, 12, 1)},
    )


def downgrade() -> None:
    # niente si cancella (regola del progetto)
    pass
