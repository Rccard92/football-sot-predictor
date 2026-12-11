"""Scheda V5 per mercato (07/12/2026): una riga per mercato, una sola giocata oppure "nessun consiglio" con il motivo.

Richiesta dell'utente: nella card di Cecchino Today c'erano ~25 linee a partita (giocatori, scale, falli, parate, linee
probabili, combo) e non si capiva cosa giocare. Ora per ogni mercato (tiri, tiri in porta, angoli, cartellini di squadra;
tiri, tiri in porta, falli del giocatore; parate del portiere):

1. candidate = tutte le linee che la V5 sa stimare (squadra: ogni linea di totale/casa/ospite con la probabilita'
   tarata; giocatori: le linee sigillate dal motore giocatori con i gradini della scala);
2. regola "In evidenza" di Giovanni: la probabilita' piu' alta fra le linee con probabilita' >= 65%, quota >= 1,41 e
   quota >= quota minima (1,05 / probabilita'). Senza quota del book (Bet365/Betfair non la quotano) conta la quota
   minima: e' quella da trovare sul proprio bookmaker;
3. prova del mercato (docs/v5/esami/SCHEDA_PROVA_PREREGISTRAZIONE.md): sotto 100 esiti in prova; da 100 bocciato se
   anche il caso migliore e' sotto la stima o perde; a 300 promosso se vince almeno la stima meno 3 punti e guadagna
   anche nel caso peggiore (intervalli a una coda al 90%). Angoli e cartellini non si mostrano finche' non sono promossi;
4. qualita' della giocata: bollino se i dati sono scarsi (storico corto, arbitro non noto, formazione probabile); se in
   un mercato le giocate con bollino vincono piu' di 5 punti meno delle altre (50 e 50), non si mostrano piu'.

Ogni consiglio si sigilla come cons_<mercato> (pipeline._place_scheda), anche quando non si mostra (stato "nascosta"):
cosi' il mercato si misura sempre e nei Risultati si vede il profitto di quello che la scheda dice di giocare.
"""

from __future__ import annotations

import logging
import math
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
    CONS_EARLY_N,
    CONS_EDGE,
    CONS_GATE_FROM,
    CONS_GATE_N,
    CONS_GATE_TOL,
    CONS_MARKETS,
    CONS_MIN_P,
    CONS_MIN_QUOTA,
    CONS_PREFIX,
    CONS_PRIOR_OFF,
    CONS_RESTART,
    CONS_QUALITY_GAP,
    CONS_QUALITY_MIN,
    CONS_SHORT_HISTORY,
    CONS_Z,
    COLPI_PREFIXES,
    COLPI_SHOWN_STATUSES,
    STATUS_CONS_SHOWN,
    VALID_LINES,
)

logger = logging.getLogger(__name__)

STATE_OK = "affidabile"  # promosso a 300
STATE_TRIAL = "in_prova"
STATE_BAD = "non_affidabile"  # bocciato (anticipato da 100 o a 300)
STATE_OFF = "esclusa"  # angoli e cartellini in prova: misurati, non mostrati
SHOWN_STATES = frozenset({STATE_OK, STATE_TRIAL})
BOOK_NAMES = {BOOKMAKER_BET365_ID: "Bet365", BOOKMAKER_BETFAIR_ID: "Betfair"}
PLAYER_WHAT = {"shots": ("tiro", "tiri"), "sot": ("tiro in porta", "tiri in porta"), "fouls": ("fallo", "falli"), "saves": ("parata", "parate")}
_MARKET_BY = {(kind, stat): key for key, _, kind, stat in CONS_MARKETS}
GATE_TTL_SECONDS = 600

Q_SHORT = "storico corto"
Q_REFEREE = "arbitro non noto"
Q_PROBABLE = "formazione probabile"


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


def team_quality(stat: str, n_home: int, n_away: int, referee: str | None) -> list[str]:
    flags = []
    if min(n_home, n_away) < CONS_SHORT_HISTORY:
        flags.append(Q_SHORT)
    if stat == "cards" and not referee:
        flags.append(Q_REFEREE)
    return flags


