"""Cassa unica (prompt di Giovanni del 20/12/2026, risposte alle 6 domande): solo dati, nessuna colonna nuova.

- Dal 20/12/2026 anche la X PT e' a soldi veri: le progressioni Segni X PT ancora «carta» passano a «reale» (vale per
  le prossime giocate). Oggi ce n'e' una: quella di Giovanni (id 1).
- Le X PT di Giovanni comprate davvero il 20/12 passano a soldi veri (riga Segni e giocata del Diario), con la puntata
  giocata davvero nel Diario; il loro esito entra nella cassa unica:
  - 191 Asante Kotoko - Port City, X PT 2,05, 4,00 EUR;
  - 192 Union Berlin - Hoffenheim, X PT 2,62, 6,00 EUR (risposta di Giovanni del 20/12: «comprata con 6 €»).
  Nessun'altra giocata toccata.
Ogni passaggio lascia una riga nel registro delle Segni. Si puo' rifare senza danni (tocca solo righe ancora «carta»).
I cicli non si salvano: si ricalcolano dalla cassa unica (ciclo 1: 950,50 -> 190,10 / 3,80). La catena salvata al
momento dell'inserimento (chain_stake) resta com'era: e' lo storico, la catena viva si ricalcola.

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

BOUGHT_USER = 1  # Giovanni
# giocata del Diario -> (puntata giocata davvero, quota scritta nel registro)
BOUGHT = {
    191: ("4.00", "2,05", "4,00"),  # Asante Kotoko - Port City
    192: ("6.00", "2,62", "6,00"),  # Union Berlin - Hoffenheim
}

LOG_SQL = (
    "INSERT INTO analyst_segni_log (progression_id, user_id, action, detail, at, created_at, updated_at) "
    "VALUES (:pid, NULL, 'modalita', :d, now(), now(), now())"
)


def upgrade() -> None:
    if context.is_offline_mode():
        return
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    tables = set(sa.inspect(bind).get_table_names())
    if not {"analyst_segni_progressions", "analyst_segni_entries", "analyst_segni_log"} <= tables:
        return
    progs = bind.execute(sa.text("SELECT id FROM analyst_segni_progressions WHERE kind = 'XPT' AND mode = 'carta'")).all()
    for (pid,) in progs:
        bind.execute(sa.text("UPDATE analyst_segni_progressions SET mode = 'reale', updated_at = now() WHERE id = :pid"), {"pid": pid})
        bind.execute(
            sa.text(LOG_SQL),
            {"pid": pid, "d": "Modalità carta → reale: dal 20/12/2026 la X PT è a soldi veri (cassa unica, vale dalle prossime giocate)"},
        )
    for eid, (stake, quota_txt, stake_txt) in BOUGHT.items():
        row = bind.execute(
            sa.text(
                "SELECT se.id, se.progression_id, e.home_team, e.away_team FROM analyst_segni_entries se "
                "JOIN analyst_entries e ON e.id = se.entry_id "
                "WHERE se.entry_id = :eid AND e.user_id = :uid AND e.market_key = 'DRAW_PT' AND se.mode = 'carta' "
                "AND se.removed_at IS NULL"
            ),
            {"eid": eid, "uid": BOUGHT_USER},
        ).first()
        if row is None:
            continue
        se_id, pid, home, away = row
        bind.execute(
            sa.text("UPDATE analyst_segni_entries SET mode = 'reale', stake = CAST(:s AS NUMERIC), updated_at = now() WHERE id = :id"),
            {"id": se_id, "s": stake},
        )
        bind.execute(
            sa.text(
                "UPDATE analyst_entries SET stake = CAST(:s AS DOUBLE PRECISION), "
                "segni_json = CASE WHEN segni_json IS NULL THEN NULL "
                "ELSE jsonb_set(jsonb_set(segni_json::jsonb, '{mode}', '\"reale\"'), '{stake}', to_jsonb(CAST(:s AS TEXT)))::json END, "
                "updated_at = now() WHERE id = :eid"
            ),
            {"eid": eid, "s": stake},
        )
        bind.execute(
            sa.text(LOG_SQL),
            {"pid": pid, "d": f"{home} – {away}, X PT a {quota_txt}: comprata davvero, passa a soldi veri ({stake_txt} €) ed entra nella cassa unica"},
        )


def downgrade() -> None:
    # solo dati: non si torna indietro da soli (i soldi sono stati giocati davvero)
    pass
