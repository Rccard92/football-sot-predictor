"""Colpi scelti della V5, in prova (08/12/2026, docs/v5/esami/COLPI_SCELTI_PREREGISTRAZIONE.md).

Poche giocate sui tiri in porta di squadra: la linea dove il modello dal vivo stima fra 55% e 65% e si allontana di
almeno 8 punti dalle medie semplici di stagione. Niente e' obbligatorio: se nessuna linea passa, non c'e' nessun colpo.
Le gambe da combo sono la stessa regola su linee piu' probabili (68-78%, almeno 5 punti).

Non sostituisce la scheda per mercato e non entra nella sua prova. Non usa Diario ne' Progressioni.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.services.cecchino_v5.constants import (
    COLPI_PREFIXES as PREFIXES,
    COLPI_SHOWN_STATUSES,
    COLPO_PREFIX,
    CONS_EDGE,
    CONS_Z,
    GAMBA_PREFIX,
    PLAYABLE_R,
    STATUS_COLPO,
    STATUS_COLPO_OSS,
    STATUS_GAMBA,
    STATUS_GAMBA_OSS,
    V53_R,
)
from app.services.cecchino_v5.rosa_exam import LEG_BAND, LEG_MIN, MIN_TEAM_MATCHES, SEASON_LABEL, THESIS_BAND, THESIS_MIN, Fx, State

COLPI_FROM = date(2026, 12, 8)
STAT = "sot"
STAT_WORD = "tiri in porta"
KIND_COLPO, KIND_GAMBA = "colpo", "gamba"
SIDE_KEY = {"total": "tot", "home": "casa", "away": "osp"}
SIDES = ("total", "home", "away")
TRIAL_N = 150
TRIAL_TOL = 0.03
STATE_TRIAL, STATE_OK, STATE_BAD = "in_prova", "reggono", "non_reggono"
# Soglia per essere MOSTRATI (08/12/2026, prima del primo sigillo): con il modello dal vivo 8 punti di distanza dalle
# medie escono in quasi ogni partita. Si mostrano solo le distanze forti; le altre si sigillano come osservate.
SHOW_MIN = {KIND_COLPO: 0.12, KIND_GAMBA: 0.08}
OBSERVED_STATUS = {KIND_COLPO: STATUS_COLPO_OSS, KIND_GAMBA: STATUS_GAMBA_OSS}
RULES = (  # (tipo, prefisso, stato, fascia di probabilita', tesi minima)
    (KIND_COLPO, COLPO_PREFIX, STATUS_COLPO, THESIS_BAND, THESIS_MIN),
    (KIND_GAMBA, GAMBA_PREFIX, STATUS_GAMBA, LEG_BAND, LEG_MIN),
)


def specialist_key(kind: str, side: str) -> str:
    return f"{COLPO_PREFIX if kind == KIND_COLPO else GAMBA_PREFIX}porta_{SIDE_KEY[side]}"


def is_colpo(specialist: str | None) -> bool:
    return bool(specialist) and str(specialist).startswith(PREFIXES)


def kind_of(specialist: str) -> str:
    return KIND_COLPO if specialist.startswith(COLPO_PREFIX) else KIND_GAMBA


def is_shown(play: Any) -> bool:
    """Colpo o gamba mostrati (distanza forte); gli osservati si misurano soltanto."""
    return is_colpo(getattr(play, "specialist", None)) and getattr(play, "status", None) in COLPI_SHOWN_STATUSES


@dataclass
class Colpo:
    kind: str
    side: str
    line: float
    direction: str
    probability: float  # stima del modello, senza taratura a fasce
    p_season: float  # cosa dicono le medie di stagione sulla stessa linea
    expected: float
    expected_season: float
    reasons: list[str]

    @property
    def thesis(self) -> float:
        return self.probability - self.p_season

    @property
    def shown(self) -> bool:
        return self.thesis >= SHOW_MIN[self.kind]

    @property
    def market_key(self) -> str:
        return f"STAT:{STAT}:{self.side}:{self.direction}:{self.line:.1f}"

    @property
    def min_quota(self) -> float:
        return round(CONS_EDGE / self.probability, 2)

    def legs(self) -> dict[str, Any]:
        return {
            "kind": self.kind, "shown": self.shown, "side": self.side, "line": self.line, "direction": self.direction,
            "p_season": round(self.p_season, 4), "thesis": round(self.thesis, 4), "min_quota": self.min_quota,
            "expected_season": round(self.expected_season, 2), "reasons": self.reasons,
        }


# --- medie di stagione --------------------------------------------------------------------------------------------------
def season_state(db: Session, before: date) -> State:
    """Medie di campionato e numeri di stagione delle squadre con le partite finite prima del giorno."""
    state = State()
    for r in db.execute(
        text(
            """
            SELECT id, league_code, match_date, home_team_api_id, away_team_api_id, stats_json
            FROM cecchino_v4_fixtures
            WHERE season_label = :season AND status IN ('FT', 'AET', 'PEN') AND stats_json IS NOT NULL AND match_date < :before
            ORDER BY match_date, id
            """
        ),
        {"season": SEASON_LABEL, "before": before},
    ).all():
        stats = r.stats_json if isinstance(r.stats_json, dict) else {}
        try:
            values = {STAT: (float((stats.get("home") or {})[STAT]), float((stats.get("away") or {})[STAT]))}
        except (KeyError, TypeError, ValueError):
            continue
        state.update(Fx(int(r.id), str(r.league_code), r.match_date, int(r.home_team_api_id), int(r.away_team_api_id), "", "", None, None, None, values), [])
    return state


# --- motivo scritto --------------------------------------------------------------------------------------------------------
def _fmt(x: float, digits: int = 1) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def _vs(model: float, season: float) -> str:
    return f"{_fmt(model, 2)} contro {_fmt(season, 2)}"


def side_drivers(team: str, opponent: str, league: tuple[float, float], att: tuple[float, float], dfc: tuple[float, float]) -> list[tuple[float, str]]:
    """Da dove viene la differenza fra modello e medie per i tiri in porta di una squadra: (peso, frase). Ogni coppia e'
    (modello, medie di stagione); 1,00 = la media del campionato."""
    out = []
    for (m, s), up, down in (
        (att, f"il modello valuta l'attacco del {team} più di quanto dicono le medie di quest'anno",
         f"il modello valuta l'attacco del {team} meno di quanto dicono le medie di quest'anno"),
        (dfc, f"per il modello la difesa del {opponent} concede più di quanto dicono le sue medie",
         f"per il modello la difesa del {opponent} concede meno di quanto dicono le sue medie"),
    ):
        if m > 0 and s > 0:
            gap = math.log(m / s)
            out.append((abs(gap), f"{up if gap > 0 else down} ({_vs(m, s)}, con 1,00 = media del campionato)"))
    if league[0] > 0 and league[1] > 0:
        gap = math.log(league[0] / league[1])
        out.append((abs(gap), f"la media del campionato usata dal modello è {'più alta' if gap > 0 else 'più bassa'} di quella di quest'anno ({_vs(*league)})"))
    return out


def reasons(f: Any, side: str, b: Any, state: State, season: tuple[float, float], lm: tuple[float, float]) -> list[str]:
    """Tre righe: i due numeri a confronto e le due differenze che pesano di piu'."""
    mu_model = {"total": b.home + b.away, "home": b.home, "away": b.away}[side]
    mu_season = {"total": season[0] + season[1], "home": season[0], "away": season[1]}[side]
    who = {"total": "in totale", "home": f"per {f.home_team}", "away": f"per {f.away_team}"}[side]
    drivers: list[tuple[float, str]] = []
    if side in ("total", "home"):
        drivers += side_drivers(f.home_team, f.away_team, (b.league_home, lm[0]), (b.att_home, state.attack(int(f.home_team_api_id), STAT)),
                                (b.def_away, state.defence(int(f.away_team_api_id), STAT)))
    if side in ("total", "away"):
        drivers += side_drivers(f.away_team, f.home_team, (b.league_away, lm[1]), (b.att_away, state.attack(int(f.away_team_api_id), STAT)),
                                (b.def_home, state.defence(int(f.home_team_api_id), STAT)))
    drivers.sort(key=lambda x: x[0], reverse=True)
    return [f"Il modello si aspetta {_fmt(mu_model)} {STAT_WORD} {who}, le medie di stagione {_fmt(mu_season)}."] + [
        text_[0].upper() + text_[1:] + "." for gap, text_ in drivers[:2] if gap >= 0.02
    ]


