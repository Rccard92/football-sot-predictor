"""Tetto di giocate al giorno per analista (risposta 5 di Giovanni del 17/12/2026).

- Conta le giocate con soldi veri messe in progressione: progressione del 05/12 (singole e schedine, una schedina vale
  1) piu' le Segni in modalita' «reale». Le Segni sulla carta (X PT alla partenza) non contano. Il Diario resta libero.
- Si conta per giorno della partita (ora italiana; la schedina nel giorno della sua prima gara). Le righe tolte prima
  del via non contano.
- Il tetto lo imposta l'amministratore per ogni analista (5 per Cristian, nessuno per gli altri). Oltre il tetto la
  giocata entra solo come eccezione, con il motivo scritto.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystSetting
from app.models.analyst_progression import AnalystProgression, AnalystProgressionEntry
from app.models.analyst_segni import AnalystSegniEntry, AnalystSegniProgression

SETTINGS_KEY = "progression_day_limits"
MODE_REAL = "reale"
REASON_MIN = 5


def load(db: Session) -> dict[int, int]:
    """{id analista: giocate massime al giorno}. Nessuna voce = nessun tetto."""
    row = db.get(AnalystSetting, SETTINGS_KEY)
    out: dict[int, int] = {}
    for k, v in ((row.value_json if row else None) or {}).items():
        try:
            n = int(v)
            if n > 0:
                out[int(k)] = n
        except (TypeError, ValueError):
            continue
    return out


def limit_for(db: Session, user_id: int) -> int | None:
    return load(db).get(int(user_id))


def save(db: Session, user_id: int, limit: Any, by: int | None) -> int | None:
    """Imposta (o toglie, con vuoto/0) il tetto di un analista. Restituisce il tetto nuovo; il registro lo scrive chi chiama."""
    try:
        n = int(limit) if limit not in (None, "") else 0
    except (TypeError, ValueError):
        raise ValueError("Tetto non valido: un numero intero (vuoto = nessun tetto)") from None
    if n < 0 or n > 50:
        raise ValueError("Tetto non valido: da 1 a 50 (vuoto = nessun tetto)")
    current = {str(k): v for k, v in load(db).items()}
    if n:
        current[str(int(user_id))] = n
    else:
        current.pop(str(int(user_id)), None)
    row = db.get(AnalystSetting, SETTINGS_KEY)
    if row is None:
        db.add(AnalystSetting(key=SETTINGS_KEY, value_json=current, updated_by=by))
    else:
        row.value_json = current
        row.updated_by = by
    return n or None


def count_real(db: Session, user_id: int, day: date) -> int:
    """Giocate con soldi veri dell'analista in progressione nel giorno della partita."""
    old = db.execute(
        select(func.count(AnalystProgressionEntry.id))
        .join(AnalystProgression, AnalystProgression.id == AnalystProgressionEntry.progression_id)
        .where(
            AnalystProgression.user_id == user_id,
            AnalystProgressionEntry.removed_at.is_(None),
            AnalystProgressionEntry.day == day,
        )
    ).scalar() or 0
    segni = db.execute(
        select(func.count(AnalystSegniEntry.id))
        .join(AnalystSegniProgression, AnalystSegniProgression.id == AnalystSegniEntry.progression_id)
        .where(
            AnalystSegniProgression.user_id == user_id,
            AnalystSegniEntry.removed_at.is_(None),
            AnalystSegniEntry.mode == MODE_REAL,
            AnalystSegniEntry.day == day,
        )
    ).scalar() or 0
    return int(old) + int(segni)


def check(db: Session, user_id: int, day: date, reason: str | None, *, counts: bool = True) -> dict[str, Any]:
    """Il controllo del riquadro di conferma. counts=False: la giocata non conta (Segni sulla carta).
    Oltre il tetto: non passa senza motivo; con il motivo (almeno 5 caratteri) passa come eccezione.
    overridable = il riquadro mostra il campo del motivo."""
    limit = limit_for(db, user_id)
    n = count_real(db, user_id, day) if limit is not None and counts else 0
    why = (reason or "").strip()
    base = {"key": "day_count", "overridable": False, "exception": None}
    if limit is None or not counts:
        return {**base, "label": "Nessun tetto di giocate al giorno" if limit is None else "Sulla carta: non conta nel tetto del giorno", "ok": True, "reason": None}
    if n < limit:
        return {**base, "label": f"Giocate con soldi veri del giorno: {n + 1} su {limit}", "ok": True, "reason": None}
    if len(why) >= REASON_MIN:
        return {
            **base,
            "overridable": True,
            "label": f"Oltre il tetto del giorno ({n + 1}ª su {limit}): eccezione con motivo",
            "ok": True,
            "reason": None,
            "exception": f"Oltre il tetto di {limit} giocate del giorno: {why}",
        }
    return {
        **base,
        "overridable": True,
        "label": f"Giocate con soldi veri del giorno: già {n} su {limit}",
        "ok": False,
        "reason": f"Tetto di {limit} giocate al giorno raggiunto: entra solo come eccezione, scrivi il motivo",
    }
