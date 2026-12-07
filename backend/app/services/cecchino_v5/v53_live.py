"""V5.3 dal vivo (docs/v5/esami/V53_RISULTATO.md): tiri in porta, angoli e cartellini dei mercati di squadra.

Lo storico di oggi (dal 2023, forza dinamica della fase 2) resta com'e' e continua a servire tiri, motori dei
giocatori, specialisti in osservazione e combo. Accanto si carica un secondo storico, lo stesso dell'esame (dal 2021/22,
con gli arbitri delle partite V4 e i falli), su cui gira il modello V5.3 con gli scalini, le dispersioni e la taratura
dell'esame. Se il modello V5.3 non si carica, quei tre mercati tornano al modello di prima (attesa e taratura della
fase 2, coerenti fra loro) e l'errore finisce nel rapporto della lista.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.orm import Session

from app.services.cecchino_v5.constants import HISTORY_DYNAMIC, HISTORY_WITH_V4, V53_LIVE, V53_SINCE, V53_STEPS
from app.services.cecchino_v5.model import History, load_history
from app.services.cecchino_v5.v53 import Config, V53Model

logger = logging.getLogger(__name__)

MODEL_V53 = "v5.3"
MODEL_FASE2 = "fase2"
CONFIGS: dict[str, Config] = {
    stat: Config(step=step, theta=theta, ref_delta=ref_delta, ref_shrink=ref_shrink)
    for stat, (step, theta, ref_delta, ref_shrink) in V53_LIVE.items()
}


def build_v53(hist: History) -> V53Model:
    """Modello V5.3 pronto per il vivo su uno storico gia' caricato (dal 2021/22, arbitri V4 compresi)."""
    model = V53Model(hist, fixed_steps=V53_STEPS)
    model.freeze(CONFIGS)
    return model


def attach(db: Session, hist: History) -> History:
    """Aggancia a `hist` il modello V5.3; se non si carica resta None con l'errore in `v53_error`."""
    if not CONFIGS:
        return hist
    try:
        hist.v53 = build_v53(load_history(db, since=V53_SINCE, with_v4=HISTORY_WITH_V4, referees_from_v4=True))
        hist.v53_error = None
    except Exception as exc:  # noqa: BLE001 - senza V5.3 i tre mercati tornano al modello di prima
        logger.exception("V5.3 non caricata")
        hist.v53 = None
        hist.v53_error = f"{exc.__class__.__name__}: {exc}"[:300]
    return hist


def load_live_history(db: Session) -> History:
    """Lo storico della V5 dal vivo: quello di oggi piu' il modello V5.3 agganciato."""
    return attach(db, load_history(db, with_v4=HISTORY_WITH_V4, dynamic=HISTORY_DYNAMIC))


def parts(hist: Any, stat: str, *, division: str, day: Any, home: str, away: str, referee: str | None) -> Any | None:
    """I pezzi dell'attesa V5.3 della partita; None se la statistica non e' sulla V5.3 o il modello manca."""
    model = getattr(hist, "v53", None)
    cfg = CONFIGS.get(stat)
    if model is None or cfg is None:
        return None
    return model.parts(cfg, stat, division=division, day=day, home=home, away=away, referee=referee)


def uses_v53(hist: Any, stat: str) -> bool:
    return stat in CONFIGS and getattr(hist, "v53", None) is not None
