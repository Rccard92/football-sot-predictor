"""Scheda V5 di una partita di Cecchino Today (dettaglio partita, accanto a V2, V2.5 e V3).

Mostra cosa vede ogni specialista: valori attesi, probabilita' delle linee principali (senza quote), poi le quote
lette dalla V4 e le linee che passerebbero la regola di decisione, e le giocate gia' in lista sigillata.
Solo lettura: non crea giocate (le crea il passo "v5" dei job V4, docs/v5/LIVE_REGOLE.md).
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.models.cecchino_v4 import CecchinoV4Fixture, CecchinoV4Prediction
from app.models.cecchino_v5 import CecchinoV5Play
from app.services.cecchino_v4.selection.labels import market_label
from app.services.cecchino_v5.constants import (
    COMBO_KEYS,
    CONS_PREFIX,
    MIN_EDGE,
    PLAYABLE_EXAM_HIT,
    PLAYABLE_MIN_QUOTA,
    PLAYABLE_STATS,
    PLAYABLE_THRESHOLD,
    SPECIALIST_LABELS,
    STAT_MAX_QUOTA,
    STAT_MIN_QUOTA,
    STAT_PRUDENCE,
    STAT_SPECIALISTS,
    STATUS_OBSERVATION,
    VALID_LINES,
    VALORE_KEY,
    VALORE_LABEL,
    VALORE_MARKETS,
    VALORE_MAX_QUOTA,
    VALORE_MIN_QUOTA,
    VERSION,
    StatSpecialist,
)
from app.services.cecchino_v5.model import History, expected_counts, nb_prob_over
from app.services.cecchino_v5.v53_live import load_live_history, uses_v53
from app.services.cecchino_v5.pipeline import (
    BOOKMAKER_NAMES,
    Candidate,
    _best_quota,
    latest_pre_odds,
    stat_candidates,
    valore_candidates,
    valore_probability,
)

logger = logging.getLogger(__name__)
ROME = ZoneInfo("Europe/Rome")
HISTORY_TTL_SECONDS = 6 * 3600  # lo storico del Lab si aggiorna a mano 1-2 volte a settimana
LINES_TOTAL = 3
LINES_SIDE = 2

_history: tuple[float, History] | None = None
_history_lock = threading.Lock()


def cached_history(db: Session) -> History:
    global _history
    with _history_lock:
        if _history is not None and time.time() - _history[0] < HISTORY_TTL_SECONDS:
            return _history[1]
        hist = load_live_history(db)
        _history = (time.time(), hist)
        return hist


def _book(bk: int | None) -> str | None:
    return BOOKMAKER_NAMES.get(bk, str(bk)) if bk is not None else None


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=ROME)).isoformat()


def _nearest_lines(mean: float, bounds: tuple[float, float], n: int) -> list[float]:
    lines = [bounds[0] + i for i in range(int(bounds[1] - bounds[0]) + 1)]
    return sorted(sorted(lines, key=lambda x: abs(x - mean))[:n])


def _candidate_dict(c: Candidate, f: CecchinoV4Fixture) -> dict[str, Any]:
    return {
        "market_key": c.market_key,
        "label": market_label(c.market_key, f.home_team, f.away_team),
        "probability": c.probability,
        "prob_prudent": c.prob_prudent,
        "quota": c.quota,
        "bookmaker": _book(c.bookmaker_id),
        "score": round(c.score, 3),
    }


def _stat_block(
    spec: StatSpecialist, hist: History, f: CecchinoV4Fixture, goals: dict[str, Any] | None, books: dict
) -> dict[str, Any]:
    base = {"key": spec.key, "label": spec.label, "status": spec.status}
    if not f.home_team_history or not f.away_team_history:
        return {**base, "expected": None, "reason": "Squadre non collegate allo storico del Lab.", "lines": [], "playable": []}
    exp = expected_counts(
        hist,
        spec,
        division=f.league_code,
        day=f.match_date,
        home=f.home_team_history,
        away=f.away_team_history,
        lambda_home=(goals or {}).get("lambda_home"),
        lambda_away=(goals or {}).get("lambda_away"),
        referee=f.referee,
    )
    if exp is None:
        return {**base, "expected": None, "reason": "Storico del campionato insufficiente.", "lines": [], "playable": []}
    lines = []
    for side, mean, n in (("total", exp.total, LINES_TOTAL), ("home", exp.home, LINES_SIDE), ("away", exp.away, LINES_SIDE)):
        r = spec.r_total if side == "total" else spec.r_team
        for line in _nearest_lines(mean, VALID_LINES[(spec.stat, side)], n):
            p_over = nb_prob_over(mean, r, line)
            row: dict[str, Any] = {"side": side, "line": line, "p_over": round(p_over, 4), "p_under": round(1.0 - p_over, 4)}
            for direction in ("over", "under"):
                key = f"STAT:{spec.stat}:{side}:{direction}:{line:.1f}"
                best = _best_quota(books, key, 1.01, 100.0)
                row[f"quota_{direction}"] = best[0] if best else None
                row[f"book_{direction}"] = _book(best[1]) if best else None
            lines.append(row)
    playable = sorted(stat_candidates(spec, hist, f, goals, books), key=lambda c: c.score, reverse=True)
    return {
        **base,
        "expected": {"home": round(exp.home, 2), "away": round(exp.away, 2), "total": round(exp.total, 2)},
        "reason": None,
        "lines": lines,
        "playable": [_candidate_dict(c, f) for c in playable[:3]],
    }


def _valore_block(f: CecchinoV4Fixture, goals: dict[str, Any] | None, books: dict) -> dict[str, Any]:
    markets = (goals or {}).get("markets") or {}
    rows = []
    for market in VALORE_MARKETS:
        raw = (markets.get(market) or {}).get("p")
        if raw is None:
            continue
        probs = valore_probability(market, float(raw))
        best = _best_quota(books, market, 1.01, 100.0)
        rows.append(
            {
                "market_key": market,
                "label": market_label(market, f.home_team, f.away_team),
                "p_model": round(float(raw), 4),
                "p_calibrated": round(probs[0], 4) if probs else None,
                "p_prudent": round(probs[1], 4) if probs else None,
                "quota": best[0] if best else None,
                "bookmaker": _book(best[1]) if best else None,
                "in_band": bool(best and VALORE_MIN_QUOTA <= best[0] <= VALORE_MAX_QUOTA),
            }
        )
    playable = sorted(valore_candidates(f, goals, books), key=lambda c: c.score, reverse=True)
    return {
        "key": VALORE_KEY,
        "label": VALORE_LABEL,
        "status": STATUS_OBSERVATION,
        "expected": None,
        "reason": None if rows else "Nessuna previsione gol V4 per questa partita.",
        "markets": rows,
        "playable": [_candidate_dict(c, f) for c in playable[:3]],
    }


DYNAMIC_LINES = 5  # linee vicine all'attesa mostrate per mercato, oltre alla giocabile


def _verdict_block(hist: History, f: CecchinoV4Fixture, books: dict) -> dict[str, Any]:
    """Cosa giocare, in poche righe: giocabili consigliate dalla regola del verdetto e la combo delle giocabili."""
    from app.services.cecchino_v5.playable import picks_for_fixture, probable_lines
    from app.services.cecchino_v5.verdict import legs_from_picks, probable_block, verdict

    if not f.home_team_history or not f.away_team_history:
        return {"advised": [], "combo": None, "reason": "Squadre non collegate allo storico: la V5 non puo' stimare."}
    picks = picks_for_fixture(hist, f, books)
    probable = probable_block(probable_lines(hist, f, books), f.home_team, f.away_team)
    return verdict(legs_from_picks(picks, f.home_team, f.away_team), has_odds=bool(books), probable=probable)


def _scheda_block(db: Session, hist: History, f: CecchinoV4Fixture, books: dict, plays: list[CecchinoV5Play]) -> dict[str, Any]:
    """Scheda per mercato (scheda.py, 07/12/2026): una giocata per mercato o "nessun consiglio" con il motivo; il
    consiglio gia' sigillato vince sul calcolo di adesso, cosi' si vede quello che si misura."""
    from app.services.cecchino_v5.players_live import ALL_PREFIXES
    from app.services.cecchino_v5.scheda import scheda_block

    sealed = {p.specialist: p for p in plays if p.specialist.startswith(CONS_PREFIX)}
    player_rows = [(p.legs_json, p.taken_at) for p in plays if p.specialist.startswith(ALL_PREFIXES) and isinstance(p.legs_json, dict)]
    return scheda_block(db, hist, f, books, player_rows, sealed)


def _colpi_block(db: Session, plays: list[CecchinoV5Play]) -> dict[str, Any] | None:
    """Colpi scelti e gambe da combo gia' sigillati (colpi.py), in prova; None se la partita non ne ha."""
    try:
        from app.services.cecchino_v5.colpi import fixture_block, is_colpo

        if not any(is_colpo(p.specialist) for p in plays):
            return None
        with db.begin_nested():  # un errore qui non deve rovinare la transazione della card
            return fixture_block(db, plays)
    except Exception:  # noqa: BLE001 - senza colpi resta il resto della card
        logger.exception("colpi scelti V5 non letti")
        return None