# --- regola ------------------------------------------------------------------------------------------------------------------
def best_line(p_model: dict[tuple[float, str], float], p_season: dict[tuple[float, str], float], band: tuple[float, float], minimum: float):
    """La linea nella fascia dove il modello si allontana di piu' dalle medie, se la distanza basta; altrimenti None."""
    best = None
    for key, p in p_model.items():
        if band[0] <= p <= band[1]:
            gap = p - p_season[key]
            if best is None or gap > best[1]:
                best = (key, gap)
    return best if best is not None and best[1] >= minimum else None


def fixture_colpi(hist: Any, state: State, f: Any) -> list[Colpo]:
    """Colpi e gambe della partita secondo la regola dichiarata. Lista vuota e' una risposta valida."""
    from app.services.cecchino_v5 import fase2_exam as f2
    from app.services.cecchino_v5.playable import team_breakdown
    from app.services.cecchino_v5.v53_live import MODEL_V53

    if not f.home_team_history or not f.away_team_history:
        return []
    home_id, away_id = int(f.home_team_api_id), int(f.away_team_api_id)
    if state.team_n[home_id] < MIN_TEAM_MATCHES or state.team_n[away_id] < MIN_TEAM_MATCHES:
        return []
    fx = Fx(int(f.id), str(f.league_code), f.match_date, home_id, away_id, f.home_team, f.away_team, None, None, None, {})
    season = state.season_expect(fx, STAT)
    lm = state.league_means(fx.league, STAT)
    b = team_breakdown(hist, STAT, division=f.league_code, day=f.match_date, home=f.home_team_history, away=f.away_team_history, referee=f.referee)
    if season is None or lm is None or b is None:
        return []
    r_team, r_total = V53_R[STAT] if b.model == MODEL_V53 else PLAYABLE_R[STAT]
    mu_model = {"total": b.home + b.away, "home": b.home, "away": b.away}
    mu_season = {"total": season[0] + season[1], "home": season[0], "away": season[1]}
    out: list[Colpo] = []
    for side in SIDES:
        r = r_total if side == "total" else r_team
        lines = f2.all_lines(STAT, side)
        pm, ps = f2.line_probs(mu_model[side], r, lines), f2.line_probs(mu_season[side], r, lines)
        why: list[str] | None = None
        for kind, _prefix, _status, band, minimum in RULES:
            hit = best_line(pm, ps, band, minimum)
            if hit is None:
                continue
            (line, direction), _gap = hit
            if why is None:
                why = reasons(f, side, b, state, season, lm)
            out.append(Colpo(kind, side, line, direction, round(pm[(line, direction)], 4), ps[(line, direction)], mu_model[side], mu_season[side], why))
    return out


