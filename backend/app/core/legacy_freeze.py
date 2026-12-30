"""Congelamento del 05/12/2026: un solo interruttore per i moduli che non servono al Diario analisi e alla V5.

Restano accesi: scansione di Cecchino Today con pannello KPI, collegamento dati, registro live V3 e Balance V5
(li legge il Diario), aggiornamento risultati, formazioni pre-partita, i giri del Diario e i cron V4 (portano
partite, quote e previsioni gol alla V5). I dati gia' salvati restano tutti.
Dal 30/12/2026 (Word unico di Giovanni, punto 1) sono riaccesi anche i Segnali KPI con la copia v3/v3.1.

CECCHINO_LEGACY_MODULES_ENABLED=true riaccende tutto senza toccare il codice.
"""

from __future__ import annotations

from app.core.config import get_settings


def legacy_modules_enabled() -> bool:
    return bool(get_settings().cecchino_legacy_modules_enabled)
