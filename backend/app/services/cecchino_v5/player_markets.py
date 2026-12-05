"""Esami M1b, F1, P1 (docs/v5/esami/M1B_F1_P1_PREREGISTRAZIONE.md).

- M1b: taratura logistica di M1 sulle linee alte dei tiri (2+...5+) e dei tiri in porta (2+), stimata su
  01/10-04/12/2026 e giudicata solo in avanti (partite dal 06/12/2026).
- F1: falli commessi del giocatore = quota del giocatore sui falli della squadra x falli attesi della squadra (media
  del campionato, squadra, avversaria, arbitro) x minuti attesi.
- P1: parate del portiere titolare = parate attese della sua squadra (indice delle parate, oppure tiri in porta attesi
  dell'avversaria dalla V5 x quota di parate del campionato).
Nessuna quota entra nelle probabilita'.
"""

from __future__ import annotations

import logging
import math
import random
import threading
import time
from collections import defaultdict
from datetime import date
from typing import Any

from sqlalchemy import text

from app.services.cecchino_v5.lineup_exam import SEASON_LABEL, TEST_FROM, TEST_TO, TUNE_FROM, _side_value
from app.services.cecchino_v5.player_engine import _logs, prob_at_least
from app.services.cecchino_v5.player_exam import MIN_PRIOR_MINUTES, PlayerModel, _calibration

logger = logging.getLogger(__name__)

EXAM_VERSION = "v5_m1b_f1_p1_20261205"
SEED = 20261205
BOOTSTRAP = 1000
MAX_GAP = 0.03
PLAY_FROM = 0.50
MIN_PLAY_N = 300
DISPERSIONS: tuple[float | None, ...] = (None, 8.0, 4.0, 2.0)

# --- M1b -----------------------------------------------------------------------------------------------------------
M1B_BETA = "SL0.5"
M1B_MARKETS: dict[str, tuple[str, int, float]] = {  # mercato -> (statistica, almeno k, dispersione r di M1)
    "shots_2": ("shots", 2, 8.0), "shots_3": ("shots", 3, 2.0), "shots_4": ("shots", 4, 2.0), "shots_5": ("shots", 5, 2.0),
    "sot_2": ("sot", 2, 2.0),
}
FORWARD_FROM = date(2026, 12, 6)
FORWARD_PLAY_FROM = 0.40
# parametri congelati (a, b) della taratura p' = sigma(a + b logit p)
M1B_PARAMS: dict[str, tuple[float, float]] = {  # stimati il 05/12/2026 (esame v5_m1b_f1_p1_20261205), congelati
    "shots_2": (0.15775, 0.93938), "shots_3": (0.30105, 1.09903), "shots_4": (0.1513, 1.10157), "shots_5": (-0.11999, 1.10609),
    "sot_2": (-0.2887, 0.90872),
}

# --- F1 / P1 -------------------------------------------------------------------------------------------------------
TEAM_KS = (5.0, 10.0, 20.0)
DELTAS = (0.0, 0.5, 1.0)
K_MATCHES = 3.0  # restringimento della quota del giocatore: 3 partite della squadra media
K_RATE_90 = 5.0  # riferimento A: 5 partite da 90' verso il ruolo
F1_MARKETS = {"fouls_1": 1, "fouls_2": 2, "fouls_3": 3}
P1_MARKETS = {"saves_2": 2, "saves_3": 3, "saves_4": 4, "saves_5": 5}
LEAGUE_MIN = 30  # sotto, la media del campionato userebbe la stagione intera (anche il futuro)

_lock = threading.Lock()
_state: dict[str, Any] = {"status": "idle"}
_fwd_lock = threading.Lock()
_fwd_state: dict[str, Any] = {"status": "idle"}


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x)) if x >= 0 else math.exp(x) / (1.0 + math.exp(x))


def _logit(p: float) -> float:
    p = min(1 - 1e-6, max(1e-6, p))
    return math.log(p / (1 - p))


def recalibrate(p: float, params: tuple[float, float]) -> float:
    a, b = params
    return min(1 - 1e-6, max(1e-6, _sigmoid(a + b * _logit(p))))