def _official_ids(f: CecchinoV4Fixture | None) -> set[int] | None:
    """Id dei titolari ufficiali delle due squadre; None senza formazione ufficiale."""
    from app.services.cecchino_v4.live.normalize import LINEUPS_OFFICIAL

    if f is None or f.lineups_status != LINEUPS_OFFICIAL or not isinstance(f.lineups_json, dict):
        return None
    ids = set()
    for side in ("home", "away"):
        for p in ((f.lineups_json.get(side) or {}).get("starters")) or []:
            try:
                ids.add(int(p.get("id")))
            except (TypeError, ValueError, AttributeError):
                continue
    return ids


def _lineup_block(db: Session, f: CecchinoV4Fixture) -> dict[str, Any] | None:
    """Formazione su cui lavorano i motori giocatori: ufficiale se c'e', altrimenti la probabile SportAPI (dal
    06/12/2026), con modulo, titolari e assenti (dalla probabile) e, a ufficiale uscita, quanti titolari aveva indovinato."""
    from app.services.cecchino_v4.live.probable_lineups import SOURCE_OFFICIAL, SOURCE_PROBABLE, latest_probable

    prob = latest_probable(db, int(f.id))
    official = _official_ids(f)
    if official is None and prob is None:
        return None
    plu = (prob.lineups_json if prob is not None else None) or {}
    sides = {}
    for side, team in (("home", f.home_team), ("away", f.away_team)):
        pb = plu.get(side) or {}
        if official is not None:
            ob = (f.lineups_json or {}).get(side) or {}
            formation, starters = ob.get("formation"), [{"name": p.get("name"), "pos": p.get("pos")} for p in ob.get("starters") or []]
            off_ids = {int(p["id"]) for p in ob.get("starters") or [] if p.get("id") is not None}
            guessed = sum(1 for p in pb.get("starters") or [] if p.get("id") is not None and int(p["id"]) in off_ids) if prob else None
        else:
            formation, starters = pb.get("formation"), [{"name": p.get("name"), "pos": p.get("pos")} for p in pb.get("starters") or []]
            guessed = None
        sides[side] = {
            "team": team,
            "formation": formation,
            "starters": starters,
            "missing": [{"name": m.get("name"), "type": m.get("type"), "reason": m.get("reason")} for m in pb.get("missing") or []],
            "linked": (plu.get("linked") or {}).get(side),
            "guessed": guessed,
        }
    return {
        "source": SOURCE_OFFICIAL if official is not None else SOURCE_PROBABLE,
        "confirmed": bool(prob.confirmed) if prob is not None else None,
        "probable_taken_at": _iso(prob.taken_at) if prob is not None else None,
        "probable_checked_at": _iso(prob.checked_at) if prob is not None else None,
        "home": sides["home"],
        "away": sides["away"],
    }


