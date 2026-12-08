"""Esame assenze dei titolari e tiri in porta, v1 (docs/v5/esami/ASSENZE_V1_PREREGISTRAZIONE.md). Sola lettura, sul
server, una volta sola.

Riferimento: il modello dal vivo dei tiri in porta (V5.3), ricalcolato per ogni partita con quello che si sapeva prima.
Due indici per ogni squadra e partita, dalle ultime 10 partite della stessa stagione:
- M (attacco): quota dei tiri in porta recenti fatta da titolari abituali che oggi non partono;
- D (difesa): quota dei minuti dei difensori titolari abituali che oggi non partono.
Correzione: attesa x exp(-gamma (M - m0)) x exp(delta (D avversaria - d0)), pesi scelti sullo sviluppo 2022/23-2024/25,
giudizio sul 2025/26 e conferma sul 2026/27. Nessuna quota entra nel calcolo.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Callable
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.services.cecchino_v5 import fase2_exam as f2
from app.services.cecchino_v5.dynamic import nb_cdf

logger = logging.getLogger(__name__)

EXAM_VERSION = "v5_assenze_exam_20261208"
PREREGISTRATION = "docs/v5/esami/ASSENZE_V1_PREREGISTRAZIONE.md"
STAT = "sot"
DEV = ("2022/2023", "2023/2024", "2024/2025")
EXAM = "2025/2026"
CONFIRM = "2026/2027"
WINDOW, WINDOW_MIN = 10, 6  # ultime partite della squadra nella stagione, e quante ne servono
REGULAR_SHARE = 0.6  # titolare abituale: partito titolare in almeno il 60% della finestra
MIN_TEAM_SOT = 10.0  # tiri in porta di squadra nella finestra sotto cui l'indice d'attacco non si calcola
MIN_DEFENDERS = 2  # difensori titolari abituali sotto cui l'indice di difesa non si calcola
HEAVY_M, HEAVY_D = 0.30, 0.50  # assenze pesanti
GRID = (0.0, 0.15, 0.30, 0.45, 0.60)
F_MIN, F_MAX = 0.75, 1.25
Z95 = 1.96
HEAVY_MIN = 500
BANDS = (0.55, 0.65, 0.68, 0.78)  # confini delle fasce dei colpi scelti (singola 55-65%, multipla 68-78%)
M_BUCKETS = ((0.0, "0"), (0.10, "sotto 0,10"), (0.20, "0,10-0,20"), (0.30, "0,20-0,30"), (0.40, "0,30-0,40"), (9.0, "da 0,40"))
D_BUCKETS = ((0.0, "0"), (0.25, "sotto 0,25"), (0.50, "0,25-0,50"), (0.67, "0,50-0,67"), (9.0, "da 0,67"))
ROME = ZoneInfo("Europe/Rome")

# una partita di una squadra: giocatore -> (titolare, tiri in porta, minuti, ruolo)
Game = dict[int, tuple[bool, float, float, str]]


@dataclass
class Fx:
    id: int
    league: str
    season: str
    day: date
    home_id: int
    away_id: int
    home_hist: str | None
    away_hist: str | None
    referee: str | None


@dataclass
class Side:
    """Una squadra in una partita: attesa del modello, tiri in porta reali, assenze proprie e dell'avversaria."""

    fixture_id: int
    season: str
    home: bool
    mu: float
    x: float
    m: float  # indice d'attacco della squadra
    d: float  # indice di difesa dell'avversaria


# --- indici ----------------------------------------------------------------------------------------------------------------
def regulars(games: list[Game]) -> set[int]:
    starts: Counter[int] = Counter()
    for g in games:
        for pid, row in g.items():
            if row[0]:
                starts[pid] += 1
    need = REGULAR_SHARE * len(games) - 1e-9
    return {pid for pid, n in starts.items() if n >= need}


def main_pos(games: list[Game], pid: int) -> str:
    seen = Counter(g[pid][3] for g in games if pid in g)
    return sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if seen else "M"