def fit_logistic(pairs: list[tuple[float, bool]], iters: int = 50) -> tuple[float, float]:
    """(a, b) di p' = sigma(a + b logit p) per massima verosimiglianza (Newton, piccola penalita' verso (0, 1))."""
    a, b, lam = 0.0, 1.0, 1e-3
    xs = [(_logit(p), 1.0 if y else 0.0) for p, y in pairs]
    for _ in range(iters):
        ga = gb = haa = hab = hbb = 0.0
        for x, y in xs:
            q = _sigmoid(a + b * x)
            w = q * (1 - q)
            ga += y - q
            gb += (y - q) * x
            haa += w
            hab += w * x
            hbb += w * x * x
        ga -= lam * a
        gb -= lam * (b - 1.0)
        haa += lam
        hbb += lam
        det = haa * hbb - hab * hab
        if det <= 1e-12:
            break
        da = (hbb * ga - hab * gb) / det
        db = (haa * gb - hab * ga) / det
        a, b = a + da, b + db
        if abs(da) < 1e-9 and abs(db) < 1e-9:
            break
    return round(a, 5), round(b, 5)


def _logloss(p: float, y: bool) -> float:
    return -math.log(p if y else 1.0 - p)


def _ci(per_fixture: dict[int, float]) -> list[float]:
    vals = list(per_fixture.values())
    if not vals:
        return [0.0, 0.0]
    rng = random.Random(SEED)
    means = sorted(sum(vals[rng.randrange(len(vals))] for _ in vals) / len(vals) for _ in range(BOOTSTRAP))
    return [round(means[int(0.025 * BOOTSTRAP)], 5), round(means[int(0.975 * BOOTSTRAP) - 1], 5)]


def _summary(pairs: list[tuple[float, bool, int]], play_from: float) -> dict[str, Any]:
    n = len(pairs) or 1
    play = [(p, y) for p, y, _ in pairs if p >= play_from]
    return {
        "n": len(pairs),
        "logloss": round(sum(_logloss(p, y) for p, y, _ in pairs) / n, 5),
        "calibration": _calibration([(p, y) for p, y, _ in pairs]),
        "play": {"from": play_from, "n": len(play), "p": round(sum(p for p, _ in play) / len(play), 4) if play else None,
                 "won": round(sum(1 for _, y in play if y) / len(play), 4) if play else None},
    }


def _checks(s: dict[str, Any]) -> dict[str, bool]:
    play = s["play"]
    return {
        "ece_within_3pt": s["calibration"]["ece"] <= MAX_GAP,
        "play_hits_within_3pt": play["n"] >= MIN_PLAY_N and play["won"] is not None and play["won"] >= play["p"] - MAX_GAP,
    }


# --- dati ----------------------------------------------------------------------------------------------------------


def load_data(db: Any) -> tuple[dict[int, Any], list[Any]]:
    """Partite 2026/27 finite con statistiche e righe dei giocatori (tiri, tiri in porta, falli commessi)."""
    fixtures = db.execute(
        text(
            """
            SELECT id, league_code, match_date, referee, stats_json, home_team_api_id, away_team_api_id,
                   COALESCE(home_team_history, home_team) AS home, COALESCE(away_team_history, away_team) AS away
            FROM cecchino_v4_fixtures
            WHERE season_label = :season AND status IN ('FT', 'AET', 'PEN') AND stats_json IS NOT NULL
            ORDER BY match_date, id
            """
        ),
        {"season": SEASON_LABEL},
    ).all()
    rows = db.execute(
        text(
            """
            SELECT pm.fixture_id, pm.team_api_id, pm.player_api_id, pm.position, pm.minutes, pm.started,
                   pm.shots_total, pm.shots_on, pm.fouls_committed
            FROM cecchino_v4_player_minutes pm JOIN cecchino_v4_fixtures f ON f.id = pm.fixture_id
            WHERE f.season_label = :season AND f.status IN ('FT', 'AET', 'PEN')
            """
        ),
        {"season": SEASON_LABEL},
    ).all()
    return {f.id: _plain(f) for f in fixtures}, rows


def _plain(f: Any) -> Any:
    import json
    from types import SimpleNamespace

    stats = json.loads(f.stats_json) if isinstance(f.stats_json, str) else f.stats_json
    return SimpleNamespace(id=f.id, league_code=f.league_code, match_date=f.match_date, referee=f.referee, stats_json=stats,
                           home_team_api_id=f.home_team_api_id, away_team_api_id=f.away_team_api_id, home=f.home, away=f.away)