# --- lettura: card della partita, elenco del giorno, prova -----------------------------------------------------------------
def play_dict(
    p: Any, found: dict[str, Any] | None = None, analyst: dict[str, Any] | None = None, report: dict[str, Any] | None = None
) -> dict[str, Any]:
    from app.services.cecchino_v5.bet365_markets import where_of_play
    from app.services.cecchino_v5.quota_check import safe_safer_line

    legs = p.legs_json if isinstance(p.legs_json, dict) else {}
    return {
        "bet365_report": report, "bet365_where": where_of_play(p),
        "safer": safe_safer_line(p),  # linea piu' sicura per la spia «quota molto alta» (quota_check.py)
        "play_id": int(p.id), "kind": kind_of(p.specialist), "label": p.label, "market_key": p.market_key,
        "probability": p.probability, "p_season": legs.get("p_season"), "thesis": legs.get("thesis"),
        "expected": p.expected, "expected_season": legs.get("expected_season"), "min_quota": legs.get("min_quota") or p.quota,
        "reasons": legs.get("reasons") or [], "result": p.result, "found": found, "analyst": analyst,
    }


def fixture_block(db: Session, plays: list[Any]) -> dict[str, Any] | None:
    """Colpi e gambe gia' sigillati di una partita, per la card (None se non ce ne sono)."""
    mine = [p for p in plays if is_shown(p)]
    if not mine:
        return None
    from app.services.cecchino_v5.bet365_markets import safe_reports
    from app.services.cecchino_v5.scheda import analyst_verdicts, found_quotes

    ids = [int(p.id) for p in mine]
    found, analyst, reports = found_quotes(db, ids), analyst_verdicts(db, ids), safe_reports(db, ids)
    rows = [play_dict(p, found.get(int(p.id)), analyst.get(int(p.id)), reports.get(int(p.id))) for p in mine]
    return {"colpi": [r for r in rows if r["kind"] == KIND_COLPO], "gambe": [r for r in rows if r["kind"] == KIND_GAMBA], "trial": trial(db)}