def team_candidates(hist: Any, f: Any, books: dict, stat: str) -> list[Cand] | None:
    """Tutte le linee di squadra (totale, casa, ospite; over e under) con probabilita' tarata e quota se il book la da'.
    None se la V5 non puo' stimare la partita."""
    from app.services.cecchino_v4.selection.labels import market_label
    from app.services.cecchino_v5.playable import _quote, line_table, team_breakdown

    if not f.home_team_history or not f.away_team_history:
        return None
    b = team_breakdown(
        hist, stat, division=f.league_code, day=f.match_date, home=f.home_team_history, away=f.away_team_history, referee=f.referee
    )
    if b is None:
        return None
    quality = team_quality(stat, b.n_home, b.n_away, f.referee)
    out: list[Cand] = []
    for side, mean in (("total", b.total), ("home", b.home), ("away", b.away)):
        lo, hi = VALID_LINES[(stat, side)]
        lines = [x + 0.5 for x in range(int(lo), int(hi) + 1) if lo <= x + 0.5 <= hi]
        if not lines:
            continue
        for (line, direction), (p_model, p_cal) in line_table(stat, side, mean, lines, b.model).items():
            key = f"STAT:{stat}:{side}:{direction}:{line:.1f}"
            q = _quote(books, key) if books else None
            out.append(
                Cand(
                    key, market_label(key, f.home_team, f.away_team), round(p_cal, 4),
                    q[0] if q else None, q[1] if q else -1, q[2] if q else None, round(mean, 3),
                    {"side": side, "line": line, "direction": direction, "p_model": round(p_model, 4), "quality": quality,
                     "history": [b.n_home, b.n_away], "model": b.model},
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
        quality = [Q_PROBABLE] if x.get("lineup_source") == "probabile" else []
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
                {"name": name, "team": team, "k": k, "player_api_id": pid, "lineup_source": x.get("lineup_source"), "quality": quality},
            )
    return list(seen.values())


# --- prova del mercato -----------------------------------------------------------------------------------------------
def market_of(market_key: str) -> str | None:
    parts = (market_key or "").split(":")
    if parts[0] == "STAT" and len(parts) == 5:
        return _MARKET_BY.get(("team", parts[1]))
    if parts[0] == "PLAYER" and len(parts) == 4:
        return _MARKET_BY.get(("player", parts[1]))
    return None


@dataclass
class Outcome:
    """Un esito della prova: stima, quota usata (trovata se c'e'), vinta, quota vera o ipotetica, bollino."""

    p: float
    quota: float
    won: bool
    real: bool
    flagged: bool | None  # None = senza informazione (giocate della famiglia)


def counts_for_trial(market_key: str, day: Any) -> bool:
    """La giocata conta per la prova del suo mercato? Dopo un cambio di modello (CONS_RESTART) il mercato riparte da zero:
    contano solo le giocate dal giorno della ripartenza."""
    start = CONS_RESTART.get(market_of(market_key) or "")
    return start is None or day is None or day >= start


def outcomes_from_rows(rows: list[dict[str, Any]]) -> dict[str, list[Outcome]]:
    """Righe chiuse (fixture_id, specialist, market_key, probability, quota, bookmaker_id, result, legs, found) ->
    esiti per mercato. Una giocata per partita e mercato: il consiglio sigillato (cons_*) se c'e', altrimenti la linea
    sigillata piu' probabile della stessa famiglia che passa la regola (quota sigillata = book o quota minima)."""
    best: dict[tuple[int, str], tuple[tuple[int, float], Outcome]] = {}
    for r in rows:
        m = market_of(r["market_key"])
        p, q = r.get("probability"), r.get("quota")
        if m is None or p is None or q is None or r.get("result") not in ("vinta", "persa"):
            continue
        is_cons = str(r["specialist"]).startswith(CONS_PREFIX)
        if not is_cons and not (p >= CONS_MIN_P and q >= CONS_MIN_QUOTA - 1e-9 and p * q >= CONS_EDGE - 0.01):
            continue
        found = r.get("found")
        legs = r.get("legs") if isinstance(r.get("legs"), dict) else {}
        flagged = bool(legs.get("quality")) if is_cons else None
        o = Outcome(
            float(p), float(found) if found else float(q), r["result"] == "vinta",
            bool(found) or (r.get("bookmaker_id") or -1) >= 0, flagged,
        )
        rank = (1 if is_cons else 0, float(p))
        cur = best.get((r["fixture_id"], m))
        if cur is None or rank > cur[0]:
            best[(r["fixture_id"], m)] = (rank, o)
    out: dict[str, list[Outcome]] = {k: [] for k, _, _, _ in CONS_MARKETS}
    for (_, m), (_, o) in best.items():
        out[m].append(o)
    return out


def wilson(won: int, n: int, z: float = CONS_Z) -> tuple[float, float]:
    """Limiti basso e alto (a una coda con lo z dato) della percentuale vinta."""
    if n == 0:
        return 0.0, 1.0
    h = won / n
    den = 1 + z * z / n
    centre = (h + z * z / (2 * n)) / den
    half = z * math.sqrt(h * (1 - h) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def summarize(outs: list[Outcome]) -> dict[str, Any]:
    n = len(outs)
    won = sum(o.won for o in outs)
    rec: dict[str, Any] = {"n": n, "won": won, "hit": None, "p_avg": None, "hit_low": None, "hit_high": None,
                           "roi": None, "roi_low": None, "roi_high": None, "real_share": None, "quota_avg": None}
    if not n:
        return rec
    profits = [(o.quota - 1.0) if o.won else -1.0 for o in outs]
    roi = sum(profits) / n
    sd = math.sqrt(sum((x - roi) ** 2 for x in profits) / (n - 1)) if n > 1 else 0.0
    se = sd / math.sqrt(n)
    lo, hi = wilson(won, n)
    rec.update(
        hit=won / n, p_avg=sum(o.p for o in outs) / n, hit_low=lo, hit_high=hi, roi=roi,
        roi_low=roi - CONS_Z * se, roi_high=roi + CONS_Z * se, real_share=sum(o.real for o in outs) / n,
        quota_avg=sum(o.quota for o in outs) / n,
    )
    return rec


def judge(rec: dict[str, Any], market: str) -> tuple[str, str | None]:
    """(stato, motivo) secondo la preregistrazione."""
    n = rec["n"]
    if n >= CONS_EARLY_N:
        if rec["hit_high"] < rec["p_avg"]:
            return STATE_BAD, "Bocciato: anche nel caso migliore vince meno di quanto stima."
        if rec["roi_high"] < 0:
            return STATE_BAD, "Bocciato: anche nel caso migliore perde soldi."
    if n >= CONS_GATE_N:
        if rec["hit"] < rec["p_avg"] - CONS_GATE_TOL:
            return STATE_BAD, f"Bocciato a {CONS_GATE_N}: vince più di {CONS_GATE_TOL * 100:.0f} punti meno di quanto stima."
        if rec["roi_low"] <= 0:
            return STATE_BAD, f"Bocciato a {CONS_GATE_N}: il profitto non è positivo anche nel caso peggiore."
        return STATE_OK, None
    if market in CONS_PRIOR_OFF:
        return STATE_OFF, "Escluso finché non supera la prova (dove il book lo quota ha perso)."
    return STATE_TRIAL, None


def _r(x: float | None, d: int = 4) -> float | None:
    return round(x, d) if x is not None else None


def gate_from_outcomes(outs: list[Outcome], market: str) -> dict[str, Any]:
    rec = summarize(outs)
    state, reason = judge(rec, market)
    flagged = summarize([o for o in outs if o.flagged is True])
    clean = summarize([o for o in outs if o.flagged is False])
    quality_filter = (
        flagged["n"] >= CONS_QUALITY_MIN and clean["n"] >= CONS_QUALITY_MIN and flagged["hit"] < clean["hit"] - CONS_QUALITY_GAP
    )
    return {
        "state": state, "reason": reason, "n": rec["n"], "won": rec["won"],
        **{k: _r(rec[k]) for k in ("hit", "p_avg", "hit_low", "hit_high", "roi", "roi_low", "roi_high", "real_share")},
        "quota_avg": _r(rec["quota_avg"], 2),
        "needed": CONS_GATE_N, "early": CONS_EARLY_N,
        "flagged": {"n": flagged["n"], "won": flagged["won"]}, "clean": {"n": clean["n"], "won": clean["won"]},
        "quality_filter": quality_filter,
    }


_track_lock = threading.Lock()
_track: tuple[float, dict[str, dict[str, Any]]] | None = None


def load_rows(db: Session) -> list[dict[str, Any]]:
    from app.models.cecchino_v5 import CecchinoV5Play

    rows = db.execute(
        select(
            CecchinoV5Play.id, CecchinoV5Play.fixture_id, CecchinoV5Play.specialist, CecchinoV5Play.market_key,
            CecchinoV5Play.probability, CecchinoV5Play.quota, CecchinoV5Play.bookmaker_id, CecchinoV5Play.result,
            CecchinoV5Play.legs_json, CecchinoV5Play.day,
        ).where(
            CecchinoV5Play.day >= CONS_GATE_FROM,
            CecchinoV5Play.result.in_(("vinta", "persa")),
            CecchinoV5Play.specialist.not_in(COMBO_KEYS),
        )
    ).all()
    out = []
    cons_ids = []
    for pid, fid, spec, key, p, q, bk, res, legs, day in rows:
        if not counts_for_trial(key, day) or spec.startswith(COLPI_PREFIXES):  # i colpi scelti hanno la loro prova
            continue
        is_cons = spec.startswith(CONS_PREFIX)
        if is_cons:
            cons_ids.append(pid)
        out.append({"id": pid, "fixture_id": fid, "specialist": spec, "market_key": key, "probability": p, "quota": q,
                    "bookmaker_id": bk, "result": res, "legs": legs if is_cons else None, "found": None})
    found = found_quotes(db, cons_ids)
    for r in out:
        if r["id"] in found:
            r["found"] = found[r["id"]]["quota"]
    return out


def found_quotes(db: Session, play_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Ultima quota trovata per giocata (qualunque utente)."""
    if not play_ids:
        return {}
    from app.models.cecchino_v5 import CecchinoV5FoundQuote

    out: dict[int, dict[str, Any]] = {}
    for fq in db.execute(
        select(CecchinoV5FoundQuote).where(CecchinoV5FoundQuote.play_id.in_(play_ids)).order_by(CecchinoV5FoundQuote.updated_at)
    ).scalars():
        out[fq.play_id] = {"quota": fq.quota, "by": fq.user_label, "at": fq.updated_at.isoformat() if fq.updated_at else None}
    return out


def analyst_verdicts(db: Session, play_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Giudizi dell'analista AI per giocata; vuoto se la prova dell'analista e' bocciata o la lettura fallisce (la scheda
    non dipende dall'analista)."""
    if not play_ids:
        return {}
    try:
        from app.services.cecchino_v5 import analyst

        with db.begin_nested():  # un errore qui non deve rovinare la transazione della card
            if analyst.trial(db)["summary"]["state"] == analyst.STATE_FAILED:
                return {}
            return analyst.verdicts_for(db, play_ids)
    except Exception:  # noqa: BLE001 - senza giudizi la scheda resta com'e'
        logger.exception("giudizi dell'analista V5 non letti")
        return {}


def track_record(db: Session, *, fresh: bool = False) -> dict[str, dict[str, Any]]:
    """Prova di ogni mercato (stato e numeri), in memoria per 10 minuti."""
    global _track
    with _track_lock:
        if not fresh and _track is not None and time.time() - _track[0] < GATE_TTL_SECONDS:
            return _track[1]
    outs = outcomes_from_rows(load_rows(db))
    track = {m: gate_from_outcomes(outs.get(m, []), m) for m, _, _, _ in CONS_MARKETS}
    with _track_lock:
        _track = (time.time(), track)
    return track


def gate(track: dict[str, dict[str, Any]], market: str) -> dict[str, Any]:
    return track.get(market) or gate_from_outcomes([], market)


def hidden_reason(g: dict[str, Any], c: Cand | None) -> str | None:
    """Perche' una giocata che passa la regola non si mostra (None = si mostra)."""
    if g["state"] not in SHOWN_STATES:
        return g.get("reason")
    if c is not None and g.get("quality_filter") and c.detail.get("quality"):
        return f"Dati scarsi ({', '.join(c.detail['quality'])}): in questo mercato le giocate così vincono meno."
    return None


def gate_reason(g: dict[str, Any]) -> str | None:
    return g.get("reason") if g["state"] not in SHOWN_STATES else None


def no_pick_reason(kind: str, cands: list[Cand] | None) -> str:
    if cands is None:
        if kind == "player":
            return "Giocatori non ancora stimati: serve la formazione (probabile o ufficiale)."
        return "Statistiche delle squadre non disponibili."
    who = "Nessun giocatore" if kind == "player" else "Nessuna linea"
    return f"{who} al {_pct(CONS_MIN_P)} o più che paghi almeno {CONS_MIN_QUOTA:.2f}".replace(".", ",") + "."


def _pick_dict(c: Cand) -> dict[str, Any]:
    return {
        "play_id": None,
        "market_key": c.market_key,
        "label": c.label,
        "team": c.detail.get("team"),
        "probability": round(c.p, 4),
        "quota": c.quota,
        "bookmaker": BOOK_NAMES.get(c.bookmaker_id),
        "min_quota": c.min_quota,
        "lineup_source": c.detail.get("lineup_source"),
        "quality": c.detail.get("quality") or [],
        "found": None,
        "result": None,
        "analyst": None,
    }


def live_row(
    market: str, label: str, kind: str, cands: list[Cand] | None, g: dict[str, Any], blocked: str | None = None
) -> dict[str, Any]:
    """Riga della scheda calcolata ora (consiglio non ancora sigillato). `blocked`: motivo per cui il mercato non si
    mostra in questo campionato (su Bet365 non c'e')."""
    c = pick(cands)
    hidden = (blocked or hidden_reason(g, c)) if c is not None else None
    shown = c is not None and hidden is None
    reason = no_pick_reason(kind, cands) if c is None else hidden
    return {
        "market": market, "label": label, "kind": kind, "state": g["state"], "track": g,
        "pick": _pick_dict(c) if shown else None, "reason": None if shown else reason, "sealed": False,
    }


def _safer(play: Any) -> dict[str, Any] | None:
    from app.services.cecchino_v5.quota_check import safe_safer_line

    return safe_safer_line(play)


def _bet365_where(play: Any) -> str | None:
    from app.services.cecchino_v5.bet365_markets import where_of_play

    return where_of_play(play)


def sealed_row(
    market: str, label: str, kind: str, play: Any, g: dict[str, Any], found: dict[str, Any] | None = None,
    analyst: dict[str, Any] | None = None, report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Riga della scheda dal consiglio gia' sigillato: si mostra quello che si misura."""
    legs = play.legs_json if isinstance(play.legs_json, dict) else {}
    shown = play.status == STATUS_CONS_SHOWN
    book = BOOK_NAMES.get(play.bookmaker_id)
    p = {
        "play_id": play.id,
        "market_key": play.market_key,
        "label": legs.get("pick_label") or play.label,
        "team": legs.get("team"),
        "probability": play.probability,
        "quota": play.quota if book else None,
        "bookmaker": book,
        "min_quota": legs.get("min_quota") or (round(CONS_EDGE / play.probability, 2) if play.probability else None),
        "lineup_source": legs.get("lineup_source"),
        "quality": legs.get("quality") or [],
        "found": found,
        "result": play.result,
        # giudizio dell'analista AI (in prova, docs/v5/esami/ANALISTA_AI_PREREGISTRAZIONE.md): solo informazione
        "analyst": analyst,
        # segnalazione «non c'è su Bet365» (bet365_markets.py): l'utente l'ha cercata e il mercato non c'era
        "bet365_report": report,
        # dove si trova su Bet365, per i mercati verificati presenti ma in un punto diverso da quello atteso
        "bet365_where": _bet365_where(play),
        # linea piu' sicura per la spia «quota molto alta» (quota_check.py, 11/12/2026)
        "safer": _safer(play),
    }
    return {
        "market": market, "label": label, "kind": kind, "state": g["state"], "track": g,
        "pick": p if shown else None, "reason": None if shown else (legs.get("reason") or gate_reason(g)), "sealed": True,
    }


def scheda_block(
    db: Session, hist: Any, f: Any, books: dict, player_rows: list[tuple[dict[str, Any], datetime | None]], sealed: dict[str, Any]
) -> dict[str, Any]:
    from app.services.cecchino_v5 import bet365_markets as b365

    track = track_record(db)
    found = found_quotes(db, [p.id for p in sealed.values()])
    analyst = analyst_verdicts(db, [p.id for p in sealed.values()])
    reports = b365.safe_reports(db, [p.id for p in sealed.values()])
    league = getattr(f, "league_code", None)
    rows = []
    for market, label, kind, stat in CONS_MARKETS:
        g = gate(track, market)
        play = sealed.get(cons_key(market))
        if play is not None:
            rows.append(sealed_row(market, label, kind, play, g, found.get(play.id), analyst.get(play.id), reports.get(play.id)))
            continue
        if kind == "team":
            cands = team_candidates(hist, f, books, stat) if hist is not None else None
        else:
            cands = player_candidates(player_rows, stat) if player_rows else None
        cands = b365.playable_cands(league, market, cands)  # dove Bet365 ha solo il «piu' di», niente under
        rows.append(live_row(market, label, kind, cands, g, b365.REASON if b365.missing(league, market) else None))
    return {
        "rows": rows,
        "rules": {
            "min_p": CONS_MIN_P, "min_quota": CONS_MIN_QUOTA, "edge": CONS_EDGE, "gate_n": CONS_GATE_N, "early_n": CONS_EARLY_N,
            "gate_tol": CONS_GATE_TOL, "gate_from": CONS_GATE_FROM.isoformat(),
            "restart": {m: d.isoformat() for m, d in CONS_RESTART.items()},
        },
    }


# --- quota trovata (preregistrazione, "Quota trovata") ---------------------------------------------------------------
class FoundQuoteError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def save_found_quota(db: Session, principal: Any, play_id: int, quota: float, *, now: datetime | None = None) -> dict[str, Any]:
    """Salva (o aggiorna) la quota trovata da chi chiama per un consiglio mostrato della scheda, solo prima del calcio
    d'inizio. Ritorna l'ultima quota trovata della giocata."""
    from datetime import timezone

    from app.models.cecchino_v4 import CecchinoV4Fixture
    from app.models.cecchino_v5 import CecchinoV5FoundQuote, CecchinoV5Play

    global _track
    if not (1.01 <= quota <= 100.0):
        raise FoundQuoteError(422, "Quota non valida.")
    play = db.get(CecchinoV5Play, play_id)
    shown_advice = play is not None and play.specialist.startswith(CONS_PREFIX) and play.status == STATUS_CONS_SHOWN
    shown_colpo = play is not None and play.specialist.startswith(COLPI_PREFIXES) and play.status in COLPI_SHOWN_STATUSES
    if play is None or not (shown_advice or shown_colpo):
        raise FoundQuoteError(404, "Consiglio della scheda non trovato.")
    f = db.get(CecchinoV4Fixture, play.fixture_id)
    now = now or datetime.now(timezone.utc)
    kickoff = f.kickoff_at if f is not None else None
    if kickoff is not None and kickoff.tzinfo is None:
        kickoff = kickoff.replace(tzinfo=timezone.utc)
    if kickoff is None or now >= kickoff:
        raise FoundQuoteError(409, "La partita è già iniziata: la quota trovata si registra solo prima del calcio d'inizio.")
    user = getattr(principal, "user", None)
    key = f"u{user.id}" if user is not None else "admin"
    label = f"{user.first_name} {user.last_name}".strip() if user is not None else "admin"
    row = db.execute(
        select(CecchinoV5FoundQuote).where(CecchinoV5FoundQuote.play_id == play_id, CecchinoV5FoundQuote.user_key == key)
    ).scalars().first()
    if row is None:
        db.add(CecchinoV5FoundQuote(play_id=play_id, user_key=key, user_label=label[:80], quota=round(quota, 2), created_at=now, updated_at=now))
    else:
        row.quota, row.updated_at = round(quota, 2), now
    db.commit()
    with _track_lock:
        _track = None
    return {"play_id": play_id, "found": found_quotes(db, [play_id]).get(play_id)}
