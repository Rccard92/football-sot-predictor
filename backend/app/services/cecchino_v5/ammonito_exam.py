"""Esame «giocatore ammonito» v1 (docs/v5/esami/AMMONITO_PREREGISTRAZIONE.md). Sola lettura, sul server, una volta sola.

Per ogni titolare di una partita finita: probabilita' di prendere un cartellino dal tasso del giocatore (B), e dal
tasso per i fattori arbitro, avversaria e campo (M). Le stagioni passate pesano meno (1 / 0,5 / 0,25); i due pesi
k e c si scelgono sullo sviluppo e si giudica sul 2025/26 con la conferma sul 2026/27. Un passaggio solo, giorno per
giorno: ogni stima vede solo i giorni prima. Nessuna quota entra nel calcolo.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.services.cecchino_v5.model import referee_key

logger = logging.getLogger(__name__)

EXAM_VERSION = "v5_ammonito_exam_20261219"
PREREGISTRATION = "docs/v5/esami/AMMONITO_PREREGISTRAZIONE.md"
WARMUP = ("2021/2022",)
DEV = ("2022/2023", "2023/2024", "2024/2025")
EXAM = "2025/2026"
CONFIRM = "2026/2027"
SEASON_WEIGHTS = (1.0, 0.5, 0.25)  # stagione in corso, precedente, quella prima
K_GRID = (5, 10, 20)
C_GRID = (10, 30, 100)
DEFAULT_KC = (10, 30)  # solo se lo sviluppo e' vuoto (prove)
LEAGUE_MIN = 200.0  # titolari pesati sotto cui la base del campionato non c'e' ancora
P_MIN, P_MAX = 0.005, 0.95
Z90 = 1.2816
BIN_EDGES = (0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50, 1.01)
BIN_MIN = 1000
CAL_TOTAL, CAL_BIN = 0.01, 0.03
HIGH = (0.30, 0.35, 0.40)
ROME = ZoneInfo("Europe/Rome")


@dataclass
class Starter:
    pid: int
    team: int
    home: bool
    booked: bool


@dataclass
class Match:
    id: int
    league: str
    season: int
    label: str
    day: date
    home_id: int
    away_id: int
    referee: str | None
    starters: list[Starter] = field(default_factory=list)


def season_int(label: str) -> int:
    return int(str(label)[:4])


# --- contatori pesati per stagione -----------------------------------------------------------------------------------
Store = dict[Any, dict[int, list[float]]]


def add(store: Store, key: Any, season: int, a: float, b: float) -> None:
    s = store.setdefault(key, {}).setdefault(season, [0.0, 0.0])
    s[0] += a
    s[1] += b


def weighted(store: Store, key: Any, season: int) -> tuple[float, float]:
    a = b = 0.0
    for s, (x, y) in (store.get(key) or {}).items():
        age = season - s
        if 0 <= age < len(SEASON_WEIGHTS):
            w = SEASON_WEIGHTS[age]
            a += w * x
            b += w * y
    return a, b


def clip(p: float) -> float:
    return min(P_MAX, max(P_MIN, p))


def logloss(p: float, y: bool) -> float:
    p = clip(p)
    return -math.log(p if y else 1.0 - p)


class State:
    """Storia vista fin qui: giocatori, campionati, arbitri, avversarie, campo."""

    def __init__(self) -> None:
        self.player: Store = {}
        self.league: Store = {}
        self.ref: Store = {}
        self.opp: Store = {}
        self.venue: Store = {}

    def base(self, league: str, season: int) -> float | None:
        a, b = weighted(self.league, league, season)
        return a / b if b >= LEAGUE_MIN else None

    def _factor(self, store: Store, key: Any, season: int, c: float) -> float:
        o, e = weighted(store, key, season)
        return (o + c) / (e + c)

    def ref_key(self, m: Match) -> tuple[str, str] | None:
        k = referee_key(m.referee)
        return (m.league, k) if k else None

    def predict(self, m: Match, s: Starter, k: float, c: float) -> tuple[float, float, float] | None:
        """(L, B, M) per un titolare; None se il campionato non ha ancora storia."""
        L = self.base(m.league, m.season)
        if L is None:
            return None
        a, n = weighted(self.player, s.pid, m.season)
        pb = (a + k * L) / (n + k)
        rk = self.ref_key(m)
        f_ref = self._factor(self.ref, rk, m.season, c) if rk else 1.0
        opponent = m.away_id if s.home else m.home_id
        f_opp = self._factor(self.opp, opponent, m.season, c)
        f_ven = self._factor(self.venue, (m.league, s.home), m.season, c)
        return L, pb, clip(pb * f_ref * f_opp * f_ven)

    def update(self, m: Match) -> None:
        L = self.base(m.league, m.season)
        if L is None:  # inizio della storia: la base e' la partita stessa
            L = sum(s.booked for s in m.starters) / max(1, len(m.starters))
        rk = self.ref_key(m)
        for s in m.starters:
            y = 1.0 if s.booked else 0.0
            add(self.player, s.pid, m.season, y, 1.0)
            add(self.league, m.league, m.season, y, 1.0)
            if rk:
                add(self.ref, rk, m.season, y, L)
            add(self.opp, m.away_id if s.home else m.home_id, m.season, y, L)
            add(self.venue, (m.league, s.home), m.season, y, L)


# --- misure -------------------------------------------------------------------------------------------------------------
def clustered(rows: Iterable[tuple[int, float]]) -> dict[str, Any]:
    """Media per titolare di una differenza sommata per partita, con forbice a una coda al 90% per partita.
    rows: (titolari della partita, somma della differenza)."""
    rows = [(n, d) for n, d in rows if n > 0]
    n_tot = sum(n for n, _ in rows)
    if len(rows) < 2 or n_tot <= 0:
        return {"partite": len(rows), "titolari": n_tot, "media": None, "lo90": None}
    mean = sum(d for _, d in rows) / n_tot
    var = sum((d - mean * n) ** 2 for n, d in rows) * len(rows) / (len(rows) - 1)
    se = math.sqrt(var) / n_tot
    return {"partite": len(rows), "titolari": n_tot, "media": round(mean, 6), "lo90": round(mean - Z90 * se, 6), "se": round(se, 6)}


class SeasonScore:
    """Accumulatori di una stagione giudicata (esame o conferma)."""

    def __init__(self) -> None:
        self.fixtures: list[tuple[int, float, float, float]] = []  # (titolari, ll L, ll B, ll M) per partita
        self.bins = [[0, 0.0, 0.0] for _ in BIN_EDGES]  # titolari, somma p, ammoniti
        self.total = [0, 0.0, 0.0]
        self.high = {t: [0, 0.0, 0.0] for t in HIGH}

    def add_fixture(self, preds: list[tuple[float, float, float, bool]]) -> None:
        if not preds:
            return
        self.fixtures.append((len(preds), sum(logloss(p[0], p[3]) for p in preds), sum(logloss(p[1], p[3]) for p in preds),
                              sum(logloss(p[2], p[3]) for p in preds)))
        for _, _, pm, y in preds:
            i = next(j for j, edge in enumerate(BIN_EDGES) if pm < edge)
            for acc in (self.bins[i], self.total):
                acc[0] += 1
                acc[1] += pm
                acc[2] += 1.0 if y else 0.0
            for t in HIGH:
                if pm >= t:
                    self.high[t][0] += 1
                    self.high[t][1] += pm
                    self.high[t][2] += 1.0 if y else 0.0

    def report(self) -> dict[str, Any]:
        n = self.total[0]
        lows = (0.0,) + BIN_EDGES[:-1]
        bins = []
        for (lo, hi), (k, sp, sy) in zip(zip(lows, BIN_EDGES), self.bins):
            bins.append({"fascia": f"{lo:.2f}-{min(hi, 1.0):.2f}", "titolari": k, "stimata": _r(sp / k) if k else None,
                         "reale": _r(sy / k) if k else None, "scarto": _r(sy / k - sp / k) if k else None})
        return {
            "titolari": n,
            "partite": len(self.fixtures),
            "logloss": {name: _r(sum(f[i] for f in self.fixtures) / n, 5) if n else None for i, name in ((1, "L"), (2, "B"), (3, "M"))},
            "B_meno_M": clustered((f[0], f[2] - f[3]) for f in self.fixtures),
            "L_meno_B": clustered((f[0], f[1] - f[2]) for f in self.fixtures),
            "taratura": {"stimata": _r(self.total[1] / n) if n else None, "reale": _r(self.total[2] / n) if n else None,
                         "scarto": _r((self.total[2] - self.total[1]) / n) if n else None, "fasce": bins},
            "sopra_soglia": {f"{t:.2f}": {"titolari": v[0], "stimata": _r(v[1] / v[0]) if v[0] else None,
                                          "reale": _r(v[2] / v[0]) if v[0] else None} for t, v in self.high.items()},
        }


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else round(float(x), nd)


def calibration_ok(rep: dict[str, Any]) -> tuple[bool, list[str]]:
    why: list[str] = []
    gap = rep["taratura"]["scarto"]
    if gap is None or abs(gap) > CAL_TOTAL:
        why.append(f"taratura generale: scarto {gap} oltre {CAL_TOTAL}")
    for b in rep["taratura"]["fasce"]:
        if b["titolari"] >= BIN_MIN and abs(b["scarto"]) > CAL_BIN:
            why.append(f"fascia {b['fascia']}: scarto {b['scarto']} oltre {CAL_BIN}")
    return not why, why


def verdict(exam: dict[str, Any], confirm: dict[str, Any]) -> dict[str, Any]:
    why: list[str] = []
    for name, rep in (("esame", exam), ("conferma", confirm)):
        lo = rep["B_meno_M"]["lo90"]
        if lo is None or lo <= 0:
            why.append(f"{name}: B meno M con limite basso {lo}, non sopra 0")
    ok, cal = calibration_ok(exam)
    why += [f"esame, {w}" for w in cal]
    return {"passa": not why, "motivi": why}


# --- il passaggio ------------------------------------------------------------------------------------------------------
def run_matches(seasons: Iterable[tuple[str, list[Match]]]) -> dict[str, Any]:
    """Un passaggio giorno per giorno su stagioni gia' in ordine. Sviluppo: log-loss di M per ogni (k, c); alla prima
    partita dell'esame si fissa la coppia migliore; esame e conferma: misure complete con quella coppia."""
    st = State()
    dev: dict[tuple[int, int], list[float]] = {(k, c): [0.0, 0.0] for k in K_GRID for c in C_GRID}
    chosen: tuple[int, int] | None = None
    scores = {EXAM: SeasonScore(), CONFIRM: SeasonScore()}
    counts: dict[str, int] = defaultdict(int)
    for label, matches in seasons:
        by_day: dict[date, list[Match]] = defaultdict(list)
        for m in matches:
            by_day[m.day].append(m)
        if label in scores and chosen is None:
            done = {kc: v for kc, v in dev.items() if v[1] > 0}
            chosen = min(done, key=lambda kc: done[kc][0] / done[kc][1]) if done else DEFAULT_KC
        for day in sorted(by_day):
            for m in by_day[day]:
                counts[f"partite {label}"] += 1
                if label in DEV:
                    for s in m.starters:
                        for (k, c), acc in dev.items():
                            got = st.predict(m, s, k, c)
                            if got is not None:
                                acc[0] += logloss(got[2], s.booked)
                                acc[1] += 1
                elif label in scores:
                    k, c = chosen  # type: ignore[misc]
                    preds = []
                    for s in m.starters:
                        got = st.predict(m, s, k, c)
                        if got is not None:
                            preds.append((*got, s.booked))
                    scores[label].add_fixture(preds)
            for m in by_day[day]:
                st.update(m)
    chosen = chosen or DEFAULT_KC
    exam, confirm = scores[EXAM].report(), scores[CONFIRM].report()
    return {
        "scelta": {"k": chosen[0], "c": chosen[1],
                   "sviluppo": [{"k": k, "c": c, "logloss_M": _r(v[0] / v[1], 5) if v[1] else None, "titolari": int(v[1])}
                                for (k, c), v in sorted(dev.items())]},
        "esame": exam,
        "conferma": confirm,
        "giudizio": verdict(exam, confirm),
        "conteggi": dict(counts),
    }


