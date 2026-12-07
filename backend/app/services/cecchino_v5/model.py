"""Modello statistico degli specialisti V5: stesse formule dell'esame (docs/v5/esami/STATISTICI_V1_PREREGISTRAZIONE.md).

Per una statistica X (tiri in porta, angoli, cartellini = gialli + 2 x rossi):
- medie del campionato nella stagione fino al giorno prima, per lato (casa/ospite); sotto 30 partite si usa la
  media di tutta la divisione nello storico caricato;
- forza di ogni squadra = media dei rapporti X fatto / media del lato e X concesso / media del lato avversario sulle
  ultime 30 partite (qualsiasi campionato), ristretta verso 1 con peso k;
- attese: casa = media casa x attacco casa x difesa ospite (e simmetrico), con l'ingrediente specifico;
- distribuzione binomiale negativa con la dispersione stimata sullo sviluppo.
Nessuna quota entra qui.
"""

from __future__ import annotations

import json
import math
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.services.cecchino_v5.constants import (
    DYNAMIC_PARAMS,
    LEAGUE_FALLBACK_BELOW,
    LEAGUE_MIN_MATCHES,
    REFEREE_SHRINK,
    TEAM_WINDOW,
    StatSpecialist,
)

STATS = ("sot", "corners", "cards", "shots")
FINISHED_V4 = ("FT", "AET", "PEN")


def season_of(d: date) -> int:
    return d.year if d.month >= 7 else d.year - 1


def referee_key(name: str | None) -> str | None:
    """"Michael Oliver, England" e "M Oliver" -> "m oliver" (iniziale del nome + cognome)."""
    if not name:
        return None
    base = str(name).split(",")[0].strip().replace(".", " ")
    parts = [p for p in base.split() if p]
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0].lower()
    return f"{parts[0][0]} {parts[-1]}".lower()


@dataclass
class HistMatch:
    division: str
    season: int
    day: date
    home: str
    away: str
    referee: str | None
    values: dict[str, tuple[float, float]]  # statistica -> (casa, ospite)
    goals: tuple[float, float] | None


@dataclass
class StatIndex:
    """Medie di campionato e rapporti delle squadre per una statistica, precalcolati sullo storico."""

    stat: str
    # (divisione, stagione) -> giorni ordinati e somme cumulative (casa, ospite, partite) prima di ciascun giorno
    league_days: dict[tuple[str, int], list[date]] = field(default_factory=dict)
    league_cum: dict[tuple[str, int], list[tuple[float, float, int]]] = field(default_factory=dict)
    division_mean: dict[str, tuple[float, float]] = field(default_factory=dict)
    # squadra -> lista ordinata di (giorno, rapporto fatto, rapporto concesso)
    team_entries: dict[str, list[tuple[date, float, float]]] = field(default_factory=dict)
    # arbitro -> lista ordinata di (giorno, rapporto cartellini totali / media)
    referee_entries: dict[str, list[tuple[date, float]]] = field(default_factory=dict)

    def league_means(self, division: str, season: int, day: date) -> tuple[float, float, int] | None:
        """(media casa, media ospite, partite precedenti) prima di `day`; media di divisione sotto la soglia."""
        days = self.league_days.get((division, season)) or []
        idx = bisect_left(days, day)  # partite con giorno < day
        cum = self.league_cum.get((division, season)) or []
        sum_h, sum_a, n = cum[idx] if cum else (0.0, 0.0, 0)
        fallback = self.division_mean.get(division)
        if n >= LEAGUE_FALLBACK_BELOW:
            return sum_h / n, sum_a / n, n
        if fallback is None:
            return None
        return fallback[0], fallback[1], n