def attack_index(games: list[Game], lineup: set[int]) -> float | None:
    """Quota dei tiri in porta della finestra fatta da titolari abituali che oggi non partono."""
    if len(games) < WINDOW_MIN:
        return None
    total = sum(row[1] for g in games for row in g.values())
    if total < MIN_TEAM_SOT:
        return None
    regs = regulars(games)
    out = sum(row[1] for g in games for pid, row in g.items() if pid in regs and pid not in lineup)
    return out / total


def defence_index(games: list[Game], lineup: set[int]) -> float | None:
    """Quota dei minuti dei difensori titolari abituali che oggi non partono."""
    if len(games) < WINDOW_MIN:
        return None
    defenders = [pid for pid in regulars(games) if main_pos(games, pid) == "D"]
    if len(defenders) < MIN_DEFENDERS:
        return None
    minutes = {pid: sum(g[pid][2] for g in games if pid in g) for pid in defenders}
    total = sum(minutes.values())
    if total <= 0:
        return None
    return sum(v for pid, v in minutes.items() if pid not in lineup) / total


def build_sides(
    fixtures: list[Fx], games: dict[int, dict[int, Game]], live_fn: Callable[[Fx], tuple[float, float] | None]
) -> tuple[list[Side], dict[str, int]]:
    """Squadre-partita valutabili di UNA stagione. `games`: partita -> squadra -> righe dei giocatori; una partita senza
    dati dei giocatori non c'e'. Le partite dello stesso giorno non si vedono fra loro."""
    windows: dict[int, deque[Game]] = defaultdict(lambda: deque(maxlen=WINDOW))
    counts: Counter[str] = Counter()
    by_day: dict[date, list[Fx]] = defaultdict(list)
    for f in fixtures:
        by_day[f.day].append(f)
    sides: list[Side] = []
    for day in sorted(by_day):
        for f in by_day[day]:
            counts["partite"] += 1
            teams = games.get(f.id) or {}
            gh, ga = teams.get(f.home_id), teams.get(f.away_id)
            if not gh or not ga:
                counts["senza_dati_giocatori"] += 1
                continue
            lh = {pid for pid, row in gh.items() if row[0]}
            la = {pid for pid, row in ga.items() if row[0]}
            if len(lh) != 11 or len(la) != 11:
                counts["formazione_incompleta"] += 1
                continue
            wh, wa = list(windows[f.home_id]), list(windows[f.away_id])
            idx = (attack_index(wh, lh), attack_index(wa, la), defence_index(wh, lh), defence_index(wa, la))
            if any(v is None for v in idx):
                counts["indice_non_calcolabile"] += 1
                continue
            e = live_fn(f)
            if e is None:
                counts["senza_attesa_del_modello"] += 1
                continue
            m_h, m_a, d_h, d_a = idx
            sides.append(Side(f.id, f.season, True, e[0], sum(r[1] for r in gh.values()), m_h, d_a))  # type: ignore[arg-type]
            sides.append(Side(f.id, f.season, False, e[1], sum(r[1] for r in ga.values()), m_a, d_h))  # type: ignore[arg-type]
            counts["valutate"] += 1
        for f in by_day[day]:
            teams = games.get(f.id) or {}
            if teams.get(f.home_id) and teams.get(f.away_id):
                windows[f.home_id].append(teams[f.home_id])
                windows[f.away_id].append(teams[f.away_id])
    return sides, dict(counts)


# --- correzione e misure ---------------------------------------------------------------------------------------------------
def factor(m: float, d: float, m0: float, d0: float, gamma: float, delta: float) -> float:
    return min(F_MAX, max(F_MIN, math.exp(-gamma * (m - m0) + delta * (d - d0))))


def corrected(s: Side, m0: float, d0: float, gamma: float, delta: float) -> float:
    return s.mu * factor(s.m, s.d, m0, d0, gamma, delta)