# --- squadra: falli e parate attesi ----------------------------------------------------------------------------------


class TeamStat:
    """Indice di una statistica di squadra (falli, parate) sulle sole partite V4 della stagione."""

    def __init__(self, fixtures: dict[int, Any], stat: str) -> None:
        from app.services.cecchino_v5.model import HistMatch, _build_index, season_of

        matches = []
        for f in fixtures.values():
            h, a = _side_value(f.stats_json, "home", stat), _side_value(f.stats_json, "away", stat)
            if h is None or a is None:
                continue
            matches.append(HistMatch(f.league_code, season_of(f.match_date), f.match_date, f.home, f.away, f.referee,
                                     {stat: (h, a)}, None))
        matches.sort(key=lambda m: m.day)
        self.stat = stat
        self.idx = _build_index(matches, stat)

    def expect(self, f: Any, side: str, k: float, delta: float = 0.0) -> float | None:
        from app.services.cecchino_v5.model import _referee_factor, _strength, season_of

        means = self.idx.league_means(f.league_code, season_of(f.match_date), f.match_date)
        if means is None or means[2] < LEAGUE_MIN or means[0] <= 0 or means[1] <= 0:
            return None
        mh, ma, _ = means
        att_h, def_h, _ = _strength(self.idx.team_entries.get(f.home, []), f.match_date, k)
        att_a, def_a, _ = _strength(self.idx.team_entries.get(f.away, []), f.match_date, k)
        value = mh * att_h * def_a if side == "home" else ma * att_a * def_h
        if delta:
            value *= _referee_factor(self.idx, f.referee, f.match_date) ** delta
        return value

    def league_mean(self, f: Any, side: str) -> float | None:
        from app.services.cecchino_v5.model import season_of

        means = self.idx.league_means(f.league_code, season_of(f.match_date), f.match_date)
        if means is None or means[2] < LEAGUE_MIN:
            return None
        return means[0] if side == "home" else means[1]


class SaveRatio:
    """Quota di parate sui tiri in porta subiti, per campionato, solo dal passato."""

    def __init__(self, fixtures: dict[int, Any]) -> None:
        entries: dict[str, list[tuple[date, tuple[float, ...]]]] = defaultdict(list)
        for f in fixtures.values():
            sv_h, sv_a = _side_value(f.stats_json, "home", "saves"), _side_value(f.stats_json, "away", "saves")
            so_h, so_a = _side_value(f.stats_json, "home", "sot"), _side_value(f.stats_json, "away", "sot")
            if None in (sv_h, sv_a, so_h, so_a):
                continue
            entries[f.league_code].append((f.match_date, (sv_h + sv_a, so_h + so_a)))
        self.logs = _logs(entries, 2)

    def ratio(self, league: str, day: date) -> float | None:
        log = self.logs.get(league)
        if log is None:
            return None
        saves, sot = log.before(day)
        return saves / sot if sot >= 50 else None


# --- giocatore: quota dei falli della squadra ------------------------------------------------------------------------