def _build_index(matches: list[HistMatch], stat: str) -> StatIndex:
    idx = StatIndex(stat=stat)
    per_league: dict[tuple[str, int], dict[date, list[tuple[float, float]]]] = defaultdict(lambda: defaultdict(list))
    div_sum: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    for m in matches:
        v = m.values.get(stat)
        if v is None:
            continue
        per_league[(m.division, m.season)][m.day].append(v)
        acc = div_sum[m.division]
        acc[0] += v[0]
        acc[1] += v[1]
        acc[2] += 1
    for div, (sh, sa, n) in div_sum.items():
        if n > 0:
            idx.division_mean[div] = (sh / n, sa / n)
    for key, by_day in per_league.items():
        days = sorted(by_day)
        cum: list[tuple[float, float, int]] = []
        sh = sa = 0.0
        n = 0
        for d in days:
            cum.append((sh, sa, n))  # prima del giorno d
            for h, a in by_day[d]:
                sh += h
                sa += a
                n += 1
        cum.append((sh, sa, n))  # dopo l'ultimo giorno
        idx.league_days[key] = days
        idx.league_cum[key] = cum
    team: dict[str, list[tuple[date, float, float]]] = defaultdict(list)
    referee: dict[str, list[tuple[date, float]]] = defaultdict(list)
    for m in matches:
        v = m.values.get(stat)
        if v is None:
            continue
        means = idx.league_means(m.division, m.season, m.day)
        if means is None or means[0] <= 0 or means[1] <= 0:
            continue
        mh, ma, _ = means
        team[m.home].append((m.day, v[0] / mh, v[1] / ma))
        team[m.away].append((m.day, v[1] / ma, v[0] / mh))
        ref = referee_key(m.referee)
        if ref:
            referee[ref].append((m.day, (v[0] + v[1]) / (mh + ma)))
    idx.team_entries = {k: sorted(v, key=lambda e: e[0]) for k, v in team.items()}
    idx.referee_entries = {k: sorted(v, key=lambda e: e[0]) for k, v in referee.items()}
    return idx


@dataclass
class History:
    matches: list[HistMatch]
    indexes: dict[str, StatIndex]
    goals_index: StatIndex
    # forza dinamica per statistica (V5 fase 2): se presente sostituisce la media delle ultime 30 partite
    dynamic: dict[str, Any] = field(default_factory=dict)
    # modello V5.3 dal vivo (v53_live.attach): attese dei mercati di squadra di tiri in porta, angoli, cartellini
    v53: Any = None
    v53_error: str | None = None


