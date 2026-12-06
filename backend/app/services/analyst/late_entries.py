"""Giocate registrate a posteriori (06/12/2026, decisione di Antonio sul caso di Giovanni, Kayserispor - Bodrum).

Una giocata presa davvero sul book ma salvata nel Diario quando la gara era gia' iniziata (conto da ricaricare, gara
partita nel frattempo) non si puo' salvare dal Diario: il blocco a gara iniziata resta. Solo un amministratore la
registra a posteriori, con il motivo e la foto della ricevuta.

- Conta nella progressione: i soldi sono stati puntati, la cassa deve tornare.
- Resta fuori dal Report e dalle statistiche (come una live annullata): e' salvata quando l'esito poteva essere gia'
  noto, quindi non misura il metodo.
- CLV n.d.: la chiusura non la legge (closing_status "nd").
- Segnata ovunque «registrata a posteriori: motivo»; il dettaglio sta in tech_json["late"] (nessuna colonna nuova).
"""

from __future__ import annotations

from typing import Any

LATE_NOTE = "n.d. a posteriori"


def late_info(entry: Any) -> dict[str, Any] | None:
    tech = getattr(entry, "tech_json", None)
    if not isinstance(tech, dict):
        return None
    info = tech.get("late")
    return info if isinstance(info, dict) else None


def is_late(entry: Any) -> bool:
    return late_info(entry) is not None


def late_payload(entry: Any) -> dict[str, Any] | None:
    """entries[].late (solo aggiunta): None per le giocate normali."""
    info = late_info(entry)
    if info is None:
        return None
    return {
        "reason": info.get("reason"),
        "placed_at": info.get("placed_at"),
        "registered_at": info.get("registered_at"),
        "registered_by": info.get("registered_by"),
        "registered_by_name": info.get("registered_by_name"),
    }


def late_text(entry: Any) -> str | None:
    """«registrata a posteriori: <motivo>» per le righe delle progressioni e il Diario."""
    info = late_info(entry)
    if info is None:
        return None
    reason = str(info.get("reason") or "").strip()
    return f"registrata a posteriori: {reason}" if reason else "registrata a posteriori"


__all__ = ["LATE_NOTE", "is_late", "late_info", "late_payload", "late_text"]