def _wilson_low(won: int, n: int) -> float:
    from app.services.cecchino_v5.scheda import wilson

    return wilson(won, n, CONS_Z)[0]


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """rows = giocate chiuse: won, probability, p_season, found (quota trovata o None)."""
    n = len(rows)
    out: dict[str, Any] = {"state": STATE_TRIAL, "n": n, "needed": TRIAL_N, "won": 0, "hit": None, "p_model": None, "p_season": None,
                           "hit_low": None, "with_found_quota": 0, "profit_found": None}
    if not n:
        return out
    won = sum(1 for r in rows if r["won"])
    hit, p_model = won / n, sum(r["probability"] for r in rows) / n
    p_season = sum(r["p_season"] for r in rows) / n
    low = _wilson_low(won, n)
    quoted = [r for r in rows if r.get("found")]
    profit = sum((float(r["found"]) - 1.0) if r["won"] else -1.0 for r in quoted) / len(quoted) if quoted else None
    state = STATE_TRIAL
    if n >= TRIAL_N:
        state = STATE_OK if hit >= p_model - TRIAL_TOL and low > p_season else STATE_BAD
    out.update(state=state, won=won, hit=round(hit, 4), p_model=round(p_model, 4), p_season=round(p_season, 4), hit_low=round(low, 4),
               with_found_quota=len(quoted), profit_found=round(profit, 4) if profit is not None else None)
    return out


def trial(db: Session) -> dict[str, Any]:
    """Stato della prova dei colpi e, a parte, delle gambe: il giudizio e' sui mostrati; `tutti` comprende anche gli
    osservati sotto la soglia, per vedere se la soglia e' messa bene."""
    from app.models.cecchino_v5 import CecchinoV5Play
    from app.services.cecchino_v5.scheda import found_quotes

    plays = [
        p for p in db.execute(
            select(CecchinoV5Play).where(CecchinoV5Play.day >= COLPI_FROM, CecchinoV5Play.result.in_(("vinta", "persa")))
        ).scalars()
        if is_colpo(p.specialist)
    ]
    found = found_quotes(db, [int(p.id) for p in plays])
    rows: dict[str, list[dict[str, Any]]] = {KIND_COLPO: [], KIND_GAMBA: []}
    shown: dict[str, list[dict[str, Any]]] = {KIND_COLPO: [], KIND_GAMBA: []}
    for p in plays:
        legs = p.legs_json if isinstance(p.legs_json, dict) else {}
        if legs.get("p_season") is None:
            continue
        row = {
            "won": p.result == "vinta", "probability": float(p.probability), "p_season": float(legs["p_season"]),
            "found": (found.get(int(p.id)) or {}).get("quota"),
        }
        rows[kind_of(p.specialist)].append(row)
        if is_shown(p):
            shown[kind_of(p.specialist)].append(row)
    return {"colpi": summarize(shown[KIND_COLPO]), "gambe": summarize(shown[KIND_GAMBA]),
            "tutti": {"colpi": summarize(rows[KIND_COLPO]), "gambe": summarize(rows[KIND_GAMBA])},
            "show_min": SHOW_MIN, "from": COLPI_FROM.isoformat(), "doc": "docs/v5/esami/COLPI_SCELTI_PREREGISTRAZIONE.md"}