class FoulShare:
    """Quota del giocatore sui falli della squadra mentre e' in campo, ristretta verso il ruolo; ritmo per 90 (A)."""

    def __init__(self, rows: list[Any], fixtures: dict[int, Any]) -> None:
        player: dict[int, list[tuple[date, tuple[float, ...]]]] = defaultdict(list)
        role: dict[tuple[str, str], list[tuple[date, tuple[float, ...]]]] = defaultdict(list)
        league: dict[str, list[tuple[date, tuple[float, ...]]]] = defaultdict(list)
        for f in fixtures.values():
            for side in ("home", "away"):
                v = _side_value(f.stats_json, side, "fouls")
                if v is not None:
                    league[f.league_code].append((f.match_date, (1.0, v)))
        for r in rows:
            f = fixtures.get(r.fixture_id)
            minutes = float(r.minutes or 0)
            if f is None or minutes <= 0:
                continue
            side = "home" if int(r.team_api_id) == int(f.home_team_api_id) else "away"
            team = _side_value(f.stats_json, side, "fouls")
            if team is None:
                continue
            pos = (r.position or "M")[:1].upper()
            vals = (minutes, float(r.fouls_committed or 0), team * minutes / 90.0)
            player[int(r.player_api_id)].append((f.match_date, vals))
            role[(f.league_code, pos)].append((f.match_date, vals))
        self.player = _logs(player, 3)
        self.role = _logs(role, 3)
        self.league = _logs(league, 2)

    def _role(self, pos: str, league: str, day: date) -> tuple[float, ...]:
        log = self.role.get((league, pos))
        return log.before(day) if log else (0.0, 0.0, 0.0)

    def share(self, player: int, pos: str, league: str, day: date) -> float:
        rm, rf, re = self._role(pos, league, day)
        role_share = rf / re if re > 0 else 0.0
        lg = self.league.get(league)
        n, total = lg.before(day) if lg else (0.0, 0.0)
        k_exp = K_MATCHES * (total / n if n > 0 else 0.0)
        pl = self.player.get(player)
        _, pf, pe = pl.before(day) if pl else (0.0, 0.0, 0.0)
        den = pe + k_exp
        return (pf + k_exp * role_share) / den if den > 0 else 0.0

    def rate90(self, player: int, pos: str, league: str, day: date) -> float:
        rm, rf, _ = self._role(pos, league, day)
        role_rate = rf / (rm / 90.0) if rm > 0 else 0.0
        pl = self.player.get(player)
        pm, pf, _ = pl.before(day) if pl else (0.0, 0.0, 0.0)
        return (pf + K_RATE_90 * role_rate) / (pm / 90.0 + K_RATE_90)


# --- campioni -------------------------------------------------------------------------------------------------------


def _starters(rows: list[Any], fixtures: dict[int, Any]) -> dict[tuple[int, int], list[Any]]:
    out: dict[tuple[int, int], list[Any]] = defaultdict(list)
    for r in rows:
        if r.started and r.fixture_id in fixtures:
            out[(r.fixture_id, int(r.team_api_id))].append(r)
    return out


def foul_samples(fixtures: dict[int, Any], rows: list[Any], model: PlayerModel, fouls: TeamStat, share: FoulShare) -> list[dict[str, Any]]:
    starters = _starters(rows, fixtures)
    out = []
    for fid, f in fixtures.items():
        day = f.match_date
        if day < TUNE_FROM or day > TEST_TO:
            continue
        for side, team in (("home", int(f.home_team_api_id)), ("away", int(f.away_team_api_id))):
            lineup = starters.get((fid, team)) or []
            if len(lineup) < 10:
                continue
            team_exp = {(k, d): fouls.expect(f, side, k, d) for k in TEAM_KS for d in DELTAS}
            if any(v is None for v in team_exp.values()):
                continue
            for r in lineup:
                pid, pos = int(r.player_api_id), (r.position or "M")[:1].upper()
                if pos == "G" or model.prior_minutes(pid, day) < MIN_PRIOR_MINUTES:
                    continue
                em = model.expected_minutes(pid, day) / 90.0
                sh = share.share(pid, pos, f.league_code, day)
                s = {"fid": fid, "part": "tune" if day < TEST_FROM else "test", "y": float(r.fouls_committed or 0),
                     "lam_A": share.rate90(pid, pos, f.league_code, day) * em}
                for (k, d), v in team_exp.items():
                    s[f"lam_S{k:g}_{d:g}"] = sh * v * em
                out.append(s)
    return out


def save_samples(fixtures: dict[int, Any], rows: list[Any], saves: TeamStat, ratio: SaveRatio, hist: Any) -> list[dict[str, Any]]:
    from app.services.cecchino_v5.playable import breakdown

    starters = _starters(rows, fixtures)
    out = []
    for fid, f in fixtures.items():
        day = f.match_date
        if day < TUNE_FROM or day > TEST_TO:
            continue
        sot = breakdown(hist, "sot", division=f.league_code, day=day, home=f.home, away=f.away, referee=f.referee)
        rr = ratio.ratio(f.league_code, day)
        for side, team, opp in (("home", int(f.home_team_api_id), "away"), ("away", int(f.away_team_api_id), "home")):
            gk = [r for r in starters.get((fid, team)) or [] if (r.position or "")[:1].upper() == "G"]
            y = _side_value(f.stats_json, side, "saves")
            base = saves.league_mean(f, side)
            s1 = {k: saves.expect(f, side, k) for k in TEAM_KS}
            if not gk or y is None or base is None or sot is None or rr is None or any(v is None for v in s1.values()):
                continue
            s = {"fid": fid, "part": "tune" if day < TEST_FROM else "test", "y": y, "lam_L": base,
                 "lam_S2": float(getattr(sot, opp)) * rr}
            for k, v in s1.items():
                s[f"lam_S1_{k:g}"] = v
            out.append(s)
    return out