def _lines_logloss(mu: float, x: float, lines: tuple[float, ...], r: float) -> float:
    cdf = nb_cdf(mu, r, int(max(lines)))
    total = 0.0
    for line in lines:
        p = min(0.99, max(0.01, 1.0 - cdf[int(line)]))
        total -= math.log(p if x > line else 1.0 - p)
    return total / len(lines)


def side_logloss(mu: float, x: float, home: bool, r_team: float) -> float:
    """Log-loss media sulle linee del lato squadra (le stesse della fase 2)."""
    return _lines_logloss(mu, x, f2.LINES[STAT]["home" if home else "away"], r_team)


def paired95(base: list[float], other: list[float]) -> dict[str, Any]:
    """Differenza base - altro (positivo = l'altro sbaglia meno), media e forbice al 95%."""
    d = [b - o for b, o in zip(base, other)]
    if len(d) < 2:
        return {"n": len(d), "mean": None, "lo95": None, "hi95": None}
    mean = sum(d) / len(d)
    sd = math.sqrt(sum((v - mean) ** 2 for v in d) / (len(d) - 1))
    half = Z95 * sd / math.sqrt(len(d))
    return {"n": len(d), "mean": round(mean, 6), "lo95": round(mean - half, 6), "hi95": round(mean + half, 6)}


def is_heavy(s: Side) -> bool:
    return s.m >= HEAVY_M or s.d >= HEAVY_D


def choose(dev: list[Side], m0: float, d0: float, r_team: float) -> tuple[float, float, list[dict[str, Any]]]:
    """(gamma, delta) con la log-loss piu' bassa sullo sviluppo; a parita', la coppia con la somma piu' piccola."""
    combos = sorted(((g, dl) for g in GRID for dl in GRID), key=lambda c: (c[0] + c[1], c[0]))
    grid, best = [], None
    for g, dl in combos:
        ll = sum(side_logloss(corrected(s, m0, d0, g, dl), s.x, s.home, r_team) for s in dev) / len(dev)
        grid.append({"gamma": g, "delta": dl, "dev_logloss": round(ll, 6)})
        if best is None or ll < best[0] - 1e-12:
            best = (ll, g, dl)
    assert best is not None
    return best[1], best[2], grid


def compare(sides: list[Side], m0: float, d0: float, gamma: float, delta: float, r_team: float) -> dict[str, Any]:
    """Modello contro modello corretto sulle squadre-partita date."""
    if not sides:
        return {"n": 0, "mean": None, "lo95": None, "hi95": None, "bias_model": None, "bias_corrected": None}
    mus = [corrected(s, m0, d0, gamma, delta) for s in sides]
    out = paired95([side_logloss(s.mu, s.x, s.home, r_team) for s in sides], [side_logloss(mu, s.x, s.home, r_team) for s, mu in zip(sides, mus)])
    n = len(sides)
    out["bias_model"] = round(sum(s.x - s.mu for s in sides) / n, 4)
    out["bias_corrected"] = round(sum(s.x - mu for s, mu in zip(sides, mus)) / n, 4)
    return out


def buckets(sides: list[Side], key: str, edges: tuple[tuple[float, str], ...]) -> list[dict[str, Any]]:
    """Reale / atteso dal modello per fasce dell'indice."""
    acc: dict[str, list[float]] = {label: [0.0, 0.0, 0.0] for _, label in edges}
    for s in sides:
        v = getattr(s, key)
        label = edges[0][1] if v <= 0 else next(lab for edge, lab in edges[1:] if v < edge)
        a = acc[label]
        a[0] += 1
        a[1] += s.x
        a[2] += s.mu
    return [
        {"fascia": label, "n": int(a[0]), "reale": round(a[1] / a[0], 3) if a[0] else None, "atteso": round(a[2] / a[0], 3) if a[0] else None,
         "rapporto": round(a[1] / a[2], 4) if a[2] > 0 else None}
        for label, a in acc.items()
    ]