def day_list(db: Session, day: date) -> dict[str, Any]:
    """Colpi e gambe sigillati del giorno, partita per partita. Un giorno senza colpi e' normale."""
    from app.models.cecchino_v4 import CecchinoV4Fixture
    from app.models.cecchino_v5 import CecchinoV5Play
    from app.services.cecchino_v5.scheda import analyst_verdicts, found_quotes

    pairs = [
        (p, f) for p, f in db.execute(
            select(CecchinoV5Play, CecchinoV4Fixture).join(CecchinoV4Fixture, CecchinoV4Fixture.id == CecchinoV5Play.fixture_id)
            .where(CecchinoV5Play.day == day).order_by(CecchinoV4Fixture.kickoff_at, CecchinoV5Play.id)
        ).all()
        if is_colpo(p.specialist)
    ]
    observed = sum(1 for p, _ in pairs if not is_shown(p))
    pairs = [(p, f) for p, f in pairs if is_shown(p)]
    ids = [int(p.id) for p, _ in pairs]
    found, analyst = found_quotes(db, ids), analyst_verdicts(db, ids)
    fixtures: dict[int, dict[str, Any]] = {}
    for p, f in pairs:
        row = fixtures.setdefault(int(f.id), {
            "fixture_id": int(f.id), "match": f"{f.home_team} - {f.away_team}", "competition": f.competition,
            "kickoff_at": f.kickoff_at.isoformat() if f.kickoff_at else None, "colpi": [], "gambe": [],
        })
        row["colpi" if kind_of(p.specialist) == KIND_COLPO else "gambe"].append(play_dict(p, found.get(int(p.id)), analyst.get(int(p.id))))
    rows = list(fixtures.values())
    return {
        "day": day.isoformat(),
        "rules": {"stat": STAT, "colpo": {"band": list(THESIS_BAND), "thesis": THESIS_MIN}, "gamba": {"band": list(LEG_BAND), "thesis": LEG_MIN},
                  "show_min": SHOW_MIN, "note": "Niente e' obbligatorio: un giorno senza colpi e' una risposta valida."},
        "colpi": sum(len(r["colpi"]) for r in rows), "gambe": sum(len(r["gambe"]) for r in rows), "osservati_non_mostrati": observed,
        "fixtures_with_two_or_more_gambe": sum(1 for r in rows if len(r["gambe"]) >= 2),
        "trial": trial(db),
        "fixtures": rows,
    }


def preview(db: Session, day: date) -> dict[str, Any]:
    """Cosa darebbe la regola adesso sulle partite del giorno, senza sigillare niente: serve a controllare il calcolo.
    I colpi veri sono solo quelli sigillati con la lista (`day_list`)."""
    from app.models.cecchino_v4 import CecchinoV4Fixture
    from app.services.cecchino_v5.fixture_view import cached_history

    fixtures = list(db.execute(select(CecchinoV4Fixture).where(CecchinoV4Fixture.match_date == day).order_by(CecchinoV4Fixture.kickoff_at)).scalars())
    hist, state = cached_history(db), season_state(db, day)
    rows, errors = [], []
    for f in fixtures:
        try:
            found = fixture_colpi(hist, state, f)
        except Exception as exc:  # noqa: BLE001 - l'anteprima deve dire quale partita non si calcola
            errors.append(f"{f.id}: {exc.__class__.__name__}: {exc}"[:200])
            continue
        for x in found:
            rows.append({
                "fixture_id": int(f.id), "match": f"{f.home_team} - {f.away_team}", "competition": f.competition, "kind": x.kind, "shown": x.shown,
                "market_key": x.market_key, "probability": x.probability, "p_season": round(x.p_season, 4), "thesis": round(x.thesis, 4),
                "expected": round(x.expected, 2), "expected_season": round(x.expected_season, 2), "min_quota": x.min_quota, "reasons": x.reasons,
            })
    return {
        "day": day.isoformat(), "sealed": False, "note": "Anteprima del calcolo, non sigillata: i colpi veri sono quelli della lista.",
        "fixtures": len(fixtures),
        "colpi": sum(1 for r in rows if r["kind"] == KIND_COLPO and r["shown"]), "gambe": sum(1 for r in rows if r["kind"] == KIND_GAMBA and r["shown"]),
        "osservati_non_mostrati": sum(1 for r in rows if not r["shown"]),
        "errors": errors, "rows": rows,
    }