def _pairs(samples: list[dict[str, Any]], lam_key: str, k: int, r: float | None) -> list[tuple[float, bool, int]]:
    return [(prob_at_least(s[lam_key], k, r), s["y"] >= k, s["fid"]) for s in samples]


def _exam_markets(samples: list[dict[str, Any]], markets: dict[str, int], variants: list[str], reference: str) -> dict[str, Any]:
    tune = [s for s in samples if s["part"] == "tune"]
    test = [s for s in samples if s["part"] == "test"]
    out: dict[str, Any] = {}
    for market, k in markets.items():
        tuning = []
        for v in variants:
            for r in DISPERSIONS:
                pairs = _pairs(tune, v, k, r)
                tuning.append({"variant": v, "dispersion": r, "logloss": round(sum(_logloss(p, y) for p, y, _ in pairs) / max(1, len(pairs)), 5)})
        best = min(tuning, key=lambda e: e["logloss"])
        chosen = _pairs(test, best["variant"], k, best["dispersion"])
        ref_best = min((e for e in tuning if e["variant"] == reference), key=lambda e: e["logloss"])
        ref = _pairs(test, reference, k, ref_best["dispersion"])
        gain: dict[int, float] = defaultdict(float)
        for (p, y, fid), (pr, _, _) in zip(chosen, ref):
            gain[fid] += _logloss(pr, y) - _logloss(p, y)
        summary = _summary(chosen, PLAY_FROM)
        checks = _checks(summary)
        out[market] = {
            "tuning_top": sorted(tuning, key=lambda e: e["logloss"])[:6],
            "chosen": {"variant": best["variant"], "dispersion": best["dispersion"]},
            "test": summary,
            "reference": {"variant": reference, "dispersion": ref_best["dispersion"], **{kk: vv for kk, vv in _summary(ref, PLAY_FROM).items() if kk != "calibration"}},
            "gain_vs_reference_ci95": _ci(gain),
            "checks": checks,
            "passed": all(checks.values()),
        }
    return out


# --- M1b: stima della taratura ----------------------------------------------------------------------------------------


def m1b_fit(samples: list[dict[str, Any]]) -> dict[str, Any]:
    from app.services.cecchino_v5.player_engine import _lam

    out: dict[str, Any] = {}
    for market, (stat, k, r) in M1B_MARKETS.items():
        pairs = [(prob_at_least(_lam(s, stat, M1B_BETA), k, r), s[f"y_{stat}"] >= k, s["fid"]) for s in samples]
        params = fit_logistic([(p, y) for p, y, _ in pairs])
        after = [(recalibrate(p, params), y, fid) for p, y, fid in pairs]
        out[market] = {"params": list(params), "n": len(pairs),
                       "before": _summary(pairs, FORWARD_PLAY_FROM), "after_in_sample": _summary(after, FORWARD_PLAY_FROM)}
    return out


def run_exam() -> dict[str, Any]:
    from app.services.audit.readonly import readonly_session
    from app.services.cecchino_v5.model import load_history
    from app.services.cecchino_v5.player_engine import ShareModel, build_samples

    t0 = time.time()
    gen = readonly_session()
    db = next(gen)
    try:
        hist = load_history(db, since=date(2021, 7, 1), with_v4=True, dynamic=True)
        fixtures, rows = load_data(db)
    finally:
        gen.close()
    model = PlayerModel(rows, fixtures)
    m1_samples = build_samples(model, ShareModel(rows, fixtures), hist)
    fouls, saves = TeamStat(fixtures, "fouls"), TeamStat(fixtures, "saves")
    f_samples = foul_samples(fixtures, rows, model, fouls, FoulShare(rows, fixtures))
    s_samples = save_samples(fixtures, rows, saves, SaveRatio(fixtures), hist)
    f_variants = ["lam_A"] + [f"lam_S{k:g}_{d:g}" for k in TEAM_KS for d in DELTAS]
    s_variants = ["lam_L", "lam_S2"] + [f"lam_S1_{k:g}" for k in TEAM_KS]
    return {
        "exam": EXAM_VERSION,
        "season": SEASON_LABEL,
        "windows": {"tune": [str(TUNE_FROM), str(TEST_FROM)], "test": [str(TEST_FROM), str(TEST_TO)], "m1b_forward_from": str(FORWARD_FROM)},
        "m1b_fit": m1b_fit(m1_samples),
        "f1": {"samples": {"tune": sum(1 for s in f_samples if s["part"] == "tune"), "test": sum(1 for s in f_samples if s["part"] == "test")},
               "markets": _exam_markets(f_samples, F1_MARKETS, f_variants, "lam_A")},
        "p1": {"samples": {"tune": sum(1 for s in s_samples if s["part"] == "tune"), "test": sum(1 for s in s_samples if s["part"] == "test")},
               "markets": _exam_markets(s_samples, P1_MARKETS, s_variants, "lam_L")},
        "seconds": round(time.time() - t0, 1),
    }


