"""Verdetto della forma (correzioni di Giovanni del 06/12/2026, punto 9): sostituisce nell'elenco a sinistra il
badge FACILE / MEDIO / DURO. E' una lente di lettura, non un segnale di gioco: non blocca nulla e non e' mai rosso.

Sulle 5 gare della riga (results[]), punti V=3, N=1, P=0, livello dell'avversaria quello che il tool usa gia'
(results[].level, soglia +/-0,3 punti a partita alla data):
- up / even / down = punti presi contro avversarie piu' forti (strong), alla pari (even), piu' deboli (weak);
  la somma e' punti /15;
- dr = gol fatti - subiti; nf = gare contro avversarie strong o even.

I 5 verdetti, vale il primo che si verifica, in quest'ordine:
1. CALENDARIO TOSTO   punti <= 6 e nf >= 3 e dr >= 0
2. CRUDA VERITA'      punti <= 5
3. PUNTI VERI         punti >= 6 e 3 x (up + even) >= 2 x punti e dr >= 0
4. SPECCHIO ALLODOLE  punti >= 6 e 3 x down >= 2 x punti
5. PUNTI MISTI        punti >= 6, altri casi
Meno di 5 gare o un livello mancante: «n.d.».
"""

from __future__ import annotations

from typing import Any

GAMES = 5
POINTS = {"V": 3, "N": 1, "P": 0}
LABELS = {
    "calendario_tosto": "CALENDARIO TOSTO",
    "cruda_verita": "CRUDA VERITÀ",
    "punti_veri": "PUNTI VERI",
    "specchio_allodole": "SPECCHIO ALLODOLE",
    "punti_misti": "PUNTI MISTI",
    "nd": "n.d.",
}


def _goals(score: str | None) -> tuple[int, int] | None:
    try:
        gf, ga = str(score).split("-")
        return int(gf), int(ga)
    except (TypeError, ValueError):
        return None


def form_verdict(results: list[dict[str, Any]]) -> dict[str, Any]:
    """{code, label, up, even, down, dr, nf, points} dalle gare della riga (dal punto di vista della squadra)."""
    nd = {"code": "nd", "label": LABELS["nd"], "up": None, "even": None, "down": None, "dr": None, "nf": None, "points": None}
    rows = list(results or [])
    if len(rows) < GAMES:
        return nd
    rows = rows[-GAMES:]
    up = even = down = dr = nf = 0
    for r in rows:
        level, outcome, goals = r.get("level"), r.get("ft_outcome"), _goals(r.get("ft"))
        if level not in ("strong", "even", "weak") or outcome not in POINTS or goals is None:
            return nd
        pts = POINTS[outcome]
        if level == "strong":
            up += pts
        elif level == "even":
            even += pts
        else:
            down += pts
        nf += 1 if level in ("strong", "even") else 0
        dr += goals[0] - goals[1]
    points = up + even + down
    if points <= 6 and nf >= 3 and dr >= 0:
        code = "calendario_tosto"
    elif points <= 5:
        code = "cruda_verita"
    elif 3 * (up + even) >= 2 * points and dr >= 0:
        code = "punti_veri"
    elif 3 * down >= 2 * points:
        code = "specchio_allodole"
    else:
        code = "punti_misti"
    return {"code": code, "label": LABELS[code], "up": up, "even": even, "down": down, "dr": dr, "nf": nf, "points": points}


__all__ = ["LABELS", "form_verdict"]
