"""Progressioni Segni X e Segni X PT: letture e scritture (i calcoli sono in segni.py).

Prompt del 16/12/2026 e risposte di Giovanni del 17/12/2026 (docs/regole/REGOLE_16DIC_2026.md).
- le giocate vengono dal Diario; la puntata la calcola il tool all'aggiunta e non cambia piu';
- gli esiti seguono la chiusura delle giocate gia' esistente (Diario e chiusura in diretta): sync() li copia sulle righe,
  con il momento di chiusura della giocata (entry.settled_at), che decide l'ordine della catena;
- casse separate: una giocata sta in una sola progressione (Segni o quella del 05/12);
- ogni scrittura lascia una riga nel registro (analyst_segni_log).
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystEntry
from app.models.analyst_segni import AnalystSegniEntry, AnalystSegniLog, AnalystSegniProgression
from app.services.analyst import day_limits
from app.services.analyst import segni as S
from app.services.analyst.live_entries import is_live
from app.services.analyst.progression import rome_day
from app.services.analyst.progression_db import ProgressionError, _match_key, _started, is_exception, names

SETTLED = ("won", "lost", "void")
REMOVE_MIN = 5
LOW_QUOTA = Decimal("1.45")  # etichetta rossa «SOTTO 1,45» (Capitolo 2 del 16/12/2026)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    a = _aware(dt)
    return a.isoformat() if a else None


def _money(v: Any) -> str | None:
    return None if v is None else f"{S.q2(v):.2f}"


def log(db: Session, prog_id: int | None, user_id: int | None, action: str, detail: str, now: datetime | None = None) -> None:
    db.add(AnalystSegniLog(progression_id=prog_id, user_id=user_id, action=action, detail=detail, at=now or _now()))


def kind_of(raw: str) -> str:
    k = (raw or "").strip().upper().replace(" ", "").replace("_", "")
    if k in ("X", "SEGNIX"):
        return S.KIND_X
    if k in ("XPT", "SEGNIXPT"):
        return S.KIND_XPT
    raise ProgressionError(404, "Progressione sconosciuta: X oppure XPT")


# --- progressioni ---------------------------------------------------------------------------------------------


def progression(db: Session, user_id: int, kind: str) -> AnalystSegniProgression | None:
    return db.execute(
        select(AnalystSegniProgression).where(AnalystSegniProgression.user_id == user_id, AnalystSegniProgression.kind == kind)
    ).scalar_one_or_none()


def all_progressions(db: Session, user_id: int | None = None) -> list[AnalystSegniProgression]:
    q = select(AnalystSegniProgression).order_by(AnalystSegniProgression.user_id, AnalystSegniProgression.kind)
    if user_id is not None:
        q = q.where(AnalystSegniProgression.user_id == user_id)
    return list(db.execute(q).scalars().all())


def open_progression(
    db: Session, user_id: int, kind: str, initial_bank: Any, by: int | None, now: datetime | None = None, *, commit: bool = True
) -> AnalystSegniProgression:
    """Apre la progressione di un analista con la sua cassa iniziale. Dal 20/12/2026 si apre da sola alla prima X o
    X PT salvata (segni_auto.py, by=None, cassa 1.000 €); l'amministratore non la apre piu' a mano."""
    now = now or _now()
    if progression(db, user_id, kind) is not None:
        raise ProgressionError(409, f"{S.KINDS[kind]['title']} già attiva per questo analista")
    try:
        bank = S.q2(initial_bank)
    except Exception:  # noqa: BLE001
        raise ProgressionError(400, "Cassa iniziale non valida") from None
    if bank <= 0:
        raise ProgressionError(400, "Cassa iniziale non valida")
    spec = S.KINDS[kind]
    prog = AnalystSegniProgression(
        user_id=user_id, kind=kind, initial_bank=bank, mode=spec["start_mode"], exposure_pct=S.EXPOSURE_DEFAULT,
        manual_pause=False, resumed_at=None, opened_at=now, opened_by=by,
    )
    db.add(prog)
    db.flush()
    who = names(db, {user_id}).get(user_id, f"analista {user_id}")
    how = "aperta da sola alla prima giocata" if by is None else "attivata"
    log(db, prog.id, by, "attivata", f"{spec['title']} di {who} {how}: cassa iniziale {S.fmt_eur(bank)} €, {spec['start_mode']}", now)
    if commit:
        db.commit()
    return prog


def _rows(db: Session, prog: AnalystSegniProgression) -> list[tuple[AnalystSegniEntry, AnalystEntry]]:
    rows = db.execute(
        select(AnalystSegniEntry, AnalystEntry)
        .join(AnalystEntry, AnalystEntry.id == AnalystSegniEntry.entry_id)
        .where(AnalystSegniEntry.progression_id == prog.id, AnalystSegniEntry.removed_at.is_(None))
        .order_by(AnalystSegniEntry.added_at, AnalystSegniEntry.id)
    ).all()
    return list(rows)


def sync(db: Session, prog: AnalystSegniProgression | None = None, now: datetime | None = None) -> int:
    """Le righe prendono l'esito della giocata del Diario (anche se e' stato corretto dopo). Restituisce le righe toccate."""
    now = now or _now()
    q = (
        select(AnalystSegniEntry, AnalystEntry)
        .join(AnalystEntry, AnalystEntry.id == AnalystSegniEntry.entry_id)
        .where(AnalystSegniEntry.removed_at.is_(None))
    )
    if prog is not None:
        q = q.where(AnalystSegniEntry.progression_id == prog.id)
    touched = 0
    for pe, e in db.execute(q).all():
        if e.outcome not in SETTLED:
            continue
        if pe.outcome == e.outcome and pe.profit is not None:
            continue
        pe.outcome = e.outcome
        pe.profit = S.play_profit(pe.stake, pe.quota, e.outcome)
        if pe.closed_at is None:
            pe.closed_at = _aware(e.settled_at) or now
        touched += 1
    if touched:
        db.flush()
    return touched


def _plays(rows: list[tuple[AnalystSegniEntry, AnalystEntry]]) -> list[S.Play]:
    return [
        S.Play(id=pe.id, stake=S.D(pe.stake), quota=S.D(pe.quota), outcome=pe.outcome, closed_at=pe.closed_at, kickoff=pe.kickoff, added_at=pe.added_at)
        for pe, _ in rows
    ]


def state(db: Session, prog: AnalystSegniProgression) -> tuple[S.State, list[tuple[AnalystSegniEntry, AnalystEntry]]]:
    rows = _rows(db, prog)
    return S.replay(prog.initial_bank, _plays(rows), _aware(prog.opened_at)), rows


def _in_play(rows: list[tuple[AnalystSegniEntry, AnalystEntry]]) -> Decimal:
    return S.q2(sum((S.D(pe.stake) for pe, _ in rows if pe.outcome is None), Decimal(0)))


# --- aggiunta e tolta ---------------------------------------------------------------------------------------------


def _in_old_progression(db: Session, entry_id: int) -> bool:
    from app.services.analyst.progression_combo import rows_with_entry

    return bool(rows_with_entry(db, entry_id))


def preconditions(db: Session, prog: AnalystSegniProgression, e: AnalystEntry) -> str | None:
    if e.user_id != prog.user_id:
        return "La giocata non è dell'analista di questa progressione"
    if db.execute(select(AnalystSegniEntry.id).where(AnalystSegniEntry.active_key == e.id)).first() is not None:
        return "La giocata è già in una progressione Segni"
    if _in_old_progression(db, e.id):
        return "La giocata è già nella progressione del Diario: sta in una sola progressione"
    if e.outcome in SETTLED:
        return "La giocata è già chiusa"
    return None


def checks(db: Session, prog: AnalystSegniProgression, e: AnalystEntry, now: datetime, cap_reason: str | None = None) -> dict[str, Any]:
    """I controlli del riquadro di conferma, rifatti dal server alla conferma."""
    spec = S.KINDS[prog.kind]
    st, rows = state(db, prog)
    stake = S.next_stake(st)
    in_play = _in_play(rows)
    cap = S.exposure_cap(st.bank, prog.exposure_pct)
    paused = S.is_paused(st, prog.manual_pause, prog.resumed_at)
    day = rome_day(_aware(e.kickoff), e.match_date)
    same_match = any(_match_key(x) == _match_key(e) for pe, x in rows if x.id != e.id)
    exc = is_exception(db, e)
    reason = (e.exception_reason or "").strip()
    started = _started(e, now) or is_live(e)

    def item(key: str, label: str, fail: str | None) -> dict[str, Any]:
        return {"key": key, "label": label, "ok": fail is None, "reason": fail}

    count = day_limits.check(db, prog.user_id, day, cap_reason, counts=prog.mode == S.MODE_REAL)
    items = [
        item(
            "market",
            f"Segno {spec['sign']}",
            None if e.market_key == spec["market_key"] else f"Solo il segno {spec['sign']}: questa giocata è {e.market_label}",
        ),
        item("quota", f"Quota {S.fmt_quota(e.quota)} ({spec['min_text']})", None if S.quota_ok(prog.kind, e.quota) else "sotto la quota minima"),
        item("not_started", "Gara non ancora iniziata", None if not started else ("Giocata live: non entra" if is_live(e) else "La gara è già iniziata")),
        item("one_per_match", "Prima giocata su questa partita in questa progressione", "già una giocata su questa partita" if same_match else None),
        item(
            "rules",
            f"Eccezione: {reason}" if exc and reason else "Dentro le regole del Diario (non eccezione)",
            None if (not exc) or reason else "Eccezione senza motivo scritto nella giocata",
        ),
        item(
            "exposure",
            f"In gioco dopo: {S.fmt_eur(in_play + stake)} € (massimo {S.fmt_eur(cap)} €, {S.fmt_pct(prog.exposure_pct)}% della cassa)",
            None if S.exposure_ok(st.bank, prog.exposure_pct, in_play, stake) else "esposizione al limite",
        ),
        item("paused", "Progressione attiva", "Progressione in pausa: riparte quando l'amministratore lo conferma" if paused else None),
        count,
    ]
    exc_out = exc
    reason_out = reason or None
    if count.get("exception"):
        exc_out = True
        reason_out = "; ".join(x for x in (reason_out, count["exception"]) if x)
    cur = st.current
    return {
        "kind": prog.kind,
        "progression_id": prog.id,
        "entry_id": e.id,
        "home_team": e.home_team,
        "away_team": e.away_team,
        "market_label": e.market_label,
        "quota": f"{S.q2(e.quota):.2f}",
        "bookmaker": e.bookmaker,
        "kickoff": _iso(e.kickoff),
        "mode": prog.mode,
        "stake": _money(stake),
        "chain_stake": _money(cur.next_stake),
        "stake_capped": stake < cur.next_stake,
        "potential_win": _money(S.q2(stake * (S.D(e.quota) - 1))),
        "bank": _money(st.bank),
        "in_play": _money(in_play),
        "exposure_cap": _money(cap),
        "cycle": cur.number,
        "cycle_base": _money(cur.base),
        "checks": items,
        "ok": all(c["ok"] for c in items),
        "is_exception": exc_out,
        "exception_reason": reason_out,
        "_day": day,
        "_stake": stake,
        "_chain": cur.next_stake,
        "_bank": st.bank,
    }


def _public(chk: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in chk.items() if not k.startswith("_")}


def check_entry(db: Session, prog: AnalystSegniProgression, e: AnalystEntry, now: datetime, cap_reason: str | None = None) -> dict[str, Any]:
    sync(db, prog, now)
    pre = preconditions(db, prog, e)
    chk = checks(db, prog, e, now, cap_reason)
    return {**_public(chk), "blocked": pre, "ok": chk["ok"] and pre is None}


def add_entry(
    db: Session, prog: AnalystSegniProgression, e: AnalystEntry, by: int | None, now: datetime | None = None, cap_reason: str | None = None
) -> dict[str, Any]:
    now = now or _now()
    sync(db, prog, now)
    pre = preconditions(db, prog, e)
    if pre:
        raise ProgressionError(409, pre)
    chk = checks(db, prog, e, now, cap_reason)
    if not chk["ok"]:
        failed = "; ".join(c["reason"] or c["label"] for c in chk["checks"] if not c["ok"])
        raise ProgressionError(409, f"Non si può aggiungere: {failed}")
    pe = AnalystSegniEntry(
        progression_id=prog.id,
        entry_id=e.id,
        active_key=e.id,
        day=chk["_day"],
        kickoff=e.kickoff,
        quota=S.D(e.quota),
        bookmaker=(e.bookmaker or None),
        mode=prog.mode,
        stake=chk["_stake"],
        chain_stake=chk["_chain"],
        cycle_no=chk["cycle"],
        cycle_base=S.D(chk["cycle_base"]),
        bank_at_insert=chk["_bank"],
        is_exception=bool(chk["is_exception"]),
        exception_reason=chk["exception_reason"],
        added_at=now,
        added_by=by,
    )
    db.add(pe)
    who = names(db, {prog.user_id}).get(prog.user_id, "L'analista")
    log(
        db, prog.id, by, "aggiunta",
        f"{who} mette in {S.KINDS[prog.kind]['title']} {e.home_team} – {e.away_team}, {e.market_label} a {S.fmt_quota(e.quota)} "
        f"({e.bookmaker or 'book n.d.'}): puntata {S.fmt_eur(pe.stake)} € (ciclo {pe.cycle_no}, base {S.fmt_eur(pe.cycle_base)} €)"
        + (f", ridotta dal tetto del 10% (catena {S.fmt_eur(pe.chain_stake)} €)" if chk["stake_capped"] else "")
        + (f". Eccezione: {pe.exception_reason}" if pe.is_exception else "."),
        now,
    )
    db.commit()
    return _public(chk)


def remove_entry(db: Session, prog: AnalystSegniProgression, entry_id: int, reason: str, by: int | None, now: datetime | None = None) -> None:
    """Si toglie solo prima del via, con il motivo (almeno 5 caratteri). La riga resta nel database, segnata tolta."""
    now = now or _now()
    pe = db.execute(
        select(AnalystSegniEntry).where(AnalystSegniEntry.progression_id == prog.id, AnalystSegniEntry.active_key == entry_id)
    ).scalar_one_or_none()
    if pe is None:
        raise ProgressionError(404, "Giocata non in questa progressione")
    e = db.get(AnalystEntry, pe.entry_id)
    if e is not None and (_started(e, now) or pe.outcome is not None):
        raise ProgressionError(409, "La gara è iniziata: non si toglie più")
    why = (reason or "").strip()
    if len(why) < REMOVE_MIN:
        raise ProgressionError(400, f"Scrivi il motivo (almeno {REMOVE_MIN} caratteri)")
    pe.removed_at = now
    pe.removed_by = by
    pe.remove_reason = why
    pe.active_key = None
    title = f"{e.home_team} – {e.away_team}" if e is not None else f"giocata {entry_id}"
    log(db, prog.id, by, "tolta", f"Tolta {title} ({S.fmt_eur(pe.stake)} €): {why}", now)
    db.commit()


# --- amministratore ------------------------------------------------------------------------------------------------


def set_exposure(db: Session, prog: AnalystSegniProgression, pct: Any, by: int | None, now: datetime | None = None) -> None:
    """Esposizione: 10, 12, 15, 18 o 20%. Mai oltre il 20% (21% rifiutato)."""
    if not S.exposure_valid(pct):
        raise ProgressionError(400, "Esposizione non valida: 10, 12, 15, 18 o 20% (mai oltre il 20%)")
    before = S.D(prog.exposure_pct)
    prog.exposure_pct = S.D(pct)
    log(db, prog.id, by, "esposizione", f"Esposizione {S.fmt_pct(before)}% → {S.fmt_pct(pct)}%", now)
    db.commit()


def set_mode(db: Session, prog: AnalystSegniProgression, mode: str, by: int | None, now: datetime | None = None) -> None:
    if mode not in (S.MODE_REAL, S.MODE_PAPER):
        raise ProgressionError(400, "Modalità non valida: reale o carta")
    before = prog.mode
    prog.mode = mode
    log(db, prog.id, by, "modalita", f"Modalità {before} → {mode} (vale dalle prossime giocate)", now)
    db.commit()


def set_pause(db: Session, prog: AnalystSegniProgression, action: str, by: int | None, now: datetime | None = None) -> None:
    """pause: in pausa a mano. resume: l'amministratore conferma la ripartenza (anche dopo lo stop generale)."""
    now = now or _now()
    if action == "pause":
        prog.manual_pause = True
        log(db, prog.id, by, "pausa", "Messa in pausa dall'amministratore", now)
    elif action == "resume":
        st, _ = state(db, prog)
        prog.manual_pause = False
        prog.resumed_at = now
        log(db, prog.id, by, "ripartita", f"Ripartenza confermata dall'amministratore con cassa {S.fmt_eur(st.bank)} €", now)
    else:
        raise ProgressionError(404, "Azione sconosciuta")
    db.commit()


