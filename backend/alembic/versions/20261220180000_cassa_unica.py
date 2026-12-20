"""Cassa unica (prompt di Giovanni del 20/12/2026, risposte alle 6 domande): solo dati, nessuna colonna nuova.

- Dal 20/12/2026 anche la X PT e' a soldi veri: le progressioni Segni X PT ancora «carta» passano a «reale» (vale per
  le prossime giocate). Oggi ce n'e' una: quella di Giovanni (id 1).
- La X PT di Giovanni comprata davvero (Asante Kotoko - Port City, X PT 2,05, 4,00 EUR, giocata 191): la riga Segni e
  la giocata passano a soldi veri, con la puntata di 4,00 EUR nel Diario; il suo esito entra nella cassa unica.
  Nessun'altra giocata toccata (la 192, Union Berlin - Hoffenheim, resta com'e' finche' Giovanni non risponde).
Ogni passaggio lascia una riga nel registro delle Segni. Si puo' rifare senza danni (tocca solo righe ancora «carta»).
I cicli non si salvano: si ricalcolano dalla cassa unica (ciclo 1: 950,50 -> 190,10 / 3,80).

Revision ID: 20261220180000_cassa_unica
Revises: 20261220100000_segni_auto
Create Date: 2026-12-20 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "20261220180000_cassa_unica"
down_revision: Union[str, Sequence[str], None] = "20261220100000_segni_auto"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BOUGHT_ENTRY = 191  # Asante Kotoko - Port City, X PT 2,05, 4,00 EUR (Giovanni, 20/12/2026)
BOUGHT_USER = 1


def upgrade() -> None:
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    tables = set(sa.inspect(bind).get_table_names())
    if not {"analyst_segni_progressions", "analyst_segni_entries", "analyst_segni_log"} <= tables:
        return
    progs = bind.execute(sa.text("SELECT id, user_id FROM analyst_segni_progressions WHERE kind = 'XPT' AND mode = 'carta'")).all()
    for pid, uid in progs:
        bind.execute(sa.text("UPDATE analyst_segni_progressions SET mode = 'reale', updated_at = now() WHERE id = :pid"), {"pid": pid})
        bind.execute(
            sa.text(
                "INSERT INTO analyst_segni_log (progression_id, user_id, action, detail, at, created_at, updated_at) "
                "VALUES (:pid, NULL, 'modalita', :d, now(), now(), now())"
            ),
            {"pid": pid, "d": "Modalità carta → reale: dal 20/12/2026 la X PT è a soldi veri (cassa unica, vale dalle prossime giocate)"},
        )
    row = bind.execute(
        sa.text(
            "SELECT se.id, se.progression_id, e.home_team, e.away_team FROM analyst_segni_entries se "
            "JOIN analyst_entries e ON e.id = se.entry_id "
            "WHERE se.entry_id = :eid AND e.user_id = :uid AND e.market_key = 'DRAW_PT' AND se.mode = 'carta' AND se.removed_at IS NULL"
        ),
        {"eid": BOUGHT_ENTRY, "uid": BOUGHT_USER},
    ).first()
    if row is None:
        return
    se_id, pid, home, away = row
    bind.execute(sa.text("UPDATE analyst_segni_entries SET mode = 'reale', updated_at = now() WHERE id = :id"), {"id": se_id})
    bind.execute(
        sa.text(
            "UPDATE analyst_entries SET stake = 4.0, "
            "segni_json = CASE WHEN segni_json IS NULL THEN NULL ELSE jsonb_set(segni_json::jsonb, '{mode}', '\"reale\"')::json END, "
            "updated_at = now() WHERE id = :eid"
        ),
        {"eid": BOUGHT_ENTRY},
    )
    bind.execute(
        sa.text(
            "INSERT INTO analyst_segni_log (progression_id, user_id, action, detail, at, created_at, updated_at) "
            "VALUES (:pid, NULL, 'modalita', :d, now(), now(), now())"
        ),
        {"pid": pid, "d": f"{home} – {away}, X PT a 2,05: comprata davvero, passa a soldi veri (4,00 €) ed entra nella cassa unica"},
    )


def downgrade() -> None:
    # solo dati: non si torna indietro da soli (i soldi sono stati giocati davvero)
    pass
