"""V5.3 (docs/v5/esami/V53_PREREGISTRAZIONE.md): arbitro storico, scalino di serie, attese incrociate.

Tre componenti sopra il modello dal vivo (forza dinamica della fase 2), ognuna spegnibile:
- A, arbitro (cartellini): tabella per paese + iniziale + cognome senza accenti, costruita anche con gli arbitri delle
  partite V4 (il Lab li ha solo nei campionati inglesi);
- B, scalino di serie: la squadra promossa, retrocessa o nuova nello storico parte da una forza corretta per il cambio
  di serie, stimata sui dati;
- C, attese incrociate: la forza di una statistica e' la media geometrica pesata con quella di una statistica
  d'appoggio (tiri in porta e angoli con i tiri, cartellini con i falli).
Con la configurazione vuota l'attesa e' identica a quella dal vivo. Nessuna quota entra qui.
"""

from __future__ import annotations

import math
import re
import unicodedata
from bisect import bisect_left
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from app.services.cecchino_v5.constants import DYNAMIC_PARAMS, LEAGUE_MIN_MATCHES, STAT_SPECIALIST_BY_KEY
from app.services.cecchino_v5.dynamic import RATIO_CAP, DynParams, build_dynamic
from app.services.cecchino_v5.model import History, HistMatch, StatIndex, _build_index, _referee_factor, season_of

AUX: dict[str, str] = {"sot": "shots", "corners": "shots", "cards": "fouls"}
FOULS = "fouls"
KIND_UP, KIND_DOWN, KIND_NEW, KIND_SAME = "promossa", "retrocessa", "nuova", "stessa"
KINDS = (KIND_UP, KIND_DOWN, KIND_NEW)
STEP_NONE, STEP_FULL, STEP_HALF = "nessuno", "pieno", "meta"
RETAIN: dict[str, float] = {STEP_FULL: 1.0, STEP_HALF: 0.5}
STEP_MATCHES = 10  # partite di inizio stagione su cui si stima lo scalino
STEP_MIN_N = 100  # partite-squadra minime per stimarlo
STEP_CLAMP = (0.6, 1.6)
ZERO_BASED = frozenset({"E", "SC"})  # paesi in cui la prima serie ha codice 0 (E0, E1, ...)
LIVE_REF_DELTA = STAT_SPECIALIST_BY_KEY["cartellini"].delta

Step = tuple[float, float]  # (attacco, difesa)
State = tuple[float, float, float, int, float, float]  # somme pesate attacco e difesa, pesi, partite, punti di restringimento
NEUTRAL: State = (0.0, 0.0, 0.0, 0, 1.0, 1.0)


def tier(division: str) -> tuple[str, int]:
    """"I2" -> ("I", 2); "E0" -> ("E", 1): paese e livello della serie."""
    m = re.fullmatch(r"([A-Za-z]+)(\d+)", division or "")
    if not m:
        return str(division), 1
    country, n = m.group(1).upper(), int(m.group(2))
    return country, n + 1 if country in ZERO_BASED else n


def classify_entries(matches: list[HistMatch]) -> dict[tuple[str, int], str]:
    """(squadra, stagione) -> promossa / retrocessa / nuova, guardando dove giocava la stagione prima."""
    first_season: dict[str, int] = {}
    by_team: dict[str, dict[int, str]] = {}
    for m in sorted(matches, key=lambda x: x.day):
        first_season[m.division] = min(first_season.get(m.division, m.season), m.season)
        for team in (m.home, m.away):
            by_team.setdefault(team, {}).setdefault(m.season, m.division)
    out: dict[tuple[str, int], str] = {}
    for team, seasons in by_team.items():
        for season, division in seasons.items():
            prev = seasons.get(season - 1)
            if prev is None:
                if season > first_season[division]:
                    out[(team, season)] = KIND_NEW
            elif prev != division:
                (c0, l0), (c1, l1) = tier(prev), tier(division)
                if c0 == c1 and l0 != l1:
                    out[(team, season)] = KIND_UP if l1 < l0 else KIND_DOWN
    return out