# --- letture ---------------------------------------------------------------------------------------------------------


def _cycle_payload(c: S.Cycle) -> dict[str, Any]:
    return {
        "number": c.number,
        "started_at": _iso(c.started_at),
        "ended_at": _iso(c.ended_at),
        "reason": c.reason,
        "reason_label": S.REASON_LABELS.get(c.reason or "", None),
        "bank_start": _money(c.bank_start),
        "bank_end": _money(c.bank_end),
        "cycle_bank": _money(c.cycle_bank),
        "base": _money(c.base),
        "games": c.games,
        "won": c.won,
        "lost": c.lost,
        "void": c.void,
        "pnl": _money(c.pnl),
        "stop_win": _money(c.stop_win),
        "stop_loss": _money(-c.stop_loss),
    }


def _row_payload(pe: AnalystSegniEntry, e: AnalystEntry, res: S.PlayResult | None, n: int) -> dict[str, Any]:
    state_ = "in_corso" if pe.outcome is None else {"won": "vinta", "lost": "persa", "void": "nulla"}.get(pe.outcome, "nulla")
    return {
        "n": n,
        "row_id": pe.id,
        "entry_id": e.id,
        "day": pe.day.isoformat(),
        "kickoff": _iso(pe.kickoff),
        "home_team": e.home_team,
        "away_team": e.away_team,
        "league_name": e.league_name,
        "market_label": e.market_label,
        "quota": f"{S.q2(pe.quota):.2f}",
        "low_quota": S.q2(pe.quota) < LOW_QUOTA,
        "bookmaker": pe.bookmaker,
        "mode": pe.mode,
        "stake": _money(pe.stake),
        "chain_stake": _money(pe.chain_stake),
        "cycle_at_insert": pe.cycle_no,
        "bank_at_insert": _money(pe.bank_at_insert),
        "state": state_,
        "profit": _money(pe.profit),
        "closed_at": _iso(pe.closed_at),
        "close_order": res.order if res else None,
        "cycle": res.cycle if res else None,
        "bank_after": _money(res.bank_after) if res else None,
        "next_after": _money(res.next_after) if res else None,
        "cycle_closed": res.cycle_closed if res else None,
        "clv": None if e.clv is None else round(float(e.clv), 4),
        "closing_quota": None if e.closing_quota is None else f"{e.closing_quota:.2f}",
        "closing_prob": None if e.closing_prob is None else round(float(e.closing_prob), 4),
        "result_ht": e.result_ht,
        "result_ft": e.result_ft,
        "is_exception": bool(pe.is_exception),
        "exception_reason": pe.exception_reason,
        "added_at": _iso(pe.added_at),
    }


