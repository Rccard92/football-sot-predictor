"""Tetto di giocate al giorno per analista (risposta 5 di Giovanni del 17/12/2026).

- Conta le giocate con soldi veri messe in progressione: progressione del 05/12 (singole e schedine, una schedina vale
  1) piu' le Segni in modalita' «reale». Le Segni sulla carta (X PT alla partenza) non contano. Il Diario resta libero.
- Si conta per giorno della partita (ora italiana; la schedina nel giorno della sua prima gara). Le righe tolte prima
  del via non contano.
- Il tetto lo imposta l'amministratore per ogni analista (5 per Cristian, 3 per Giovanni).
- Dal 30/12/2026 (risposta 1 di Giovanni) e' un consiglio e non un blocco: dalla giocata che raggiunge il tetto compare
  un avviso giallo, poi si salva normalmente e nessun motivo e' obbligatorio.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystSetting
from app.models.analyst_progression import AnalystProgression, AnalystProgressionEntry
from app.models.analyst_segni import AnalystSegniEntry, AnalystSegniProgression

SETTINGS_KEY = "progression_day_limits"
MODE_REAL = "reale"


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
            or_(AnalystProgressionEntry.mode.is_(None), AnalystProgressionEntry.mode == MODE_REAL),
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


def check(db: Session, user_id: int, day: date, reason: str | None = None, *, counts: bool = True) -> dict[str, Any]:
    """La riga del riquadro di conferma: passa sempre. counts=False: la giocata non conta (in prova o sulla carta).
    warning = testo dell'avviso giallo, dalla giocata che raggiunge il tetto in poi."""
    limit = limit_for(db, user_id)
    base = {"key": "day_count", "ok": True, "reason": None, "overridable": False, "exception": None, "warning": None}
    if limit is None or not counts:
        return {**base, "label": "Nessun limite consigliato di giocate al giorno" if limit is None else "In prova: non conta nelle giocate del giorno"}
    n = count_real(db, user_id, day) + 1
    out = {**base, "label": f"Giocate con soldi veri del giorno: {n} (consigliate al massimo {limit})"}
    if n == limit:
        out["warning"] = f"È la {n}ª giocata del giorno: il consiglio è di fermarsi qui"
    elif n > limit:
        out["warning"] = f"È la {n}ª giocata del giorno: il consiglio è di non superare {limit}"
    return out
