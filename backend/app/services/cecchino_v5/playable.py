"""Linee giocabili della V5 statistica (docs/v5/esami/FASE2_FORZA_DINAMICA_RISULTATO.md).

Prima la probabilita': forza dinamica delle squadre (peso alle partite recenti, corretta per l'avversaria), attese
per casa/ospite/totale, probabilita' di ogni linea tarata sugli esiti reali delle stagioni di sviluppo. Per ogni
mercato (statistica x totale/casa/ospite) si segnala la linea piu' alta in quota fra quelle con probabilita' tarata
almeno 70%. Il margine sulla quota (probabilita' x quota >= 1,03) e' solo un bollino "valore", non un filtro.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Any

from app.services.cecchino_v5.constants import (
    BOOKMAKERS,
    CALIBRATION_CONTINUOUS,
    MIN_EDGE,
    PLAYABLE_CALIBRATION,
    PLAYABLE_MIN_QUOTA,
    PLAYABLE_R,
    PLAYABLE_SIDES,
    PLAYABLE_SMOOTH,
    PLAYABLE_STATS,
    PLAYABLE_THRESHOLD,
    PROB_MIN_EDGE,
    PROB_STATS,
    STAT_SPECIALISTS,
    V53_CALIBRATION,
    V53_R,
    VALID_LINES,
    StatSpecialist,
)
from app.services.cecchino_v5.dynamic import nb_cdf
from app.services.cecchino_v5.model import History, _referee_factor, expected_counts, season_of
from app.services.cecchino_v5.v53_live import MODEL_FASE2, MODEL_V53, uses_v53
from app.services.cecchino_v5.v53_live import parts as v53_parts

SIDES = ("total", "home", "away")


def playable_key(stat: str, side: str) -> str:
    """Specialista della lista sigillata: una giocabile per mercato e partita (es. gioc_angoli_tot)."""
    return f"gioc_{PLAYABLE_STATS[stat][0]}_{PLAYABLE_SIDES[side]}"


def playable_keys() -> dict[str, tuple[str, str]]:
    return {playable_key(stat, side): (stat, side) for stat in PLAYABLE_STATS for side in SIDES}


def playable_spec(stat: str) -> StatSpecialist:
    """Specialista dal vivo per la statistica, senza gol attesi (come nell'esame) e con le dispersioni dell'esame."""
    base = next(s for s in STAT_SPECIALISTS if s.stat == stat)
    r_team, r_total = PLAYABLE_R[stat]
    return replace(base, gamma=0.0, r_team=r_team, r_total=r_total)


def _on_v53(stat: str, model: str) -> bool:
    return model == MODEL_V53 and stat in V53_R


def _bins_of(stat: str, side: str, model: str) -> dict[int, tuple[int, int]]:
    table = V53_CALIBRATION if _on_v53(stat, model) else PLAYABLE_CALIBRATION
    return table.get(stat, {}).get(side, {})


def _bin_value(bins: dict[int, tuple[int, int]], b: int) -> float:
    n, w = bins.get(b, (0, 0))
    return (w + PLAYABLE_SMOOTH * (0.05 * b + 0.025)) / (n + PLAYABLE_SMOOTH)


def calibrate_step(stat: str, side: str, p: float, model: str = MODEL_FASE2) -> float:
    """Taratura a gradini: tutta la fascia di 5 punti prende lo stesso valore."""
    return _bin_value(_bins_of(stat, side, model), min(19, max(0, int(p / 0.05))))


def calibrate_continuous(stat: str, side: str, p: float, model: str = MODEL_FASE2) -> float:
    """Taratura continua (08/12/2026): il valore della fascia vale al suo centro, fra due centri si passa in linea
    retta; sotto il primo centro e sopra l'ultimo vale la fascia estrema. Stesse tabelle, nessun parametro nuovo."""
    bins = _bins_of(stat, side, model)
    x = p / 0.05 - 0.5  # posizione rispetto ai centri delle fasce
    if x <= 0:
        return _bin_value(bins, 0)
    if x >= 19:
        return _bin_value(bins, 19)
    b = int(x)
    t = x - b
    return _bin_value(bins, b) * (1.0 - t) + _bin_value(bins, b + 1) * t


def calibrate(stat: str, side: str, p: float, model: str = MODEL_FASE2) -> float:
    """Probabilita' tarata con le fasce del modello che ha prodotto l'attesa (fase 2 oppure V5.3): continua per le
    statistiche che hanno passato il controllo, a gradini per le altre."""
    if stat in CALIBRATION_CONTINUOUS:
        return calibrate_continuous(stat, side, p, model)
    return calibrate_step(stat, side, p, model)


@dataclass
class Breakdown:
    """Da dove viene l'attesa: media del campionato, forze delle due squadre, arbitro."""

    stat: str
    league_home: float
    league_away: float
    league_matches: int
    att_home: float
    def_home: float
    n_home: int
    att_away: float
    def_away: float
    n_away: int
    referee_factor: float | None
    home: float
    away: float
    model: str = MODEL_FASE2  # quale modello ha prodotto l'attesa: decide dispersione e taratura delle linee

    @property
    def total(self) -> float:
        return self.home + self.away

    def as_dict(self) -> dict[str, Any]:
        r = lambda x: round(x, 3)  # noqa: E731
        return {
            "stat": self.stat,
            "model": self.model,
            "league": {"home": r(self.league_home), "away": r(self.league_away), "matches": self.league_matches},
            "home_team": {"attack": r(self.att_home), "defence": r(self.def_home), "matches": self.n_home},
            "away_team": {"attack": r(self.att_away), "defence": r(self.def_away), "matches": self.n_away},
            "referee_factor": r(self.referee_factor) if self.referee_factor is not None else None,
            "expected": {"home": round(self.home, 2), "away": round(self.away, 2), "total": round(self.total, 2)},
        }


def breakdown(hist: History, stat: str, *, division: str, day: date, home: str, away: str, referee: str | None) -> Breakdown | None:
    spec = playable_spec(stat)
    e = expected_counts(hist, spec, division=division, day=day, home=home, away=away, lambda_home=None, lambda_away=None, referee=referee)
    if e is None:
        return None
    idx = hist.indexes[stat]
    mh, ma, n = idx.league_means(division, season_of(day), day) or (0.0, 0.0, 0)
    dyn = hist.dynamic.get(stat)
    if dyn is not None:
        att_h, def_h, n_h = dyn.strength(home, day)
        att_a, def_a, n_a = dyn.strength(away, day)
    else:  # senza forza dinamica: la stessa attesa, senza il dettaglio delle forze
        att_h = def_h = att_a = def_a = 1.0
        n_h = n_a = 0
    ref = _referee_factor(idx, referee, day) ** spec.delta if spec.delta else None
    return Breakdown(stat, mh, ma, n, att_h, def_h, n_h, att_a, def_a, n_a, ref, e.home, e.away)


def team_breakdown(hist: History, stat: str, *, division: str, day: date, home: str, away: str, referee: str | None) -> Breakdown | None:
    """Attesa per i mercati di squadra: V5.3 per tiri in porta, angoli e cartellini (docs/v5/esami/V53_RISULTATO.md),
    fase 2 per i tiri e quando il modello V5.3 non e' agganciato allo storico. I motori dei giocatori usano `breakdown`."""
    if not uses_v53(hist, stat):
        return breakdown(hist, stat, division=division, day=day, home=home, away=away, referee=referee)
    p = v53_parts(hist, stat, division=division, day=day, home=home, away=away, referee=referee)
    if p is None:
        return None
    return Breakdown(
        stat, p.league_home, p.league_away, p.league_matches, p.att_home, p.def_home, p.n_home, p.att_away, p.def_away,
        p.n_away, p.referee_factor, p.home, p.away, MODEL_V53,
    )


def line_table(
    stat: str, side: str, mean: float, lines: list[float], model: str = MODEL_FASE2
) -> dict[tuple[float, str], tuple[float, float]]:
    """(linea, verso) -> (probabilita' del modello, probabilita' tarata), con dispersione e fasce del modello dato."""
    if _on_v53(stat, model):
        r_team, r_total = V53_R[stat]
    else:
        spec = playable_spec(stat)
        r_team, r_total = spec.r_team, spec.r_total
    r = r_total if side == "total" else r_team
    cdf = nb_cdf(mean, r, int(max(lines)))
    out: dict[tuple[float, str], tuple[float, float]] = {}
    for line in lines:
        p_over = max(0.0, min(1.0, 1.0 - cdf[int(line)]))
        for direction, p in (("over", p_over), ("under", 1.0 - p_over)):
            out[(line, direction)] = (p, calibrate(stat, side, p, model))
    return out


@dataclass
class Pick:
    stat: str
    side: str
    market_key: str
    line: float
    direction: str
    expected: float
    p_model: float
    p_cal: float
    quota: float
    bookmaker_id: int
    taken_at: datetime | None
    model: str = MODEL_FASE2

    @property
    def valore(self) -> bool:
        return self.p_cal * self.quota >= MIN_EDGE


def _quote(books: dict[int, tuple[dict[str, float], datetime]], key: str) -> tuple[float, int, datetime | None] | None:
    best: tuple[float, int, datetime | None] | None = None
    for bk in BOOKMAKERS:
        hit = books.get(bk)
        if hit is None:
            continue
        try:
            q = float(hit[0].get(key))
        except (TypeError, ValueError):
            continue
        if best is None or q > best[0]:
            best = (q, bk, hit[1])
    return best


def market_lines(books: dict[int, tuple[dict[str, float], datetime]], stat: str, side: str) -> list[float]:
    lo, hi = VALID_LINES[(stat, side)]
    out = set()
    for markets, _ in books.values():
        for key in markets:
            parts = key.split(":")
            if len(parts) == 5 and parts[0] == "STAT" and parts[1] == stat and parts[2] == side:
                try:
                    line = float(parts[4])
                except ValueError:
                    continue
                if lo <= line <= hi:
                    out.add(line)
    return sorted(out)


def picks_for_fixture(hist: History, fixture: Any, books: dict[int, tuple[dict[str, float], datetime]]) -> list[Pick]:
    """Le giocabili della partita: per ogni mercato quotato la linea piu' alta in quota con probabilita' tarata >= 70%."""
    if not fixture.home_team_history or not fixture.away_team_history or not books:
        return []
    out: list[Pick] = []
    for stat in PLAYABLE_STATS:
        b = team_breakdown(
            hist, stat, division=fixture.league_code, day=fixture.match_date, home=fixture.home_team_history,
            away=fixture.away_team_history, referee=fixture.referee,
        )
        if b is None:
            continue
        for side, mean in (("total", b.total), ("home", b.home), ("away", b.away)):
            lines = market_lines(books, stat, side)
            if not lines:
                continue
            offers: list[Pick] = []
            for (line, direction), (p, p_cal) in line_table(stat, side, mean, lines, b.model).items():
                if p_cal < PLAYABLE_THRESHOLD:
                    continue
                key = f"STAT:{stat}:{side}:{direction}:{line:.1f}"
                q = _quote(books, key)
                if q is None or q[0] < PLAYABLE_MIN_QUOTA:
                    continue
                offers.append(Pick(stat, side, key, line, direction, round(mean, 3), round(p, 4), round(p_cal, 4), q[0], q[1], q[2], b.model))
            if offers:
                out.append(max(offers, key=lambda o: (o.quota, o.p_cal)))
    return out


@dataclass
class ProbLine:
    """Linea probabile della partita, anche senza quota del book: si gioca solo da quota >= 1,05 / probabilita'."""

    stat: str
    side: str
    market_key: str
    line: float
    direction: str
    expected: float
    p_model: float
    p_cal: float
    model: str = MODEL_FASE2

    @property
    def min_quota(self) -> float:
        return round(PROB_MIN_EDGE / self.p_cal, 2)


def best_line(stat: str, side: str, mean: float, model: str = MODEL_FASE2) -> tuple[str, float, float, float] | None:
    """(verso, linea, p modello, p tarata): la linea piu' esigente con probabilita' tarata >= 70%, regola della diagnosi."""
    lo, hi = VALID_LINES[(stat, side)]
    lines = [x + 0.5 for x in range(int(lo), int(hi) + 1) if lo <= x + 0.5 <= hi]
    if not lines:
        return None
    table = line_table(stat, side, mean, lines, model)
    cands = []
    overs = [(ln, p, pc) for (ln, d), (p, pc) in table.items() if d == "over" and pc >= PLAYABLE_THRESHOLD]
    unders = [(ln, p, pc) for (ln, d), (p, pc) in table.items() if d == "under" and pc >= PLAYABLE_THRESHOLD]
    if overs:
        ln, p, pc = max(overs)
        cands.append(("over", ln, p, pc))
    if unders:
        ln, p, pc = min(unders)
        cands.append(("under", ln, p, pc))
    if not cands:
        return None
    return min(cands, key=lambda c: c[3])


def probable_lines(hist: History, fixture: Any, books: dict[int, tuple[dict[str, float], datetime]]) -> list[ProbLine]:
    """Le linee probabili che il book non quota (quelle quotate passano dalle giocabili), le piu' probabili prima."""
    if not fixture.home_team_history or not fixture.away_team_history:
        return []
    out: list[ProbLine] = []
    for stat in PROB_STATS:
        b = team_breakdown(
            hist, stat, division=fixture.league_code, day=fixture.match_date, home=fixture.home_team_history,
            away=fixture.away_team_history, referee=fixture.referee,
        )
        if b is None:
            continue
        for side, mean in (("total", b.total), ("home", b.home), ("away", b.away)):
            best = best_line(stat, side, mean, b.model)
            if best is None:
                continue
            direction, line, p, p_cal = best
            key = f"STAT:{stat}:{side}:{direction}:{line:.1f}"
            if books and _quote(books, key) is not None:
                continue
            out.append(ProbLine(stat, side, key, line, direction, round(mean, 3), round(p, 4), round(p_cal, 4), b.model))
    out.sort(key=lambda x: x.p_cal, reverse=True)
    return out