def detail(db: Session, prog: AnalystSegniProgression, now: datetime | None = None, *, with_log: bool = True) -> dict[str, Any]:
    """Il riquadro di una progressione: conti, ciclo in corso, righe, registro dei cicli (immagine 2 del 16/12)."""
    now = now or _now()
    st, rows = state(db, prog)
    spec = S.KINDS[prog.kind]
    cur = st.current
    in_play = _in_play(rows)
    closed = [(pe, e) for pe, e in rows if pe.outcome in SETTLED]
    decided = [(pe, e) for pe, e in closed if pe.outcome != "void"]
    with_prob = [e for _, e in decided if e.closing_prob is not None]
    clvs = [float(e.clv) for _, e in closed if e.outcome != "void" and e.clv is not None]
    stop_level = S.general_stop_level(prog.initial_bank)
    paused = S.is_paused(st, prog.manual_pause, prog.resumed_at)
    ordered = sorted(rows, key=lambda t: (_aware(t[0].added_at) or now, t[0].id))
    payload_rows = [_row_payload(pe, e, st.plays.get(pe.id), i) for i, (pe, e) in enumerate(ordered, start=1)]
    out: dict[str, Any] = {
        "id": prog.id,
        "kind": prog.kind,
        "title": spec["title"],
        "market_key": spec["market_key"],
        "min_text": spec["min_text"],
        "closes": spec["closes"],
        "user_id": prog.user_id,
        "user_name": names(db, {prog.user_id}).get(prog.user_id),
        "mode": prog.mode,
        "paper": prog.mode == S.MODE_PAPER,
        "paused": paused,
        "manual_pause": bool(prog.manual_pause),
        "general_stop_hit": st.last_general_stop_at is not None and paused and not prog.manual_pause,
        "resumed_at": _iso(prog.resumed_at),
        "opened_at": _iso(prog.opened_at),
        "initial_bank": _money(prog.initial_bank),
        "bank": _money(st.bank),
        "in_play": _money(in_play),
        "available": _money(st.bank - in_play),
        "exposure_pct": S.fmt_pct(prog.exposure_pct),
        "exposure_cap": _money(S.exposure_cap(st.bank, prog.exposure_pct)),
        "exposure_options": [S.fmt_pct(x) for x in S.EXPOSURE_OPTIONS],
        "cycle": {
            **_cycle_payload(cur),
            "games_of": S.CYCLE_GAMES,
            "next_stake": _money(cur.next_stake),
            "half": _money(cur.half),
            "quarter": _money(cur.quarter),
            "to_stop_win": _money(cur.stop_win - cur.pnl),
            "to_stop_loss": _money(cur.pnl + cur.stop_loss),
        },
        "next_stake": _money(S.next_stake(st)),
        "stake_cap": _money(S.pct_of(st.bank, S.STAKE_CAP_PCT)),
        "general_stop": _money(stop_level),
        "general_stop_distance": _money(st.bank - stop_level),
        "won": sum(1 for pe, _ in closed if pe.outcome == "won"),
        "lost": sum(1 for pe, _ in closed if pe.outcome == "lost"),
        "void": sum(1 for pe, _ in closed if pe.outcome == "void"),
        "open": sum(1 for pe, _ in rows if pe.outcome is None),
        # vinte contro attese: la somma delle probabilita' di chiusura senza margine (solo gare con chiusura letta)
        "expected_wins": round(sum(float(e.closing_prob) for e in with_prob), 2) if with_prob else None,
        "expected_wins_on": len(with_prob),
        "won_with_prob": sum(1 for e in with_prob if e.outcome == "won"),
        "clv_avg": round(sum(clvs) / len(clvs), 4) if clvs else None,
        "clv_n": len(clvs),
        "rows": payload_rows,
        "cycles": [_cycle_payload(c) for c in st.cycles],
        "rules": {
            "cycle_bank_pct": f"{S.CYCLE_BANK_PCT:g}",
            "base_pct": f"{S.BASE_PCT:g}",
            "stop_win_pct": f"{S.STOP_WIN_PCT:g}",
            "stop_loss_pct": f"{S.STOP_LOSS_PCT:g}",
            "general_stop_pct": f"{S.GENERAL_STOP_PCT:g}",
            "stake_cap_pct": f"{S.STAKE_CAP_PCT:g}",
            "cycle_games": S.CYCLE_GAMES,
        },
    }
    if with_log:
        logs = db.execute(
            select(AnalystSegniLog).where(AnalystSegniLog.progression_id == prog.id).order_by(AnalystSegniLog.at.desc(), AnalystSegniLog.id.desc()).limit(60)
        ).scalars().all()
        who = names(db, {x.user_id for x in logs})
        out["log"] = [{"at": _iso(x.at), "action": x.action, "detail": x.detail, "user_name": who.get(x.user_id or 0)} for x in logs]
    return out