@dataclass
class StepIndex:
    """Forza dinamica con il punto di restringimento per squadra (1 di norma, lo scalino dopo un cambio di serie)."""

    params: DynParams
    days: dict[str, list[date]] = field(default_factory=dict)
    states: dict[str, list[State]] = field(default_factory=dict)

    def _last(self, team: str) -> State:
        states = self.states.get(team)
        return states[-1] if states else NEUTRAL

    def _before(self, team: str, day: date) -> State:
        days = self.days.get(team)
        if not days:
            return NEUTRAL
        pos = bisect_left(days, day)
        return self.states[team][pos - 1] if pos > 0 else NEUTRAL

    def strength(self, team: str, day: date) -> tuple[float, float, int]:
        ra, rd, s, n, pa, pd = self._before(team, day)
        k = self.params.k
        return (ra + k * pa) / (s + k), (rd + k * pd) / (s + k), n

    def push(self, team: str, day: date, r_att: float, r_def: float) -> None:
        decay = 0.5 ** (1.0 / self.params.half_life) if math.isfinite(self.params.half_life) else 1.0
        ra, rd, s, n, pa, pd = self._last(team)
        self.states.setdefault(team, []).append(
            (ra * decay + min(r_att, RATIO_CAP), rd * decay + min(r_def, RATIO_CAP), s * decay + 1.0, n + 1, pa, pd)
        )
        self.days.setdefault(team, []).append(day)

    def enter(self, team: str, day: date, kind: str, step: Step = (1.0, 1.0), retain: float = 1.0) -> None:
        """Prima della prima partita di una stagione (`day`): applica lo scalino o riavvicina a 1 il punto di restringimento."""
        ra, rd, s, n, pa, pd = self._last(team)
        k = self.params.k
        if kind == KIND_NEW:
            new: State = (0.0, 0.0, 0.0, n, step[0], step[1])
        elif kind in (KIND_UP, KIND_DOWN):
            att = (ra + k * pa) / (s + k) * step[0]
            dfn = (rd + k * pd) / (s + k) * step[1]
            w = s * retain
            new = (att * w, dfn * w, w, n, att, dfn)
        else:  # stessa serie: il punto di restringimento torna a meta' strada verso 1
            if pa == 1.0 and pd == 1.0:
                return
            new = (ra, rd, s, n, 1.0 + (pa - 1.0) / 2.0, 1.0 + (pd - 1.0) / 2.0)
        days = self.days.setdefault(team, [])
        at = day - timedelta(days=1)
        days.append(max(days[-1], at) if days else at)
        self.states.setdefault(team, []).append(new)


def _ratios(m: HistMatch, v: tuple[float, float], mh: float, ma: float, idx: Any, adjust: bool) -> tuple[float, float, float, float]:
    if adjust:
        att_h, def_h, _ = idx.strength(m.home, m.day)
        att_a, def_a, _ = idx.strength(m.away, m.day)
        return v[0] / (mh * def_a), v[1] / (ma * att_a), v[1] / (ma * def_h), v[0] / (mh * att_h)
    return v[0] / mh, v[1] / ma, v[1] / ma, v[0] / mh


def build_step_index(
    matches: list[HistMatch], base: StatIndex, stat: str, params: DynParams,
    entries: dict[tuple[str, int], str], steps: dict[str, Step], retain: float,
) -> StepIndex:
    """Come build_dynamic, con lo scalino applicato alla prima partita della stagione di chi cambia serie."""
    idx = StepIndex(params)
    seen: dict[str, int] = {}
    for m in sorted(matches, key=lambda x: x.day):
        v = m.values.get(stat)
        if v is None:
            continue
        means = base.league_means(m.division, m.season, m.day)
        if means is None or means[0] <= 0 or means[1] <= 0:
            continue
        for team in (m.home, m.away):
            if seen.get(team) == m.season:
                continue
            kind = entries.get((team, m.season))
            if kind in steps:
                idx.enter(team, m.day, kind, steps[kind], retain)
            elif team in seen:
                idx.enter(team, m.day, KIND_SAME)
            seen[team] = m.season
        r_att_h, r_def_h, r_att_a, r_def_a = _ratios(m, v, means[0], means[1], idx, params.adjust)
        idx.push(m.home, m.day, r_att_h, r_def_h)
        idx.push(m.away, m.day, r_att_a, r_def_a)
    return idx