def _players_block(plays: list[CecchinoV5Play], f: CecchinoV4Fixture | None = None) -> list[dict[str, Any]]:
    """Giocatori sigillati con la formazione ufficiale, dal piu' probabile: motore M1 (tiri e tiri in porta, quota
    Bet365 quando c'e'); per le partite sigillate prima del 05/12 sera, C2 (solo tiri). Dal 05/12 notte anche scala tiri
    (M1b), falli (F1) e parate (P1): `group` dice il blocco, `ladder` i gradini della scala."""
    from app.services.cecchino_v5.players_live import BET365_ID, EXTRA_MARKETS, M1_MARKETS, PLAYER_KEY_PREFIX

    m1_prefixes = tuple(m["prefix"] for m in M1_MARKETS.values())
    extra = {m["prefix"]: g for g, m in EXTRA_MARKETS.items()}
    has_m1 = any(p.specialist.startswith(m1_prefixes) for p in plays)
    official = _official_ids(f)
    out = []
    for p in plays:
        is_m1 = p.specialist.startswith(m1_prefixes)
        group = next((g for prefix, g in extra.items() if p.specialist.startswith(prefix)), None)
        if not (is_m1 or group or (p.specialist.startswith(PLAYER_KEY_PREFIX) and not has_m1)):
            continue
        legs = p.legs_json or {}
        stat = legs.get("stat") or "shots"
        out.append(
            {
                "name": legs.get("name") or p.label,
                "team": legs.get("team"),
                "label": p.label,
                "stat": stat,
                "group": {"prob_m1b": "ladder", "prob_f1falli": "fouls", "prob_p1parate": "saves"}.get(group or "", stat),
                "probability": p.probability,
                "min_quota": legs.get("min_quota") or p.quota,
                "bet365": p.quota if p.bookmaker_id == BET365_ID else None,
                "what": legs.get("what"),
                "ladder": legs.get("ladder"),
                "result": p.result,
                # dal 06/12/2026: formazione usata (probabile SportAPI o ufficiale) e, a ufficiale uscita, se e' titolare
                "lineup_source": legs.get("lineup_source") or "ufficiale",
                "starter_official": (int(legs["player_api_id"]) in official) if official is not None and legs.get("player_api_id") is not None else None,
            }
        )
    out.sort(key=lambda x: x["probability"] or 0.0, reverse=True)
    return out