def total_effect(sides: list[Side], m0: float, d0: float, gamma: float, delta: float, r_total: float) -> dict[str, Any]:
    """Solo misura: la stessa differenza sulle linee del totale della partita."""
    pairs: dict[int, list[Side]] = defaultdict(list)
    for s in sides:
        pairs[s.fixture_id].append(s)
    base, other = [], []
    lines = f2.LINES[STAT]["total"]
    for both in pairs.values():
        if len(both) != 2:
            continue
        x = both[0].x + both[1].x
        base.append(_lines_logloss(both[0].mu + both[1].mu, x, lines, r_total))
        other.append(_lines_logloss(sum(corrected(s, m0, d0, gamma, delta) for s in both), x, lines, r_total))
    return paired95(base, other)


def _band(p: float) -> int:
    return sum(1 for edge in BANDS if p >= edge)


def band_changes(sides: list[Side], m0: float, d0: float, gamma: float, delta: float, r_team: float) -> dict[str, Any]:
    """Solo misura: quante linee oggi fra 55% e 78% cambierebbero fascia con la correzione."""
    n = changed = 0
    shift = 0.0
    for s in sides:
        lines = f2.all_lines(STAT, "home" if s.home else "away")
        base = f2.line_probs(s.mu, r_team, lines)
        new = f2.line_probs(corrected(s, m0, d0, gamma, delta), r_team, lines)
        for key, p in base.items():
            if BANDS[0] <= p <= BANDS[-1]:
                n += 1
                shift += abs(new[key] - p)
                changed += _band(new[key]) != _band(p)
    return {"lines": n, "changed": changed, "share": round(changed / n, 4) if n else None, "mean_shift": round(shift / n, 4) if n else None}


def judge(
    gamma: float, delta: float, exam_all: dict[str, Any], confirm_all: dict[str, Any], exam_heavy: dict[str, Any],
    confirm_heavy: dict[str, Any], exam_attack: dict[str, Any], exam_defence: dict[str, Any],
) -> dict[str, Any]:
    """Le due strade per passare, come nella preregistrazione. `exam_attack` e `exam_defence`: le squadre-partita
    dell'esame con M pesante e con D pesante, per lo scarto fra reale e atteso (attacco e difesa spingono in versi
    opposti, quindi si guardano separati e solo per le parti con peso maggiore di zero)."""
    active = gamma > 0 or delta > 0
    above = lambda c: c.get("lo95") is not None and c["lo95"] > 0  # noqa: E731
    not_negative = lambda c: c.get("mean") is not None and c["mean"] >= 0  # noqa: E731
    all_checks = {"peso_maggiore_di_zero": active, "esame_sopra_zero": above(exam_all), "conferma_non_negativa": not_negative(confirm_all)}
    enough = exam_heavy.get("n", 0) >= HEAVY_MIN
    parts = [c for c, weight in ((exam_attack, gamma), (exam_defence, delta)) if weight > 0]
    closer = bool(parts) and all(c.get("bias_model") is not None and abs(c["bias_corrected"]) < abs(c["bias_model"]) for c in parts)
    heavy_checks = {"peso_maggiore_di_zero": active, "abbastanza_casi": enough, "esame_sopra_zero": above(exam_heavy),
                    "scarto_piu_vicino_a_zero": bool(closer), "conferma_non_negativa": not_negative(confirm_heavy)}
    passed_all = all(all_checks.values())
    passed_heavy = all(heavy_checks.values())
    if passed_all:
        verdict = "passa_per_tutte_le_partite"
    elif passed_heavy:
        verdict = "passa_solo_per_le_assenze_pesanti"
    else:
        verdict = "non_passa"
    return {
        "verdict": verdict, "passed": passed_all or passed_heavy, "all_checks": all_checks, "heavy_checks": heavy_checks,
        "heavy_status": "giudicabile" if enough else "non_giudicabile",
        "live_parts": {"attacco": gamma > 0, "difesa": delta > 0} if (passed_all or passed_heavy) else {"attacco": False, "difesa": False},
    }


