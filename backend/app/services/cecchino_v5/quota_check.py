"""Controllo della quota trovata (11/12/2026, richiesta dell'utente).

Quando l'utente scrive la quota che ha trovato su Bet365, la pagina gli dice subito se conviene: sotto la quota minima
no; sopra si'; molto sopra si accende una spia, perche' una quota cosi' alta vuol dire che Bet365 vede la partita in
modo molto diverso dal Cecchino (assenze, formazioni, notizie). In quel caso la pagina propone anche la linea piu'
sicura della stessa giocata (per un «piu' di» la linea sotto, per un «meno di» quella sopra): probabilita' piu' alta,
quota piu' bassa, scelta dell'utente. Il verdetto si calcola nella pagina (frontend/src/lib/v5QuotaVerdict.ts); qui si
prepara solo la linea piu' sicura. Solo informazione: non cambia la giocata sigillata ne' la sua prova.
"""

from __future__ import annotations

from typing import Any

from app.services.cecchino_v5.constants import COLPI_PREFIXES, CONS_EDGE, V53_FROM

# Spia «quota molto alta»: la probabilita' che la quota fa pensare (1 / quota) e' sotto la stima del Cecchino di
# almeno 15 punti. Esempio: stima 64%, quota 2,25 (44%) -> spia; stima 70%, quota 1,60 (62%) -> conviene.
ALARM_GAP = 0.15


def _fmt(line: float) -> str:
    return f"{line:.1f}".replace(".", ",")


def safer_line(play: Any) -> dict[str, Any] | None:
    """Linea piu' sicura di una giocata di squadra sigillata (STAT:<stat>:<lato>:<over|under>:<linea>), con la stima
    dello stesso modello che ha fatto la giocata. None per le giocate dei giocatori e se manca l'attesa."""
    from app.services.cecchino_v5.playable import line_table
    from app.services.cecchino_v5.v53_live import MODEL_FASE2, MODEL_V53

    parts = (getattr(play, "market_key", None) or "").split(":")
    expected = getattr(play, "expected", None)
    if len(parts) != 5 or parts[0] != "STAT" or expected is None:
        return None
    _, stat, side, direction, raw = parts
    try:
        line = float(raw)
    except ValueError:
        return None
    new = line - 1.0 if direction == "over" else line + 1.0 if direction == "under" else None
    if new is None or new < 0.5:
        return None
    legs = play.legs_json if isinstance(getattr(play, "legs_json", None), dict) else {}
    colpo = str(getattr(play, "specialist", "") or "").startswith(COLPI_PREFIXES)
    day = getattr(play, "day", None)
    # singole e multiple usano la stima grezza del modello dal vivo; la scheda quella tarata del suo modello
    model = (MODEL_V53 if day is None or day >= V53_FROM else MODEL_FASE2) if colpo else (legs.get("model") or MODEL_FASE2)
    try:
        p_model, p_cal = line_table(stat, side, float(expected), [new], model)[(new, direction)]
    except Exception:  # noqa: BLE001 - senza linea piu' sicura la giocata resta com'e'
        return None
    p = p_model if colpo else p_cal
    if p <= 0:
        return None
    label = str(getattr(play, "label", None) or legs.get("pick_label") or "")
    old_txt = f"{direction} {_fmt(line)}"
    return {
        "market_key": f"STAT:{stat}:{side}:{direction}:{new:.1f}",
        "label": label.replace(old_txt, f"{direction} {_fmt(new)}", 1) if old_txt in label else None,
        "line": new,
        "direction": direction,
        "probability": round(p, 4),
        "min_quota": round(CONS_EDGE / p, 2),
    }


def safe_safer_line(play: Any) -> dict[str, Any] | None:
    try:
        return safer_line(play)
    except Exception:  # noqa: BLE001 - un errore qui non deve rovinare la card
        return None