def estimate_steps(
    matches: list[HistMatch], base: StatIndex, plain: Any, stat: str,
    entries: dict[tuple[str, int], str], seasons: tuple[int, ...] | None,
) -> dict[str, Step]:
    """Scalino per tipo di entrata: rapporti reali nelle prime partite / forza stimata prima della prima partita."""
    acc: dict[str, list[float]] = {k: [0.0, 0.0, 0.0, 0.0, 0.0] for k in KINDS}
    count: dict[tuple[str, int], int] = {}
    start: dict[tuple[str, int], tuple[float, float]] = {}
    for m in sorted(matches, key=lambda x: x.day):
        v = m.values.get(stat)
        if v is None or (seasons is not None and m.season not in seasons):
            continue
        means = base.league_means(m.division, m.season, m.day)
        if means is None or means[0] <= 0 or means[1] <= 0:
            continue
        mh, ma, _ = means
        for team, r_att, r_def in ((m.home, v[0] / mh, v[1] / ma), (m.away, v[1] / ma, v[0] / mh)):
            key = (team, m.season)
            kind = entries.get(key)
            done = count.get(key, 0)
            if kind is None or done >= STEP_MATCHES:
                continue
            if key not in start:
                start[key] = (1.0, 1.0) if kind == KIND_NEW else plain.strength(team, m.day)[:2]
            count[key] = done + 1
            a = acc[kind]
            a[0] += min(r_att, RATIO_CAP)
            a[1] += start[key][0]
            a[2] += min(r_def, RATIO_CAP)
            a[3] += start[key][1]
            a[4] += 1
    out: dict[str, Step] = {}
    lo, hi = STEP_CLAMP
    for kind, (ra, a0, rd, d0, n) in acc.items():
        if n >= STEP_MIN_N and a0 > 0 and d0 > 0:
            out[kind] = (round(min(hi, max(lo, ra / a0)), 4), round(min(hi, max(lo, rd / d0)), 4))
    return out


def referee_key(division: str, name: str | None) -> str | None:
    """("I1", "Kevin Bonacina, Italy") e ("I1", "K. Bonacina") -> "I:k bonacina"."""
    if not name:
        return None
    base = unicodedata.normalize("NFKD", str(name).split(",")[0]).encode("ascii", "ignore").decode()
    parts = base.replace(".", " ").replace("-", " ").lower().split()
    if not parts:
        return None
    who = parts[0] if len(parts) == 1 else f"{parts[0][0]} {parts[-1]}"
    return f"{tier(division)[0]}:{who}"


@dataclass
class RefTable:
    """Arbitro -> giorni ordinati e somme cumulative del rapporto cartellini della partita / media del campionato."""

    days: dict[str, list[date]] = field(default_factory=dict)
    cum: dict[str, list[float]] = field(default_factory=dict)

    def factor(self, division: str, referee: str | None, day: date, shrink: float) -> float:
        key = referee_key(division, referee)
        days = self.days.get(key) if key else None
        if not days:
            return 1.0
        pos = bisect_left(days, day)
        return (self.cum[key][pos] + shrink) / (pos + shrink)

    def prior_matches(self, division: str, referee: str | None, day: date) -> int:
        key = referee_key(division, referee)
        days = self.days.get(key) if key else None
        return bisect_left(days, day) if days else 0


def build_ref_table(matches: list[HistMatch], base: StatIndex, stat: str = "cards") -> RefTable:
    rows: dict[str, list[tuple[date, float]]] = {}
    for m in matches:
        v = m.values.get(stat)
        key = referee_key(m.division, m.referee)
        if v is None or key is None:
            continue
        means = base.league_means(m.division, m.season, m.day)
        if means is None or means[0] <= 0 or means[1] <= 0:
            continue
        rows.setdefault(key, []).append((m.day, (v[0] + v[1]) / (means[0] + means[1])))
    table = RefTable()
    for key, entries in rows.items():
        entries.sort(key=lambda e: e[0])
        cum = [0.0]
        for _, ratio in entries:
            cum.append(cum[-1] + ratio)
        table.days[key] = [d for d, _ in entries]
        table.cum[key] = cum
    return table


@dataclass(frozen=True)
class Config:
    """Scelte della V5.3 per una statistica; vuota = modello dal vivo."""

    step: str = STEP_NONE
    theta: float = 0.0  # peso della statistica d'appoggio nella forza
    ref_delta: float | None = None  # None = arbitro come dal vivo
    ref_shrink: float = 10.0

    @property
    def key(self) -> str:
        ref = "arbitro come oggi" if self.ref_delta is None else f"arbitro delta {self.ref_delta:g} S {self.ref_shrink:g}"
        return f"scalino {self.step} · appoggio {self.theta:g} · {ref}"

    def as_dict(self) -> dict[str, Any]:
        return {"step": self.step, "theta": self.theta, "ref_delta": self.ref_delta, "ref_shrink": self.ref_shrink}


@dataclass(frozen=True)
class Parts:
    """Da dove viene un'attesa V5.3: medie del campionato, forze usate (gia' mescolate con l'appoggio), arbitro."""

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