def _exam_hit(stat: str) -> dict[str, Any] | None:
    hit = PLAYABLE_EXAM_HIT.get(stat)
    return {"plays": hit[0], "win_pct": hit[1]} if hit else None


def _dynamic_block(hist: History, f: CecchinoV4Fixture, books: dict) -> dict[str, Any]:
    """Statistiche dinamiche: da dove viene l'attesa (campionato, forze delle squadre, arbitro) e linee giocabili.

    Per ogni mercato: le linee vicine all'attesa con probabilita' del modello, probabilita' tarata e quota del book,
    e la giocabile (linea piu' alta in quota con probabilita' tarata >= 70%), con il bollino valore se c'e'.
    """
    from app.services.cecchino_v5.playable import _quote, line_table, market_lines, picks_for_fixture, team_breakdown

    base = {"threshold": PLAYABLE_THRESHOLD, "min_quota": PLAYABLE_MIN_QUOTA, "dynamic": bool(hist.dynamic),
            "v53": [s for s in PLAYABLE_STATS if uses_v53(hist, s)]}
    if not f.home_team_history or not f.away_team_history:
        return {**base, "reason": "Squadre non collegate allo storico.", "stats": []}
    picks = {(p.stat, p.side): p for p in picks_for_fixture(hist, f, books)}
    stats = []
    for stat, (_, label) in PLAYABLE_STATS.items():
        # la percentuale vinta nell'esame della fase 2 vale solo per il modello della fase 2
        exam_hit = None if uses_v53(hist, stat) else _exam_hit(stat)
        b = team_breakdown(
            hist, stat, division=f.league_code, day=f.match_date, home=f.home_team_history, away=f.away_team_history,
            referee=f.referee,
        )
        if b is None:
            stats.append({"stat": stat, "label": label, "breakdown": None, "markets": [], "exam_hit": exam_hit})
            continue
        markets = []
        for side, mean in (("total", b.total), ("home", b.home), ("away", b.away)):
            quoted = market_lines(books, stat, side)
            lines = sorted(quoted or _nearest_lines(mean, VALID_LINES[(stat, side)], DYNAMIC_LINES), key=lambda x: abs(x - mean))
            shown = set(lines[:DYNAMIC_LINES])
            pick = picks.get((stat, side))
            if pick is not None:
                shown.add(pick.line)
            table = line_table(stat, side, mean, sorted(shown), b.model)
            rows = []
            for line in sorted(shown):
                row: dict[str, Any] = {"line": line}
                for direction in ("over", "under"):
                    p, p_cal = table[(line, direction)]
                    q = _quote(books, f"STAT:{stat}:{side}:{direction}:{line:.1f}")
                    row[direction] = {
                        "p_model": round(p, 4),
                        "p_cal": round(p_cal, 4),
                        "quota": q[0] if q else None,
                        "bookmaker": _book(q[1]) if q else None,
                    }
                rows.append(row)
            markets.append(
                {
                    "side": side,
                    "expected": round(mean, 2),
                    "lines": rows,
                    "pick": None
                    if pick is None
                    else {
                        "market_key": pick.market_key,
                        "label": market_label(pick.market_key, f.home_team, f.away_team),
                        "line": pick.line,
                        "direction": pick.direction,
                        "p_model": pick.p_model,
                        "p_cal": pick.p_cal,
                        "quota": pick.quota,
                        "bookmaker": _book(pick.bookmaker_id),
                        "valore": pick.valore,
                    },
                }
            )
        stats.append({"stat": stat, "label": label, "breakdown": b.as_dict(), "markets": markets, "exam_hit": exam_hit})
    return {**base, "reason": None, "stats": stats}