def load_season(db: Any, label: str, before: date) -> list[Match]:
    """Partite finite della stagione con i titolari; dentro solo le partite con i cartellini dei giocatori."""
    params = {"season": label, "before": before}
    fixtures: dict[int, Match] = {}
    for r in db.execute(text(
        """
        SELECT id, league_code, match_date, home_team_api_id, away_team_api_id, referee
        FROM cecchino_v4_fixtures
        WHERE season_label = :season AND status IN ('FT', 'AET', 'PEN') AND match_date < :before
          AND home_team_api_id IS NOT NULL AND away_team_api_id IS NOT NULL
        ORDER BY match_date, id
        """
    ), params):
        fixtures[int(r.id)] = Match(int(r.id), str(r.league_code), season_int(label), label, r.match_date,
                                    int(r.home_team_api_id), int(r.away_team_api_id), r.referee)
    with_cards: set[int] = set()
    for r in db.execute(text(
        """
        SELECT pm.fixture_id, pm.team_api_id, pm.player_api_id, pm.yellow, pm.red
        FROM cecchino_v4_player_minutes pm JOIN cecchino_v4_fixtures f ON f.id = pm.fixture_id
        WHERE f.season_label = :season AND f.status IN ('FT', 'AET', 'PEN') AND f.match_date < :before AND pm.started IS TRUE
        """
    ), params):
        m = fixtures.get(int(r.fixture_id))
        if m is None or r.team_api_id is None or r.player_api_id is None:
            continue
        team = int(r.team_api_id)
        if team not in (m.home_id, m.away_id):
            continue
        if r.yellow is not None or r.red is not None:
            with_cards.add(m.id)
        m.starters.append(Starter(int(r.player_api_id), team, team == m.home_id, bool((r.yellow or 0) > 0 or (r.red or 0) > 0)))
    return [m for m in fixtures.values() if m.id in with_cards and m.starters]


def run_exam(today: date | None = None) -> dict[str, Any]:
    from app.services.audit.readonly import readonly_session

    t0 = time.time()
    today = today or datetime.now(ROME).date()
    gen = readonly_session()
    db = next(gen)

    def seasons():
        for label in (*WARMUP, *DEV, EXAM, CONFIRM):
            yield label, load_season(db, label, today)

    try:
        out = run_matches(seasons())
    finally:
        gen.close()
    return {
        "exam": EXAM_VERSION,
        "preregistration": PREREGISTRATION,
        "seasons": {"warmup": list(WARMUP), "dev": list(DEV), "exam": EXAM, "confirm": CONFIRM, "confirm_before": today.isoformat()},
        **out,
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
                    logger.exception("esame giocatore ammonito fallito")
                    with _lock:
                        _state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name="v5-ammonito-exam", daemon=True).start()
        return dict(_state)
