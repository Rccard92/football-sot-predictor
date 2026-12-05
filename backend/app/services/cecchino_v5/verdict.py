"""Verdetto della V5 per una partita (scheda di Cecchino Today, 05/12/2026): cosa giocare, in poche righe.

- Consigliate: le giocabili delle statistiche ammesse dalla regola del verdetto (VERDICT_STATS), ordinate per
  probabilita' tarata, al massimo VERDICT_MAX. Se non ce n'e' nessuna, il verdetto lo dice.
- Combo: 2-4 giocabili della stessa partita con la quota (prodotto delle singole) piu' alta fra quelle con
  probabilita' congiunta >= COMBO_MIN_P. La probabilita' congiunta tiene conto dei legami misurati fra tiri in porta
  e angoli di casa e ospite (docs/combo/COMBO_V1_RISULTATO.md); tiri totali e tiri in porta non stanno nella stessa
  combo (troppo legati, legame non misurato); i cartellini sono trattati come indipendenti.
Tutto in prova: la misura e' nella lista sigillata (giocabili e combo_gioc).
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.stats import norm

from app.services.cecchino_v4.selection.labels import market_label
from app.services.cecchino_v5.constants import (
    BOOKMAKER_BET365_ID,
    COMBO_GIOC_MAX_LEGS,
    COMBO_GIOC_MIN_P,
    COMBO_GIOC_STATS,
    MIN_EDGE,
    PROB_MAX,
    VERDICT_MAX,
    VERDICT_STATS,
)

# ordine delle variabili latenti: tiri in porta casa/ospite, angoli casa/ospite (legami dell'esame combo)
_LATENT = ("sh", "sa", "ch", "ca")
_CORR = np.array(
    [
        [1.0, -0.025, 0.193, -0.086],
        [-0.025, 1.0, -0.067, 0.198],
        [0.193, -0.067, 1.0, -0.193],
        [-0.086, 0.198, -0.193, 1.0],
    ]
)
N_SIMS = 20000


@dataclass(frozen=True)
class VLeg:
    stat: str
    side: str
    direction: str
    line: float
    market_key: str
    label: str
    p: float  # probabilita' tarata
    quota: float
    bookmaker: str | None
    valore: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "stat": self.stat,
            "side": self.side,
            "direction": self.direction,
            "line": self.line,
            "market_key": self.market_key,
            "label": self.label,
            "probability": round(self.p, 4),
            "quota": self.quota,
            "bookmaker": self.bookmaker,
            "valore": self.valore,
        }


def legs_from_picks(picks: list[Any], home: str, away: str) -> list[VLeg]:
    """Giocabili della partita (playable.Pick) come gambe del verdetto, con l'etichetta italiana del mercato."""
    return [
        VLeg(
            p.stat, p.side, p.direction, p.line, p.market_key, market_label(p.market_key, home, away), p.p_cal, p.quota,
            "Bet365" if p.bookmaker_id == BOOKMAKER_BET365_ID else "Betfair", p.valore,
        )
        for p in picks
    ]


def _loading(leg: VLeg) -> np.ndarray | None:
    """Combinazione delle variabili latenti per la gamba (None = indipendente, es. cartellini)."""
    family = {"sot": "s", "shots": "s", "corners": "c"}.get(leg.stat)
    if family is None:
        return None
    v = np.zeros(len(_LATENT))
    for side in (("home", "away") if leg.side == "total" else (leg.side,)):
        v[_LATENT.index(family + ("h" if side == "home" else "a"))] = 1.0
    return v * (1.0 if leg.direction == "over" else -1.0)


def leg_correlation(legs: list[VLeg]) -> np.ndarray:
    n = len(legs)
    c = np.eye(n)
    loads = [_loading(leg) for leg in legs]
    for i in range(n):
        for j in range(i + 1, n):
            a, b = loads[i], loads[j]
            if a is None or b is None:
                continue
            r = float(a @ _CORR @ b / math.sqrt((a @ _CORR @ a) * (b @ _CORR @ b)))
            c[i, j] = c[j, i] = r
    return c