def _combos_block(hist: History, f: CecchinoV4Fixture, goals: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Le 3 combo coerenti piu' probabili con quota equa tra 1,90 e 2,60 (docs/combo/COMBO_V1_RISULTATO.md)."""
    from app.services.cecchino_v5.combo import MAX_P, MIN_P, combo_dict, fixture_combos

    cands = [c for c in fixture_combos(hist, f, goals) if MIN_P <= c.p <= MAX_P]
    cands.sort(key=lambda c: c.p, reverse=True)
    return [combo_dict(c, f.home_team, f.away_team) for c in cands[:3]]


def _lettura_block(db: Session, hist: History, f: CecchinoV4Fixture) -> dict[str, Any] | None:
    """Fatti della partita (pesa / racconto) e lettura dell'analista AI; un errore toglie solo il riquadro."""
    from app.services.cecchino_v5 import analyst
    from app.services.cecchino_v5.lettura import safe_facts

    facts = safe_facts(db, hist, f)
    written = None
    try:
        with db.begin_nested():
            written = analyst.lettura_for(db, int(f.id))
            # prova dei consigli bocciata: la lettura resta, «cosa giocherei» no (preregistrazione)
            if written and written.get("giocherei") and analyst.proposals_trial(db)["summary"]["state"] == analyst.STATE_FAILED:
                written = {**written, "giocherei": [], "niente": "I consigli dell'analista sono stati bocciati dalla loro prova: resta solo la lettura."}
    except Exception:  # noqa: BLE001
        logger.exception("lettura dell'analista V5 %s", f.id)
    if not facts and not written:
        return None
    return {"facts": facts, "analyst": written}


def fixture_view(db: Session, today_fixture_id: int) -> dict[str, Any]:
    today = db.get(CecchinoTodayFixture, today_fixture_id)
    if today is None:
        return {"status": "not_found", "message": "Partita non trovata."}
    f = db.execute(
        select(CecchinoV4Fixture).where(CecchinoV4Fixture.api_fixture_id == today.provider_fixture_id)
    ).scalar_one_or_none()
    if f is None:
        return {
            "status": "fuori_perimetro",
            "message": "La V5 lavora solo sulle partite dei 16 campionati principali (gli stessi della V4).",
            "version": VERSION,
        }
    return _fixture_view(db, f)


def fixture_view_v4(db: Session, v4_fixture_id: int) -> dict[str, Any]:
    """La stessa scheda, aperta dalla pagina «Cecchino V5» con l'id della partita V4 (08/12/2026)."""
    f = db.get(CecchinoV4Fixture, v4_fixture_id)
    if f is None:
        return {"status": "not_found", "message": "Partita non trovata."}
    return _fixture_view(db, f)


def _fixture_view(db: Session, f: CecchinoV4Fixture) -> dict[str, Any]:
    goals = db.execute(
        select(CecchinoV4Prediction.payload_json).where(
            CecchinoV4Prediction.fixture_id == f.id, CecchinoV4Prediction.kind == "goals"
        )
    ).scalar_one_or_none()
    odds = latest_pre_odds(db, [f.id]).get(f.id, {})
    taken = max((t for _, t in odds.values()), default=None)
    hist = cached_history(db)
    plays = list(db.execute(select(CecchinoV5Play).where(CecchinoV5Play.fixture_id == f.id).order_by(CecchinoV5Play.id)).scalars())
    verdict_block = _verdict_block(hist, f, odds)
    verdict_block["players"] = _players_block(plays, f)
    try:
        scheda = _scheda_block(db, hist, f, odds, plays)
    except Exception:  # noqa: BLE001 - senza scheda resta il resto della card
        logger.exception("scheda V5 %s", f.id)
        scheda = None
    lettura = _lettura_block(db, hist, f)
    return {
        "status": "ok",
        "version": VERSION,
        "fixture": {
            "v4_fixture_id": f.id,
            "competition": f.competition,
            "home_team": f.home_team,
            "away_team": f.away_team,
            "kickoff_at": _iso(f.kickoff_at),
            "referee": f.referee,
            "lambda_home": (goals or {}).get("lambda_home"),
            "lambda_away": (goals or {}).get("lambda_away"),
        },
        "odds_taken_at": _iso(taken),
        "rules": {
            "prudence": STAT_PRUDENCE,
            "min_edge": MIN_EDGE,
            "stat_quota": [STAT_MIN_QUOTA, STAT_MAX_QUOTA],
            "valore_quota": [VALORE_MIN_QUOTA, VALORE_MAX_QUOTA],
        },
        "specialists": [_stat_block(s, hist, f, goals, odds) for s in STAT_SPECIALISTS] + [_valore_block(f, goals, odds)],
        "specialist_labels": SPECIALIST_LABELS,
        "verdict": verdict_block,
        "scheda": scheda,
        # lettura della partita (19/12/2026, docs/v5/LETTURA_PARTITA_PIANO.md): i fatti del Cecchino e, se c'e', la
        # lettura scritta dall'analista AI
        "lettura": lettura,
        "colpi": _colpi_block(db, plays),
        "lineup": _lineup_block(db, f),
        "dynamic": _dynamic_block(hist, f, odds),
        "combos": _combos_block(hist, f, goals),
        "plays": [
            {
                "specialist": p.specialist,
                "status": p.status,
                "label": p.label,
                "quota": p.quota,
                "bookmaker": _book(p.bookmaker_id),
                "probability": p.probability,
                "prob_prudent": p.prob_prudent,
                "expected": p.expected,
                "taken_at": _iso(p.taken_at),
                "closing_quota": p.closing_quota,
                "clv": p.clv,
                "result": p.result,
                "profit_units": p.profit_units,
                "combo": p.legs_json if p.specialist in COMBO_KEYS else None,
                "detail": p.legs_json if p.specialist not in COMBO_KEYS else None,
            }
            for p in plays
        ],
    }
