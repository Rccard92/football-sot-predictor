"""Scheda V5 per mercato (07/12/2026): una riga per mercato, una sola giocata oppure "nessun consiglio" con il motivo.

Richiesta dell'utente: nella card di Cecchino Today c'erano ~25 linee a partita (giocatori, scale, falli, parate, linee
probabili, combo) e non si capiva cosa giocare. Ora per ogni mercato (tiri, tiri in porta, angoli, cartellini di squadra;
tiri, tiri in porta, falli del giocatore; parate del portiere):

1. candidate = tutte le linee che la V5 sa stimare (squadra: ogni linea di totale/casa/ospite con la probabilita'
   tarata; giocatori: le linee sigillate dal motore giocatori con i gradini della scala);
2. regola "In evidenza" di Giovanni: la probabilita' piu' alta fra le linee con probabilita' >= 65%, quota >= 1,41 e
   quota >= quota minima (1,05 / probabilita'). Senza quota del book (Bet365/Betfair non la quotano) conta la quota
   minima: e' quella da trovare sul proprio bookmaker;
3. affidabilita' del mercato: sui consigli chiusi dal 05/12/2026 (prima che ce ne siano abbastanza, le linee sigillate
   della stessa famiglia che passano la stessa regola, una per partita) il mercato deve vincere quanto stima. Con almeno
   50 esiti: affidabile se vince almeno la stima meno 5 punti, altrimenti nessun consiglio. Sotto i 50: "in prova",
   tranne angoli e cartellini che restano esclusi finche' non reggono (dove il book li quota hanno perso).

Ogni consiglio si sigilla come cons_<mercato> (pipeline._place_scheda), anche quando non si mostra (stato "nascosta"):
cosi' il mercato si misura sempre e nei Risultati si vede il profitto di quello che la scheda dice di giocare.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.cecchino_v5.constants import (
    BOOKMAKER_BET365_ID,
    BOOKMAKER_BETFAIR_ID,
    COMBO_KEYS,
    CONS_EDGE,
    CONS_GATE_FROM,
    CONS_GATE_N,
    CONS_GATE_TOL,
    CONS_MARKETS,
    CONS_MIN_P,
    CONS_MIN_QUOTA,
    CONS_PREFIX,
    CONS_PRIOR_OFF,
    STATUS_CONS_SHOWN,
    VALID_LINES,
)

STATE_OK = "affidabile"
STATE_TRIAL = "in_prova"
STATE_BAD = "non_affidabile"
STATE_OFF = "esclusa"
SHOWN_STATES = frozenset({STATE_OK, STATE_TRIAL})
BOOK_NAMES = {BOOKMAKER_BET365_ID: "Bet365", BOOKMAKER_BETFAIR_ID: "Betfair"}
PLAYER_WHAT = {"shots": ("tiro", "tiri"), "sot": ("tiro in porta", "tiri in porta"), "fouls": ("fallo", "falli"), "saves": ("parata", "parate")}
_MARKET_BY = {(kind, stat): key for key, _, kind, stat in CONS_MARKETS}
GATE_TTL_SECONDS = 600


def cons_key(market: str) -> str:
    return f"{CONS_PREFIX}{market}"


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


@dataclass
class Cand:
    market_key: str
    label: str
    p: float
    quota: float | None  # quota del book; None = da cercare sul proprio bookmaker
    bookmaker_id: int  # 8 Bet365, 3 Betfair, -1 senza quota
    taken_at: datetime | None = None
    expected: float | None = None
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def min_quota(self) -> float:
        return round(CONS_EDGE / self.p, 2) if self.p > 0 else 99.0

    @property
    def eff_quota(self) -> float:
        return self.quota if self.quota is not None else self.min_quota

    def passes(self) -> bool:
        return (
            self.p >= CONS_MIN_P
            and self.eff_quota >= CONS_MIN_QUOTA - 1e-9
            and (self.quota is None or self.quota >= self.min_quota - 1e-9)
        )


def pick(cands: list[Cand] | None) -> Cand | None:
    """La giocata della riga: la probabilita' piu' alta fra le linee che passano la regola (a pari, la quota piu' alta)."""
    ok = [c for c in cands or [] if c.passes()]
    return max(ok, key=lambda c: (c.p, c.eff_quota)) if ok else None


def team_candidates(hist: Any, f: Any, books: dict, stat: str) -> list[Cand] | None:
    """Tutte le linee di squadra (totale, casa, ospite; over e under) con probabilita' tarata e quota se il book la da'.
    None se la V5 non puo' stimare la partita."""
    from app.services.cecchino_v4.selection.labels import market_label
    from app.services.cecchino_v5.playable import _quote, breakdown, line_table

    if not f.home_team_history or not f.away_team_history:
        return None
    b = breakdown(
        hist, stat, division=f.league_code, day=f.match_date, home=f.home_team_history, away=f.away_team_history, referee=f.referee
    )
    if b is None:
        return None
    out: list[Cand] = []
    for side, mean in (("total", b.total), ("home", b.home), ("away", b.away)):
        lo, hi = VALID_LINES[(stat, side)]
        lines = [x + 0.5 for x in range(int(lo), int(hi) + 1) if lo <= x + 0.5 <= hi]
        if not lines:
            continue
        for (line, direction), (p_model, p_cal) in line_table(stat, side, mean, lines).items():
            key = f"STAT:{stat}:{side}:{direction}:{line:.1f}"
            q = _quote(books, key) if books else None
            out.append(
                Cand(
                    key, market_label(key, f.home_team, f.away_team), round(p_cal, 4),
                    q[0] if q else None, q[1] if q else -1, q[2] if q else None, round(mean, 3),
                    {"side": side, "line": line, "direction": direction, "p_model": round(p_model, 4)},
                )
            )
    return out


def player_candidates(rows: list[tuple[dict[str, Any], datetime | None]], stat: str) -> list[Cand]:
    """Linee giocatore della statistica dalle giocate sigillate del motore giocatori (legs_json, quando sono state prese
    le quote): la linea della giocata e i gradini della scala tiri, con la quota Bet365 quando c'e'."""
    seen: dict[str, Cand] = {}
    for x, taken_at in rows:
        try:
            pid = int(x["player_api_id"])
        except (KeyError, TypeError, ValueError):
            continue
        name, team = x.get("name") or str(pid), x.get("team")
        entries = [(x.get("stat") or "shots", x.get("k") or 1, x.get("probability"), x.get("bet365"), x.get("expected"))]
        entries += [(s.get("stat"), s.get("k"), s.get("probability"), s.get("bet365"), s.get("expected")) for s in x.get("ladder") or []]
        for st, k, p, b365, expected in entries:
            if st != stat or p is None or k is None:
                continue
            k = int(k)
            key = f"PLAYER:{st}:{k}:{pid}"
            if key in seen:
                continue
            quoted = b365 is not None and float(b365) > 1.0
            what = PLAYER_WHAT[st][0 if k == 1 else 1]
            seen[key] = Cand(
                key, f"{name} almeno {k} {what}", float(p), float(b365) if quoted else None,
                BOOKMAKER_BET365_ID if quoted else -1, taken_at if quoted else None, expected,
                {"name": name, "team": team, "k": k, "player_api_id": pid, "lineup_source": x.get("lineup_source")},
            )
    return list(seen.values())


# --- affidabilita' del mercato ---------------------------------------------------------------------------------------
def market_of(market_key: str) -> str | None:
    parts = (market_key or "").split(":")
    if parts[0] == "STAT" and len(parts) == 5:
        return _MARKET_BY.get(("team", parts[1]))
    if parts[0] == "PLAYER" and len(parts) == 4:
        return _MARKET_BY.get(("player", parts[1]))
    return None


def track_from_rows(rows: list[tuple[int, str, str, float, float, str]]) -> dict[str, dict[str, float]]:
    """(partita, specialista, mercato, probabilita', quota, esito) chiusi -> per mercato n, vinte, somma delle stime.

    Una giocata per partita e mercato: il consiglio sigillato (cons_*) se c'e', altrimenti la linea sigillata piu'
    probabile della stessa famiglia che passa la regola (quota sigillata = Bet365/Betfair o quota minima)."""
    best: dict[tuple[int, str], tuple[tuple[int, float], float, bool]] = {}
    for fid, spec, key, p, q, res in rows:
        m = market_of(key)
        if m is None or p is None or q is None:
            continue
        is_cons = spec.startswith(CONS_PREFIX)
        if not is_cons and not (p >= CONS_MIN_P and q >= CONS_MIN_QUOTA - 1e-9 and p * q >= CONS_EDGE - 0.01):
            continue
        rank = (1 if is_cons else 0, float(p))
        cur = best.get((fid, m))
        if cur is None or rank > cur[0]:
            best[(fid, m)] = (rank, float(p), res == "vinta")
    out: dict[str, dict[str, float]] = {k: {"n": 0, "won": 0, "p_sum": 0.0} for k, _, _, _ in CONS_MARKETS}
    for (_, m), (_, p, won) in best.items():
        out[m]["n"] += 1
        out[m]["won"] += 1 if won else 0
        out[m]["p_sum"] += p
    return out


_track_lock = threading.Lock()
_track: tuple[float, dict[str, dict[str, float]]] | None = None


def track_record(db: Session, *, fresh: bool = False) -> dict[str, dict[str, float]]:
    global _track
    with _track_lock:
        if not fresh and _track is not None and time.time() - _track[0] < GATE_TTL_SECONDS:
            return _track[1]
    from app.models.cecchino_v5 import CecchinoV5Play

    rows = db.execute(
        select(
            CecchinoV5Play.fixture_id, CecchinoV5Play.specialist, CecchinoV5Play.market_key,
            CecchinoV5Play.probability, CecchinoV5Play.quota, CecchinoV5Play.result,
        ).where(
            CecchinoV5Play.day >= CONS_GATE_FROM,
            CecchinoV5Play.result.in_(("vinta", "persa")),
            CecchinoV5Play.specialist.not_in(COMBO_KEYS),
        )
    ).all()
    out = track_from_rows([tuple(r) for r in rows])
    with _track_lock:
        _track = (time.time(), out)
    return out


def gate(track: dict[str, dict[str, float]], market: str) -> dict[str, Any]:
    rec = track.get(market) or {"n": 0, "won": 0, "p_sum": 0.0}
    n, won = int(rec["n"]), int(rec["won"])
    hit = won / n if n else None
    p_avg = rec["p_sum"] / n if n else None
    if n >= CONS_GATE_N:
        state = STATE_OK if hit >= p_avg - CONS_GATE_TOL else STATE_BAD
    elif market in CONS_PRIOR_OFF:
        state = STATE_OFF
    else:
        state = STATE_TRIAL
    return {
        "state": state, "n": n, "won": won,
        "hit": round(hit, 4) if hit is not None else None, "p_avg": round(p_avg, 4) if p_avg is not None else None,
        "needed": CONS_GATE_N,
    }


def gate_reason(g: dict[str, Any]) -> str | None:
    # i numeri (vinte, stima) stanno nella riga "Finora" della scheda: qui solo il perche'
    if g["state"] == STATE_BAD:
        return "Mercato non affidabile: vince meno di quanto il modello stima."
    if g["state"] == STATE_OFF:
        return "Escluso finché non regge alla prova (dove il book lo quota ha perso)."
    return None


def no_pick_reason(kind: str, cands: list[Cand] | None) -> str:
    if cands is None:
        if kind == "player":
            return "Giocatori non ancora stimati: serve la formazione (probabile o ufficiale)."
        return "Statistiche delle squadre non disponibili."
    who = "Nessun giocatore" if kind == "player" else "Nessuna linea"
    return f"{who} al {_pct(CONS_MIN_P)} o più che paghi almeno {CONS_MIN_QUOTA:.2f}".replace(".", ",") + "."


def _pick_dict(c: Cand) -> dict[str, Any]:
    return {
        "market_key": c.market_key,
        "label": c.label,
        "team": c.detail.get("team"),
        "probability": round(c.p, 4),
        "quota": c.quota,
        "bookmaker": BOOK_NAMES.get(c.bookmaker_id),
        "min_quota": c.min_quota,
        "lineup_source": c.detail.get("lineup_source"),
        "result": None,
    }


def live_row(market: str, label: str, kind: str, cands: list[Cand] | None, g: dict[str, Any]) -> dict[str, Any]:
    """Riga della scheda calcolata ora (consiglio non ancora sigillato)."""
    c = pick(cands)
    shown = c is not None and g["state"] in SHOWN_STATES
    if c is None:
        reason = no_pick_reason(kind, cands)
    else:
        reason = gate_reason(g)
    return {
        "market": market, "label": label, "kind": kind, "state": g["state"], "track": g,
        "pick": _pick_dict(c) if shown else None, "reason": None if shown else reason, "sealed": False,
    }


def sealed_row(market: str, label: str, kind: str, play: Any, g: dict[str, Any]) -> dict[str, Any]:
    """Riga della scheda dal consiglio gia' sigillato: si mostra quello che si misura."""
    legs = play.legs_json if isinstance(play.legs_json, dict) else {}
    shown = play.status == STATUS_CONS_SHOWN
    book = BOOK_NAMES.get(play.bookmaker_id)
    p = {
        "market_key": play.market_key,
        "label": legs.get("pick_label") or play.label,
        "team": legs.get("team"),
        "probability": play.probability,
        "quota": play.quota if book else None,
        "bookmaker": book,
        "min_quota": legs.get("min_quota") or (round(CONS_EDGE / play.probability, 2) if play.probability else None),
        "lineup_source": legs.get("lineup_source"),
        "result": play.result,
    }
    return {
        "market": market, "label": label, "kind": kind, "state": (legs.get("gate") or {}).get("state", g["state"]), "track": g,
        "pick": p if shown else None, "reason": None if shown else (legs.get("reason") or gate_reason(g)), "sealed": True,
    }


def scheda_block(
    db: Session, hist: Any, f: Any, books: dict, player_rows: list[tuple[dict[str, Any], datetime | None]], sealed: dict[str, Any]
) -> dict[str, Any]:
    track = track_record(db)
    rows = []
    for market, label, kind, stat in CONS_MARKETS:
        g = gate(track, market)
        play = sealed.get(cons_key(market))
        if play is not None:
            rows.append(sealed_row(market, label, kind, play, g))
            continue
        if kind == "team":
            cands = team_candidates(hist, f, books, stat) if hist is not None else None
        else:
            cands = player_candidates(player_rows, stat) if player_rows else None
        rows.append(live_row(market, label, kind, cands, g))
    return {
        "rows": rows,
        "rules": {
            "min_p": CONS_MIN_P, "min_quota": CONS_MIN_QUOTA, "edge": CONS_EDGE, "gate_n": CONS_GATE_N,
            "gate_tol": CONS_GATE_TOL, "gate_from": CONS_GATE_FROM.isoformat(),
        },
    }