def simulate_hits(legs: list[VLeg], *, n: int = N_SIMS, seed: int = 7) -> np.ndarray:
    """Matrice (simulazioni x gambe) delle vittorie, copula gaussiana: ogni gamba vince quando la sua variabile
    latente supera la soglia che le da' la sua probabilita' tarata."""
    rng = np.random.default_rng(seed)
    z = rng.multivariate_normal(np.zeros(len(legs)), leg_correlation(legs), size=n, method="eigh")
    thresholds = np.array([norm.ppf(1.0 - min(max(leg.p, 1e-6), 1 - 1e-6)) for leg in legs])
    return z > thresholds


def joint_probability(legs: list[VLeg], *, n: int = N_SIMS, seed: int = 7) -> float:
    if not legs:
        return 0.0
    if len(legs) == 1:
        return legs[0].p
    return float(np.mean(np.all(simulate_hits(legs, n=n, seed=seed), axis=1)))


def _compatible(legs: tuple[VLeg, ...]) -> bool:
    """Una gamba per mercato; totale e lato della stessa statistica no; tiri e tiri in porta no."""
    stats = {leg.stat for leg in legs}
    if "shots" in stats and "sot" in stats:
        return False
    for stat in stats:
        sides = [leg.side for leg in legs if leg.stat == stat]
        if len(sides) != len(set(sides)) or ("total" in sides and len(sides) > 1):
            return False
    return True


def best_combo(legs: list[VLeg]) -> dict[str, Any] | None:
    pool = [leg for leg in legs if leg.stat in COMBO_GIOC_STATS]
    if len(pool) < 2:
        return None
    hits = simulate_hits(pool)  # una sola simulazione per tutte le combo della partita
    best: tuple[float, float, tuple[VLeg, ...]] | None = None
    for k in range(2, COMBO_GIOC_MAX_LEGS + 1):
        for idx in itertools.combinations(range(len(pool)), k):
            combo = tuple(pool[i] for i in idx)
            if not _compatible(combo):
                continue
            p = float(np.mean(np.all(hits[:, list(idx)], axis=1)))
            if p < COMBO_GIOC_MIN_P:
                continue
            q = math.prod(leg.quota for leg in combo)
            if best is None or (q, p) > (best[0], best[1]):
                best = (q, p, combo)
    if best is None:
        return None
    q, p, combo = best
    labels = [leg.label for leg in combo]
    return {
        "scenario": "giocabili",
        "scenario_label": "Combo giocabili",
        "label": " + ".join(labels),
        "legs": [{"key": leg.market_key, **leg.as_dict()} for leg in combo],
        "leg_quotes": [leg.quota for leg in combo],
        "min_quota": round(1.05 / p, 2),
        "probability": round(p, 4),
        "probability_independent": round(math.prod(leg.p for leg in combo), 4),
        "quota": round(q, 2),
        "fair_quota": round(1.0 / p, 2),
        "valore": p * q >= MIN_EDGE,
    }


def probable_block(lines: list[Any], home: str, away: str) -> list[dict[str, Any]]:
    """Linee probabili senza quota del book (playable.ProbLine), le piu' probabili, al massimo PROB_MAX."""
    return [
        {
            "stat": x.stat,
            "side": x.side,
            "direction": x.direction,
            "line": x.line,
            "market_key": x.market_key,
            "label": market_label(x.market_key, home, away),
            "probability": x.p_cal,
            "expected": x.expected,
            "min_quota": x.min_quota,
        }
        for x in lines[:PROB_MAX]
    ]


def verdict(legs: list[VLeg], *, has_odds: bool, probable: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    probable = probable or []
    advised = []
    for leg in legs:
        rule = VERDICT_STATS.get(leg.stat)
        if rule == "tutte" or (rule == "valore" and leg.valore):
            advised.append(leg)
    advised.sort(key=lambda leg: (leg.p, leg.quota), reverse=True)
    if advised:
        reason = None
    elif probable:
        reason = "Nessuna linea quotata da Bet365 o Betfair passa la regola: sotto le linee probabili da cercare sul tuo bookmaker."
    elif not has_odds:
        reason = "Quote del book non ancora disponibili per questa partita."
    else:
        reason = "Nessuna linea abbastanza probabile alla quota di oggi."
    return {
        "advised": [leg.as_dict() for leg in advised[:VERDICT_MAX]],
        "reason": reason,
        "probable": probable,
        "combo": best_combo(legs),
        "rules": {"stats": VERDICT_STATS, "combo_min_p": COMBO_GIOC_MIN_P, "combo_stats": sorted(COMBO_GIOC_STATS)},
    }