def examine(sides: list[Side], r: tuple[float, float]) -> dict[str, Any]:
    r_team, r_total = r
    dev = [s for s in sides if s.season in DEV]
    exam = [s for s in sides if s.season == EXAM]
    confirm = [s for s in sides if s.season == CONFIRM]
    base = {"dev_sides": len(dev), "exam_sides": len(exam), "confirm_sides": len(confirm), "r": [r_team, r_total]}
    if len(dev) < 1000 or len(exam) < 1000:
        return {**base, "passed": False, "verdict": "non_passa", "reason": "Troppo poche squadre-partita valutabili."}
    m0 = sum(s.m for s in dev) / len(dev)
    d0 = sum(s.d for s in dev) / len(dev)
    gamma, delta, grid = choose(dev, m0, d0, r_team)
    cmp = lambda group, g=gamma, dl=delta: compare(group, m0, d0, g, dl, r_team)  # noqa: E731
    heavy = lambda group: [s for s in group if is_heavy(s)]  # noqa: E731
    exam_all, confirm_all, exam_heavy, confirm_heavy = cmp(exam), cmp(confirm), cmp(heavy(exam)), cmp(heavy(confirm))
    exam_attack, exam_defence = cmp([s for s in exam if s.m >= HEAVY_M]), cmp([s for s in exam if s.d >= HEAVY_D])
    by_season = {}
    for season in DEV:
        g, dl, _ = choose([s for s in dev if s.season == season], m0, d0, r_team)
        by_season[season] = {"gamma": g, "delta": dl}
    return {
        **base,
        "m0": round(m0, 4), "d0": round(d0, 4),
        "chosen": {"gamma": gamma, "delta": delta},
        "dev_grid": grid,
        "exam": {"all": exam_all, "heavy": exam_heavy},
        "confirm": {"all": confirm_all, "heavy": confirm_heavy},
        **judge(gamma, delta, exam_all, confirm_all, exam_heavy, confirm_heavy, exam_attack, exam_defence),
        # solo misura, non criterio
        "info": {
            "heavy_share": {"dev": round(len(heavy(dev)) / len(dev), 4), "exam": round(len(heavy(exam)) / len(exam), 4)},
            "heavy_attack": exam_attack,
            "heavy_defence": exam_defence,
            "by_m": {"dev": buckets(dev, "m", M_BUCKETS), "exam": buckets(exam, "m", M_BUCKETS)},
            "by_d": {"dev": buckets(dev, "d", D_BUCKETS), "exam": buckets(exam, "d", D_BUCKETS)},
            "parts_alone_exam": {"only_gamma": cmp(exam, gamma, 0.0), "only_delta": cmp(exam, 0.0, delta)},
            "chosen_by_dev_season": by_season,
            "total_exam": total_effect(exam, m0, d0, gamma, delta, r_total),
            "band_changes_exam": {"all": band_changes(exam, m0, d0, gamma, delta, r_team), "heavy": band_changes(heavy(exam), m0, d0, gamma, delta, r_team)},
        },
    }