class V53Model:
    """Attese V5.3 su uno storico gia' caricato (con gli arbitri V4 e i falli).

    Con fixed_steps (dal vivo) gli scalini sono quelli dell'esame invece di essere ristimati sullo storico.
    """

    def __init__(
        self, hist: History, live_cards_index: StatIndex | None = None, step_seasons: tuple[int, ...] | None = None,
        fixed_steps: dict[str, dict[str, Step]] | None = None,
    ) -> None:
        self.hist = hist
        self.fixed_steps = fixed_steps
        self.frozen = False
        if FOULS not in hist.indexes:
            hist.indexes[FOULS] = _build_index(hist.matches, FOULS)
        self.entries = classify_entries(hist.matches)
        self.refs = build_ref_table(hist.matches, hist.indexes["cards"])
        # arbitro "come oggi": l'indice dei cartellini costruito prima di completare gli arbitri con le partite V4
        self.live_cards = live_cards_index or hist.indexes["cards"]
        self.step_seasons = step_seasons
        self._dyn: dict[tuple[str, str], Any] = {}
        self._steps: dict[str, dict[str, Step]] = {}

    @staticmethod
    def params(stat: str) -> DynParams:
        return DynParams(*DYNAMIC_PARAMS["cards" if stat == FOULS else stat])

    def steps(self, stat: str) -> dict[str, Step]:
        if self.fixed_steps is not None:
            return self.fixed_steps.get(stat, {})
        if stat not in self._steps:
            self._steps[stat] = estimate_steps(
                self.hist.matches, self.hist.indexes[stat], self.dyn(stat, STEP_NONE), stat, self.entries, self.step_seasons
            )
        return self._steps[stat]

    def dyn(self, stat: str, step: str) -> Any:
        key = (stat, step)
        if key not in self._dyn:
            if self.frozen:
                raise KeyError(f"forza V5.3 non preparata: {key}")
            base, params = self.hist.indexes[stat], self.params(stat)
            if step == STEP_NONE:
                self._dyn[key] = build_dynamic(self.hist.matches, base, stat, params)
            else:
                self._dyn[key] = build_step_index(self.hist.matches, base, stat, params, self.entries, self.steps(stat), RETAIN[step])
        return self._dyn[key]

    def freeze(self, configs: dict[str, Config]) -> None:
        """Dal vivo: prepara le forze che servono alle configurazioni e lascia andare l'elenco delle partite."""
        for stat, cfg in configs.items():
            self.dyn(stat, cfg.step)
            if cfg.theta > 0 and stat in AUX:
                self.dyn(AUX[stat], cfg.step)
        self.frozen = True
        self.hist.matches = []

    def prune(self, keep: set[tuple[str, str]]) -> None:
        """Libera gli indici di forza che non servono piu' (ognuno pesa qualche megabyte)."""
        for key in [k for k in self._dyn if k not in keep]:
            del self._dyn[key]

    def expect(
        self, cfg: Config, stat: str, *, division: str, day: date, home: str, away: str,
        referee: str | None = None, referee_live: str | None = None,
    ) -> tuple[float, float] | None:
        """(attesa casa, attesa ospite), None se il campionato ha troppe poche partite."""
        p = self.parts(cfg, stat, division=division, day=day, home=home, away=away, referee=referee, referee_live=referee_live)
        return None if p is None else (p.home, p.away)

    def parts(
        self, cfg: Config, stat: str, *, division: str, day: date, home: str, away: str,
        referee: str | None = None, referee_live: str | None = None,
    ) -> Parts | None:
        """L'attesa con i suoi pezzi, None se il campionato ha troppe poche partite."""
        means = self.hist.indexes[stat].league_means(division, season_of(day), day)
        if means is None:
            return None
        mh, ma, n = means
        if n < LEAGUE_MIN_MATCHES or mh <= 0 or ma <= 0:
            return None
        own = self.dyn(stat, cfg.step)
        att_h, def_h, n_h = own.strength(home, day)
        att_a, def_a, n_a = own.strength(away, day)
        aux = AUX.get(stat)
        if cfg.theta > 0 and aux:
            other = self.dyn(aux, cfg.step)
            x_att_h, x_def_h, _ = other.strength(home, day)
            x_att_a, x_def_a, _ = other.strength(away, day)
            t = cfg.theta
            att_h, def_h = att_h ** (1 - t) * x_att_h**t, def_h ** (1 - t) * x_def_h**t
            att_a, def_a = att_a ** (1 - t) * x_att_a**t, def_a ** (1 - t) * x_def_a**t
        lh, la = mh * att_h * def_a, ma * att_a * def_h
        factor = None
        if stat == "cards":
            if cfg.ref_delta is None:
                factor = _referee_factor(self.live_cards, referee_live, day) ** LIVE_REF_DELTA
            else:
                factor = self.refs.factor(division, referee, day, cfg.ref_shrink) ** cfg.ref_delta
            lh, la = lh * factor, la * factor
        return Parts(mh, ma, n, att_h, def_h, n_h, att_a, def_a, n_a, factor, lh, la)