# --- M1b: giudizio in avanti ------------------------------------------------------------------------------------------


def m1b_forward() -> dict[str, Any]:
    """Partite dal 06/12/2026 con i parametri congelati: taratura, linee >= 40%, profitto alla quota Bet365."""
    from app.services.audit.readonly import readonly_session
    from app.services.cecchino_v5.model import load_history
    from app.services.cecchino_v5.player_engine import ShareModel, _lam, build_samples
    from app.services.cecchino_v5.players_live import bet365_player_odds

    if not M1B_PARAMS:
        return {"status": "parametri_non_congelati"}
    gen = readonly_session()
    db = next(gen)
    try:
        hist = load_history(db, since=date(2021, 7, 1), with_v4=True, dynamic=True)
        fixtures, rows = load_data(db)
        model = PlayerModel(rows, fixtures)
        samples = build_samples(model, ShareModel(rows, fixtures), hist, FORWARD_FROM, date(2100, 1, 1))
        odds = {fid: bet365_player_odds(db, fid)[0] for fid in {s["fid"] for s in samples}}
    finally:
        gen.close()
    out: dict[str, Any] = {}
    for market, (stat, k, r) in M1B_MARKETS.items():
        pairs, profit, staked = [], defaultdict(float), 0
        for s in samples:
            p = recalibrate(prob_at_least(_lam(s, stat, M1B_BETA), k, r), M1B_PARAMS[market])
            y = s[f"y_{stat}"] >= k
            pairs.append((p, y, s["fid"]))
            q = odds.get(s["fid"], {}).get((stat, k - 0.5, s.get("player")))
            if p >= FORWARD_PLAY_FROM and q:
                profit[s["fid"]] += (q - 1.0) if y else -1.0
                staked += 1
        summary = _summary(pairs, FORWARD_PLAY_FROM)
        ready = summary["play"]["n"] >= MIN_PLAY_N
        out[market] = {"summary": summary, "ready": ready, "checks": _checks(summary) if ready else None,
                       "bet365": {"plays": staked, "profit": round(sum(profit.values()), 2),
                                  "roi_pct": round(100 * sum(profit.values()) / staked, 2) if staked else None}}
    return {"exam": EXAM_VERSION, "forward_from": str(FORWARD_FROM), "params": M1B_PARAMS, "markets": out}


def _runner(state: dict[str, Any], lock: threading.Lock, fn: Any, name: str, start: bool) -> dict[str, Any]:
    with lock:
        if start and state.get("status") in ("idle", "failed", "done"):
            state.clear()
            state.update({"status": "running", "started_at": time.time()})

            def target() -> None:
                try:
                    result = fn()
                    with lock:
                        state.update({"status": "done", "result": result, "finished_at": time.time()})
                except Exception as exc:  # noqa: BLE001
                    logger.exception("%s fallito", name)
                    with lock:
                        state.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500]})

            threading.Thread(target=target, name=name, daemon=True).start()
        return dict(state)


def exam_state(start: bool = False) -> dict[str, Any]:
    return _runner(_state, _lock, run_exam, "v5-m1b-f1-p1", start)


def forward_state(start: bool = False) -> dict[str, Any]:
    return _runner(_fwd_state, _fwd_lock, m1b_forward, "v5-m1b-forward", start)
