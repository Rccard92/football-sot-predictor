"""Forza dinamica delle squadre per statistica (V5 fase 2, docs/v5/esami/FASE2_FORZA_DINAMICA_PREREGISTRAZIONE.md).

Dopo ogni partita la squadra aggiorna due somme pesate, attacco e difesa:
- rapporto della partita = fatto / media del lato del campionato, oppure (con `adjust`) corretto per la forza
  dell'avversaria prima della partita (8 tiri in porta contro una difesa forte valgono di piu' che contro una debole);
- le partite precedenti si scontano: ogni H partite di distanza il peso si dimezza;
- forza = (somma pesata dei rapporti + k) / (somma dei pesi + k), cioe' ristretta verso 1 quando ci sono pochi dati.
Nessuna quota entra qui.
"""

from __future__ import annotations

import math
from bisect import bisect_left
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from app.services.cecchino_v5.model import HistMatch, StatIndex

RATIO_CAP = 5.0  # un rapporto estremo (es. 9 angoli contro una media di 1,5) non deve dominare


@dataclass(frozen=True)
class DynParams:
    half_life: float  # partite dopo le quali il peso si dimezza
    k: float  # restringimento verso 1
    adjust: bool  # rapporto corretto per la forza dell'avversaria

    @property
    def key(self) -> str:
        return f"H{self.half_life:g}_k{self.k:g}_{'adj' if self.adjust else 'raw'}"


@dataclass
class DynamicIndex:
    params: DynParams
    days: dict[str, list[date]] = field(default_factory=dict)
    # dopo ogni partita: (somma pesata attacco, somma pesata difesa, somma dei pesi, partite)
    states: dict[str, list[tuple[float, float, float, int]]] = field(default_factory=dict)

    def _before(self, team: str, day: date) -> tuple[float, float, float, int]:
        days = self.days.get(team)
        if not days:
            return 0.0, 0.0, 0.0, 0
        pos = bisect_left(days, day)
        return self.states[team][pos - 1] if pos > 0 else (0.0, 0.0, 0.0, 0)

    def strength(self, team: str, day: date) -> tuple[float, float, int]:
        """(attacco, difesa, partite) con le sole partite prima di `day`."""
        ra, rd, s, n = self._before(team, day)
        k = self.params.k
        return (ra + k) / (s + k), (rd + k) / (s + k), n

    def push(self, team: str, day: date, r_att: float, r_def: float) -> None:
        decay = 0.5 ** (1.0 / self.params.half_life) if math.isfinite(self.params.half_life) else 1.0
        states = self.states.setdefault(team, [])
        ra, rd, s, n = states[-1] if states else (0.0, 0.0, 0.0, 0)
        states.append((ra * decay + min(r_att, RATIO_CAP), rd * decay + min(r_def, RATIO_CAP), s * decay + 1.0, n + 1))
        self.days.setdefault(team, []).append(day)


def build_dynamic(matches: list[HistMatch], base: StatIndex, stat: str, params: DynParams) -> DynamicIndex:
    """Passa le partite in ordine di giorno; le medie di campionato vengono dall'indice di base (giorno prima)."""
    idx = DynamicIndex(params)
    for m in sorted(matches, key=lambda x: x.day):
        v = m.values.get(stat)
        if v is None:
            continue
        means = base.league_means(m.division, m.season, m.day)
        if means is None or means[0] <= 0 or means[1] <= 0:
            continue
        mh, ma, _ = means
        if params.adjust:
            att_h, def_h, _ = idx.strength(m.home, m.day)
            att_a, def_a, _ = idx.strength(m.away, m.day)
            r_att_h, r_def_h = v[0] / (mh * def_a), v[1] / (ma * att_a)
            r_att_a, r_def_a = v[1] / (ma * def_h), v[0] / (mh * att_h)
        else:
            r_att_h, r_def_h = v[0] / mh, v[1] / ma
            r_att_a, r_def_a = v[1] / ma, v[0] / mh
        idx.push(m.home, m.day, r_att_h, r_def_h)
        idx.push(m.away, m.day, r_att_a, r_def_a)
    return idx


def nb_cdf(mean: float, r: float, kmax: int) -> list[float]:
    """P(X <= x) per x = 0..kmax, X binomiale negativa di media `mean` e dispersione `r`."""
    if mean <= 0:
        return [1.0] * (kmax + 1)
    log_p = r * math.log(r / (r + mean))
    log_q = math.log(mean / (r + mean))
    out = [math.exp(log_p)]
    for x in range(1, kmax + 1):
        log_p += math.log((x - 1 + r) / x) + log_q
        out.append(min(1.0, out[-1] + math.exp(log_p)))
    return out
