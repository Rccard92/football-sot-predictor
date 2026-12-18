"""Squadre riserva (seconde squadre dei club), decisione di AbbaPadre del 05/12/2026 (Diario, prompt L).

Le gare con una squadra riserva escono dal Diario, dal Bet Builder e dal V5; in Cecchino Today restano visibili con
l'etichetta «squadra riserva» ma non entrano in nessun conteggio. Restano nelle classifiche, nella forma delle
avversarie e nell'archivio (sono gare vere del campionato).

Il fornitore non ha un campo «squadra riserva»: si riconoscono dal nome, come scritto da Giovanni: «II», « B»,
«(Am)», «U19/U21/U23», «Jong ...». Il controllo sul club padre (nome senza il suffisso) non regge: il fornitore scrive
«Atlético Madrid II» ma «Atletico Madrid», «Basel II» ma «FC Basel 1893». Le squadre vere con quei nomi stanno in
NOT_RESERVE (Willem II); Boca Juniors e Junior non hanno i suffissi e restano comunque.
"""

from __future__ import annotations

import re
import unicodedata

# suffissi maiuscoli esatti: « II», « III» (terze squadre, Real Madrid III) e « B» (mai «b» minuscola)
_SUFFIX_EXACT = re.compile(r"\s(?:II|III|B)$")
_SUFFIX_ANY = re.compile(r"(?:\s\((?:am|amateure)\)|\sU-?(?:19|20|21|23)|\sreserves?|\sres\.)$", re.IGNORECASE)
_PREFIX = re.compile(r"^jong\s", re.IGNORECASE)

# squadre vere che finiscono come una riserva (controllate a mano: 05/12/2026)
NOT_RESERVE = frozenset({"willem ii"})
# 19/12/2026 (CF): riserve con un nome proprio, senza suffisso. Il fornitore oggi scrive «FC Liefering» (Salisburgo);
# Bilbao Athletic, Castilla, Fabril e Young Violets li scrive «Athletic Club II», «Real Madrid II», «Deportivo La Coruña II»
# e «Austria Vienna (Am)», gia' riconosciute. «Athletic Club» del Brasile non e' una riserva.
RESERVE_NAMES = frozenset({"bilbao athletic", "real madrid castilla", "deportivo fabril", "fc liefering", "young violets"})

RESERVE_LABEL = "squadra riserva"


def _norm(name: str | None) -> str:
    value = unicodedata.normalize("NFC", str(name or "")).strip()
    return " ".join(value.split())


def is_reserve_team(name: str | None) -> bool:
    n = _norm(name)
    if not n or n.casefold() in NOT_RESERVE:
        return False
    if n.casefold() in RESERVE_NAMES:
        return True
    return bool(_SUFFIX_EXACT.search(n) or _SUFFIX_ANY.search(n) or _PREFIX.search(n))


def reserve_in(home: str | None, away: str | None) -> str | None:
    """Il nome della squadra riserva della gara (la prima), None se non ce ne sono."""
    for name in (home, away):
        if is_reserve_team(name):
            return _norm(name)
    return None


__all__ = ["NOT_RESERVE", "RESERVE_LABEL", "RESERVE_NAMES", "is_reserve_team", "reserve_in"]