def _f(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def _pair(h: Any, a: Any) -> tuple[float, float] | None:
    fh, fa = _f(h), _f(a)
    return (fh, fa) if fh is not None and fa is not None else None


def _v4_matches(db: Session, since: date, seen: set[tuple[str, date, str, str]]) -> list[HistMatch]:
    """Partite V4 finite con le statistiche (dal 20/09/2026), escluse quelle gia' nel Lab.

    Su 336 partite in comune lo scarto con il Lab e' di 0,1 tiri e 0,05 cartellini (docs/v5/esami/STATISTICI_V2_*).
    Una squadra non mappata sullo storico entra con il suo nome V4: conta per le medie e per l'avversaria.
    """
    rows = db.execute(
        text(
            """
            SELECT league_code, match_date, home_team, away_team, home_team_history, away_team_history,
                   referee, stats_json, ft_home, ft_away
            FROM cecchino_v4_fixtures
            WHERE stats_json IS NOT NULL AND match_date >= :since AND status IN :finished
            ORDER BY match_date, id
            """
        ).bindparams(bindparam("finished", expanding=True)),
        {"since": since, "finished": list(FINISHED_V4)},
    ).all()
    out: list[HistMatch] = []
    for r in rows:
        home = str(r.home_team_history or r.home_team)
        away = str(r.away_team_history or r.away_team)
        key = (str(r.league_code), r.match_date, home, away)
        if key in seen:
            continue
        seen.add(key)
        stats = json.loads(r.stats_json) if isinstance(r.stats_json, str) else (r.stats_json or {})
        h, a = stats.get("home") or {}, stats.get("away") or {}
        values: dict[str, tuple[float, float]] = {}
        for stat in ("sot", "corners", "shots", "fouls"):
            pair = _pair(h.get(stat), a.get(stat))
            if pair is not None:
                values[stat] = pair
        yellow = _pair(h.get("yellow"), a.get("yellow"))
        if yellow is not None:
            values["cards"] = (yellow[0] + 2 * (_f(h.get("red")) or 0.0), yellow[1] + 2 * (_f(a.get("red")) or 0.0))
        goals = _pair(r.ft_home, r.ft_away)
        if goals is not None:
            values["goals"] = goals
        out.append(
            HistMatch(
                division=str(r.league_code),
                season=season_of(r.match_date),
                day=r.match_date,
                home=home,
                away=away,
                referee=r.referee,
                values=values,
                goals=goals,
            )
        )
    return out


def v4_referees(db: Session, since: date) -> dict[tuple[str, date, str, str], str]:
    """(campionato, giorno, casa, ospite) -> arbitro dalle partite V4: il Lab lo ha solo nei campionati inglesi."""
    rows = db.execute(
        text(
            """
            SELECT league_code, match_date, home_team, away_team, home_team_history, away_team_history, referee
            FROM cecchino_v4_fixtures
            WHERE referee IS NOT NULL AND referee <> '' AND match_date >= :since
            """
        ),
        {"since": since},
    ).all()
    return {
        (str(r.league_code), r.match_date, str(r.home_team_history or r.home_team), str(r.away_team_history or r.away_team)): str(r.referee)
        for r in rows
    }


def fill_referees(matches: list[HistMatch], referees: dict[tuple[str, date, str, str], str]) -> int:
    """Mette l'arbitro V4 dove la partita non lo ha; restituisce quante partite ha completato."""
    filled = 0
    for m in matches:
        if not m.referee:
            ref = referees.get((m.division, m.day, m.home, m.away))
            if ref:
                m.referee = ref
                filled += 1
    return filled


def load_history(
    db: Session, *, since: date = date(2023, 7, 1), with_v4: bool = False, dynamic: bool = False, referees_from_v4: bool = False
) -> History:
    """Storico football-data del Lab (16 campionati) da `since`: basta per la finestra di 30 partite.

    Con `with_v4` aggiunge le partite V4 finite che il Lab non ha ancora (il Lab si aggiorna a mano).
    Con `dynamic` costruisce anche la forza dinamica delle squadre (DYNAMIC_PARAMS, esame fase 2).
    Con `referees_from_v4` (V5.3, docs/v5/esami/V53_PREREGISTRAZIONE.md) completa l'arbitro dalle partite V4.
    """
    rows = db.execute(
        text(
            """
            SELECT division_code, match_date, home_team, away_team, referee,
                   home_shots, away_shots,
                   home_shots_on_target, away_shots_on_target, home_corners, away_corners,
                   home_yellow_cards, away_yellow_cards, home_red_cards, away_red_cards,
                   home_fouls, away_fouls, ft_home_goals, ft_away_goals
            FROM cecchino_lab_matches
            WHERE match_date >= :since
            ORDER BY match_date, id
            """
        ),
        {"since": since},
    ).all()
    matches: list[HistMatch] = []
    for r in rows:
        values: dict[str, tuple[float, float]] = {}
        sh, sa = _f(r.home_shots_on_target), _f(r.away_shots_on_target)
        if sh is not None and sa is not None:
            values["sot"] = (sh, sa)
        shots = _pair(r.home_shots, r.away_shots)
        if shots is not None:
            values["shots"] = shots
        ch, ca = _f(r.home_corners), _f(r.away_corners)
        if ch is not None and ca is not None:
            values["corners"] = (ch, ca)
        yh, ya = _f(r.home_yellow_cards), _f(r.away_yellow_cards)
        if yh is not None and ya is not None:
            values["cards"] = (yh + 2 * (_f(r.home_red_cards) or 0.0), ya + 2 * (_f(r.away_red_cards) or 0.0))
        fouls = _pair(r.home_fouls, r.away_fouls)
        if fouls is not None:
            values["fouls"] = fouls
        gh, ga = _f(r.ft_home_goals), _f(r.ft_away_goals)
        goals = (gh, ga) if gh is not None and ga is not None else None
        if goals is not None:
            values["goals"] = goals
        matches.append(
            HistMatch(
                division=str(r.division_code),
                season=season_of(r.match_date),
                day=r.match_date,
                home=str(r.home_team),
                away=str(r.away_team),
                referee=r.referee,
                values=values,
                goals=goals,
            )
        )
    if with_v4:
        seen = {(m.division, m.day, m.home, m.away) for m in matches}
        matches.extend(_v4_matches(db, since, seen))
        matches.sort(key=lambda m: m.day)
    if referees_from_v4:
        fill_referees(matches, v4_referees(db, since))
    hist = History(
        matches=matches,
        indexes={s: _build_index(matches, s) for s in STATS},
        goals_index=_build_index(matches, "goals"),
    )
    if dynamic:
        from app.services.cecchino_v5.dynamic import DynParams, build_dynamic

        hist.dynamic = {
            stat: build_dynamic(matches, hist.indexes[stat], stat, DynParams(*params)) for stat, params in DYNAMIC_PARAMS.items()
        }
    return hist


def _strength(entries: list[tuple[date, float, float]], day: date, k: float) -> tuple[float, float, int]:
    pos = bisect_left([e[0] for e in entries], day)
    window = entries[max(0, pos - TEAM_WINDOW) : pos]
    n = len(window)
    att = (sum(e[1] for e in window) + k) / (n + k)
    dfn = (sum(e[2] for e in window) + k) / (n + k)
    return att, dfn, n


def _referee_factor(idx: StatIndex, referee: str | None, day: date) -> float:
    key = referee_key(referee)
    entries = idx.referee_entries.get(key) if key else None
    if not entries:
        return 1.0
    pos = bisect_left([e[0] for e in entries], day)
    prior = entries[:pos]
    return (sum(e[1] for e in prior) + REFEREE_SHRINK) / (len(prior) + REFEREE_SHRINK)


@dataclass
class StatExpectation:
    home: float
    away: float
    league_matches: int

    @property
    def total(self) -> float:
        return self.home + self.away


def expected_counts(
    history: History,
    spec: StatSpecialist,
    *,
    division: str,
    day: date,
    home: str,
    away: str,
    lambda_home: float | None,
    lambda_away: float | None,
    referee: str | None = None,
) -> StatExpectation | None:
    """Attese di casa e ospite per lo specialista, None se mancano dati sufficienti."""
    idx = history.indexes[spec.stat]
    season = season_of(day)
    means = idx.league_means(division, season, day)
    if means is None:
        return None
    mh, ma, n_league = means
    if n_league < LEAGUE_MIN_MATCHES or mh <= 0 or ma <= 0:
        return None
    dyn = history.dynamic.get(spec.stat)
    if dyn is not None:
        att_h, def_h, _ = dyn.strength(home, day)
        att_a, def_a, _ = dyn.strength(away, day)
    else:
        att_h, def_h, _ = _strength(idx.team_entries.get(home, []), day, spec.k)
        att_a, def_a, _ = _strength(idx.team_entries.get(away, []), day, spec.k)
    lh = mh * att_h * def_a
    la = ma * att_a * def_h
    if spec.gamma and lambda_home and lambda_away and lambda_home > 0 and lambda_away > 0:
        if spec.stat == "corners":
            lh *= (lambda_home / lambda_away) ** spec.gamma
            la *= (lambda_away / lambda_home) ** spec.gamma
        else:  # tiri in porta: gol attesi rispetto alla media gol del campionato
            g = history.goals_index.league_means(division, season, day)
            if g is not None and g[0] > 0 and g[1] > 0:
                lh *= (lambda_home / g[0]) ** spec.gamma
                la *= (lambda_away / g[1]) ** spec.gamma
    if spec.delta:
        factor = _referee_factor(idx, referee, day)
        lh *= factor**spec.delta
        la *= factor**spec.delta
    return StatExpectation(home=lh, away=la, league_matches=n_league)


def nb_prob_over(mean: float, r: float, line: float) -> float:
    """P(X > line) con X binomiale negativa di media `mean` e dispersione `r` (line con mezzo punto)."""
    if mean <= 0:
        return 0.0
    k_max = int(math.floor(line))
    log_p = r * math.log(r / (r + mean))
    log_q = math.log(mean / (r + mean))
    cdf = math.exp(log_p)
    for x in range(1, k_max + 1):
        log_p += math.log((x - 1 + r) / x) + log_q
        cdf += math.exp(log_p)
    return min(1.0, max(0.0, 1.0 - cdf))