# --- lettura dei dati ------------------------------------------------------------------------------------------------------
def load_season(db: Any, season: str, before: date) -> tuple[list[Fx], dict[int, dict[int, Game]]]:
    """Partite finite della stagione e righe dei giocatori. Una partita entra nei dati dei giocatori solo se il fornitore
    ha dato i tiri di almeno un giocatore (un vuoto vale zero solo quando la partita ha il dato)."""
    params = {"season": season, "before": before}
    fixtures = [
        Fx(int(r.id), str(r.league_code), season, r.match_date, int(r.home_team_api_id), int(r.away_team_api_id),
           r.home_team_history, r.away_team_history, r.referee)
        for r in db.execute(
            text(
                """
                SELECT id, league_code, match_date, home_team_api_id, away_team_api_id, home_team_history, away_team_history, referee
                FROM cecchino_v4_fixtures
                WHERE season_label = :season AND status IN ('FT', 'AET', 'PEN') AND match_date < :before
                  AND home_team_api_id IS NOT NULL AND away_team_api_id IS NOT NULL
                ORDER BY match_date, id
                """
            ),
            params,
        ).all()
    ]
    games: dict[int, dict[int, Game]] = defaultdict(lambda: defaultdict(dict))
    with_shots: set[int] = set()
    for r in db.execute(
        text(
            """
            SELECT pm.fixture_id, pm.team_api_id, pm.player_api_id, pm.position, pm.minutes, pm.started, pm.shots_on, pm.shots_total
            FROM cecchino_v4_player_minutes pm JOIN cecchino_v4_fixtures f ON f.id = pm.fixture_id
            WHERE f.season_label = :season AND f.status IN ('FT', 'AET', 'PEN') AND f.match_date < :before
            """
        ),
        params,
    ):
        fid = int(r.fixture_id)
        if r.shots_on is not None or r.shots_total is not None:
            with_shots.add(fid)
        games[fid][int(r.team_api_id)][int(r.player_api_id)] = (
            bool(r.started), float(r.shots_on or 0), float(r.minutes or 0), (r.position or "M")[:1].upper(),
        )
    return fixtures, {fid: {team: dict(g) for team, g in teams.items()} for fid, teams in games.items() if fid in with_shots}


def run_exam(today: date | None = None) -> dict[str, Any]:
    from app.services.audit.readonly import readonly_session
    from app.services.cecchino_v5.constants import V53_R
    from app.services.cecchino_v5.playable import team_breakdown
    from app.services.cecchino_v5.v53_live import load_live_history, uses_v53

    t0 = time.time()
    today = today or datetime.now(ROME).date()
    sides: list[Side] = []
    counts: dict[str, dict[str, int]] = {}
    gen = readonly_session()
    db = next(gen)
    try:
        hist = load_live_history(db)
        if not uses_v53(hist, STAT):
            raise RuntimeError(f"modello V5.3 non caricato: {getattr(hist, 'v53_error', None)}")

        def live_fn(f: Fx) -> tuple[float, float] | None:
            if not f.home_hist or not f.away_hist:
                return None
            b = team_breakdown(hist, STAT, division=f.league, day=f.day, home=f.home_hist, away=f.away_hist, referee=f.referee)
            return (b.home, b.away) if b is not None and b.home > 0 and b.away > 0 else None

        for season in (*DEV, EXAM, CONFIRM):
            fixtures, games = load_season(db, season, today)
            got, counts[season] = build_sides(fixtures, games, live_fn)
            sides.extend(got)
            del fixtures, games
    finally:
        gen.close()
    return {
        "exam": EXAM_VERSION,
        "preregistration": PREREGISTRATION,
        "seasons": {"dev": list(DEV), "exam": EXAM, "confirm": CONFIRM, "confirm_before": today.isoformat()},
        "counts": counts,
        **examine(sides, tuple(V53_R[STAT])),  # type: ignore[arg-type]
        "seconds": round(time.time() - t0, 1),
    }


_state: dict[str, Any] = {"status": "idle"}
_lock = threading.Lock()


def exam_state(start: bool = False) -> dict[str, Any]:
    with _lock:
        if start and _state.get("status") in ("idle", "failed"):
            _state.clear()
            _state.update({"status": "running", "started_at": time.time()})

            def target() -> None:
                try:
                    result = run_exam()
                    with _lock:
                        _state.update({"status": "done", "result": result, "finished_at": time.time()})
                except Exception as exc:  # noqa: BLE001
                    logger.exception("esame assenze fallito")
                    with _lock:
                        _state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name="v5-assenze-exam", daemon=True).start()
        return dict(_state)