def board(db: Session, user_id: int | None, now: datetime | None = None) -> dict[str, Any]:
    """Tutte le progressioni Segni visibili (dell'analista, o di tutti per l'amministratore), per analista."""
    now = now or _now()
    sync(db, None, now)
    db.commit()
    progs = all_progressions(db, user_id)
    by_user: dict[int, dict[str, Any]] = {}
    for p in progs:
        slot = by_user.setdefault(p.user_id, {"user_id": p.user_id, "user_name": names(db, {p.user_id}).get(p.user_id), "X": None, "XPT": None})
        slot[p.kind] = detail(db, p, now)
    return {"analysts": list(by_user.values())}


def api_read(db: Session, kind: str, user_id: int | None, now: datetime | None = None) -> dict[str, Any]:
    """GET in sola lettura per il CF (punto 7 del 16/12): righe, cicli e stato di ogni progressione di un tipo."""
    now = now or _now()
    sync(db, None, now)
    db.commit()
    progs = [p for p in all_progressions(db, user_id) if p.kind == kind]
    return {"kind": kind, "title": S.KINDS[kind]["title"], "generated_at": now.isoformat(), "progressions": [detail(db, p, now) for p in progs]}


def entry_fields(db: Session, entries: list[AnalystEntry], now: datetime) -> dict[int, dict[str, Any] | None]:
    """Campo aggiunto alle giocate del Diario: per le X e le X PT, dove sono finite. Dal 20/12/2026 entrano da sole
    (segni_auto.py): «in» la progressione Segni, «carta» con il motivo, «tolta» con il motivo. Le giocate salvate prima
    del 20/12 e mai messe in una progressione Segni: None (non si aggiungono piu' a mano)."""
    wanted = [e for e in entries if e.market_key in S.KIND_BY_MARKET]
    if not wanted:
        return {}
    users = {e.user_id for e in wanted}
    progs = {(p.user_id, p.kind): p for p in db.execute(select(AnalystSegniProgression).where(AnalystSegniProgression.user_id.in_(users))).scalars()}
    rows: dict[int, AnalystSegniEntry] = {}
    for pe in db.execute(
        select(AnalystSegniEntry).where(AnalystSegniEntry.entry_id.in_([e.id for e in wanted])).order_by(AnalystSegniEntry.id)
    ).scalars():
        rows[pe.entry_id] = pe  # l'ultima riga della giocata (attiva o tolta)
    out: dict[int, dict[str, Any] | None] = {}
    for e in wanted:
        kind = S.KIND_BY_MARKET[e.market_key]
        prog = progs.get((e.user_id, kind))
        auto = getattr(e, "segni_json", None) or None
        pe = rows.get(e.id)
        base = {
            "kind": kind,
            "title": S.KINDS[kind]["title"],
            "progression_id": prog.id if prog is not None else None,
            "paper": prog is not None and prog.mode == S.MODE_PAPER,
        }
        started = _started(e, now) or is_live(e)
        if pe is not None and pe.removed_at is None:
            out[e.id] = {**base, "state": "in", "stake": _money(pe.stake), "can_remove": not started and pe.outcome is None, "reason": None}
        elif pe is not None:
            out[e.id] = {**base, "state": "tolta", "stake": None, "can_remove": False, "reason": pe.remove_reason}
        elif auto and auto.get("dest") == "carta":
            out[e.id] = {**base, "state": "carta", "stake": None, "can_remove": False, "reason": auto.get("reason")}
        else:
            out[e.id] = None
    return out
