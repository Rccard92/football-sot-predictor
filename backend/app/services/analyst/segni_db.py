"""Progressioni Segni X e Segni X PT: letture e scritture (i calcoli sono in segni.py).

Prompt del 16/12/2026 e risposte di Giovanni del 17/12/2026 (docs/regole/REGOLE_16DIC_2026.md).
- le giocate vengono dal Diario; la puntata la calcola il tool all'aggiunta e non cambia piu';
- gli esiti seguono la chiusura delle giocate gia' esistente (Diario e chiusura in diretta): sync() li copia sulle righe,
  con il momento di chiusura della giocata (entry.settled_at), che decide l'ordine della catena;
- una giocata sta in una sola progressione (Segni o quella del 05/12);
- ogni scrittura lascia una riga nel registro (analyst_segni_log).

Cassa unica dal 20/12/2026 (cassa_unica.py): niente piu' cassa propria. Cassa del ciclo e base vengono dalla cassa
della progressione normale dell'analista; esposizione (10%, fino al 20% dalle regole), tetto del giorno 12% e stop del
mese sono quelli della cassa unica; senza progressione normale aperta la giocata resta sulla carta.

In PROVA dal 30/12/2026 (Word unico, punto 8): mode «carta» = prova. Le giocate in prova usano la cassa di prova
dell'analista (paper_bank.py), una sola per X e X PT: cassa, esposizione e stop del mese con le stesse percentuali.
La catena continua com'e'; un ciclo che nasce in prova parte dal 20% della cassa di prova. Il ritorno ai soldi veri lo
decide solo l'amministratore.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystEntry
from app.models.analyst_progression import PROG_ACTIVE
from app.models.analyst_segni import AnalystSegniEntry, AnalystSegniLog, AnalystSegniProgression
from app.services.analyst import cassa_unica as cu
from app.services.analyst import day_limits
from app.services.analyst import paper_bank as pb
from app.services.analyst import progression_db as pdb
from app.services.analyst import progression as calc
from app.services.analyst import segni as S
from app.services.analyst.live_entries import is_live
from app.services.analyst.progression import rome_day
from app.services.analyst.progression_db import ProgressionError, _match_key, _started, is_exception, names

SETTLED = ("won", "lost", "void")
REMOVE_MIN = 5
LOW_QUOTA = Decimal("1.45")  # etichetta rossa «SOTTO 1,45» (Capitolo 2 del 16/12/2026)
EXPOSURE_UNIFIED = "Le Segni usano l'esposizione della cassa unica: si cambia nelle regole delle progressioni (dal 10 al 20%)"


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
    """Apre la progressione di un analista. Dal 20/12/2026 si apre da sola alla prima X o X PT salvata (segni_auto.py,
    by=None); l'amministratore non la apre piu' a mano. initial_bank e' solo un ricordo: con la cassa unica si passa la
    cassa unica di quel momento, e i cicli la rileggono sempre dalla progressione normale."""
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
    if spec["start_mode"] == S.MODE_PAPER and pb.open_bank(db, user_id, now) is not None:
        _open_span(prog, now)
    who = names(db, {user_id}).get(user_id, f"analista {user_id}")
    how = "aperta da sola alla prima giocata" if by is None else "attivata"
    mode = MODE_TEXT[spec["start_mode"]]
    if cu.normal_progression(db, user_id) is not None:
        money = f"cassa unica dell'analista {S.fmt_eur(bank)} €"
    else:
        money = f"cassa iniziale {S.fmt_eur(bank)} €"
    log(db, prog.id, by, "attivata", f"{spec['title']} di {who} {how}: {money}, {mode}", now)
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


def sync(
    db: Session, prog: AnalystSegniProgression | None = None, now: datetime | None = None, *, user_id: int | None = None, check_stop: bool = True
) -> int:
    """Le righe prendono l'esito della giocata del Diario (anche se e' stato corretto dopo). Restituisce le righe toccate.
    Cassa unica (20/12/2026): un esito a soldi veri cambia la cassa della progressione normale, che controlla subito lo
    stop del mese (check_stop=False quando chiama la progressione normale, che lo controlla da se')."""
    now = now or _now()
    q = (
        select(AnalystSegniEntry, AnalystEntry)
        .join(AnalystEntry, AnalystEntry.id == AnalystSegniEntry.entry_id)
        .where(AnalystSegniEntry.removed_at.is_(None))
    )
    if prog is not None:
        q = q.where(AnalystSegniEntry.progression_id == prog.id)
    if user_id is not None:
        q = q.join(AnalystSegniProgression, AnalystSegniProgression.id == AnalystSegniEntry.progression_id).where(
            AnalystSegniProgression.user_id == int(user_id)
        )
    touched = 0
    users: set[int] = set()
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
        if pe.mode == S.MODE_REAL:
            users.add(int(e.user_id))
    if touched:
        db.flush()
    if check_stop:
        for uid in users:
            nprog = cu.normal_progression(db, uid)
            if nprog is not None:
                pdb._check_stop(db, nprog, now)
    return touched


MODE_TEXT = {S.MODE_REAL: "soldi veri", S.MODE_PAPER: "in prova"}


def _parse(raw: Any) -> datetime | None:
    try:
        return _aware(datetime.fromisoformat(str(raw)))
    except ValueError:
        return None


def _open_span(prog: AnalystSegniProgression, now: datetime) -> None:
    spans = [list(x) for x in (prog.paper_spans or [])]
    if not spans or spans[-1][1] is not None:
        prog.paper_spans = [*spans, [_iso(now), None]]


def _close_span(prog: AnalystSegniProgression, now: datetime) -> None:
    spans = [list(x) for x in (prog.paper_spans or [])]
    if spans and spans[-1][1] is None:
        spans[-1][1] = _iso(now)
        prog.paper_spans = spans


def in_paper(prog: AnalystSegniProgression, when: datetime | None) -> bool:
    """In quel momento la progressione era in prova (con la cassa di prova)."""
    w = _aware(when) or _now()
    for start, end in prog.paper_spans or []:
        a, b = _parse(start), _parse(end) if end else None
        if a is not None and a <= w and (b is None or w < b):
            return True
    return False


def _bank_fn(db: Session, prog: AnalystSegniProgression) -> Callable[[datetime | None], Decimal] | None:
    """La cassa in un momento (per l'inizio dei cicli), o None senza progressione normale aperta: quella di prova se in
    quel momento la progressione era in prova, altrimenti la cassa unica."""
    nprog = cu.normal_progression(db, prog.user_id)
    if nprog is None:
        return None
    paper = pb.get(db, prog.user_id) if prog.paper_spans else None
    seen: dict[Any, Decimal] = {}

    def at(when: datetime | None) -> Decimal:
        if when not in seen:
            seen[when] = pb.bank_at(db, paper, when) if paper is not None and in_paper(prog, when) else cu.bank_at(db, nprog, when)
        return seen[when]

    return at


def unified(db: Session, user_id: int, now: datetime) -> tuple[Any, Any, dict[str, Any]]:
    """(progressione normale, suo stato, regole) della cassa unica; (None, None, regole) se non c'e'."""
    rules = pdb.load_rules(db)
    nprog = cu.normal_progression(db, user_id)
    if nprog is None:
        return None, None, rules
    return nprog, pdb.state(db, nprog, now, rules), rules


def _plays(rows: list[tuple[AnalystSegniEntry, AnalystEntry]]) -> list[S.Play]:
    return [
        S.Play(id=pe.id, stake=S.D(pe.stake), quota=S.D(pe.quota), outcome=pe.outcome, closed_at=pe.closed_at, kickoff=pe.kickoff, added_at=pe.added_at)
        for pe, _ in rows
    ]


def state(db: Session, prog: AnalystSegniProgression) -> tuple[S.State, list[tuple[AnalystSegniEntry, AnalystEntry]]]:
    rows = _rows(db, prog) if prog.id is not None else []
    return S.replay(prog.initial_bank, _plays(rows), _aware(prog.opened_at), _bank_fn(db, prog)), rows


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
    """I controlli del riquadro di conferma, rifatti dal server alla conferma. Cassa unica (20/12/2026): puntata con il
    tetto del 10% della cassa unica; con soldi veri esposizione, stop del mese e tetto del giorno 12% sono quelli della
    progressione normale (contano normali + Segni); senza progressione normale aperta: «nessuna cassa aperta»."""
    spec = S.KINDS[prog.kind]
    st, rows = state(db, prog)
    nprog, nst, rules = unified(db, prog.user_id, now)
    real = prog.mode == S.MODE_REAL
    ps = _paper_state(db, prog, nprog, rules, now)
    bank = ps.bank if ps is not None else S.q2(nst.bank_now) if nst is not None else st.bank
    stake = S.next_stake(st, bank)
    in_play = _in_play(rows)
    paused = S.is_paused(st, prog.manual_pause, prog.resumed_at)
    stopped = real and nprog is not None and nprog.status != PROG_ACTIVE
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
        item("bank", "Cassa unica aperta (progressione dell'analista)", cu.NO_BANK if nprog is None else None),
    ]
    cap = ps.cap if ps is not None else nst.cap if nst is not None else S.exposure_cap(bank, rules["exposure_cap_pct"])
    exposure_after = (ps.exposure if ps is not None else nst.exposure if nst is not None else Decimal(0)) + stake
    if nst is not None and real and not stopped:
        money = pdb._bank_checks(nprog, nst, rules, stake, day, nst.rows)
        exp = money["exposure"]
        items += [
            {**exp, "label": f"Esposizione dopo (normali + Segni): {S.fmt_eur(exposure_after)} € (massimo {S.fmt_eur(cap)} €)",
             "reason": None if exp["ok"] else "esposizione al limite"},
            money["stop"],
            money["day"],
        ]
    elif nst is not None and not real:
        # in prova: stesse percentuali, sulla cassa di prova; la cassa vera e i suoi tetti non cambiano
        worst = (ps.available if ps is not None else bank) - stake
        stop_at = ps.stop if ps is not None else Decimal(0)
        items += [
            item("exposure", f"PROVA · esposizione dopo: {S.fmt_eur(exposure_after)} € (massimo {S.fmt_eur(cap)} €)",
                 None if exposure_after <= cap else "esposizione di prova al limite"),
            item("stop", f"PROVA · stop del mese della cassa di prova a {S.fmt_eur(stop_at)} €",
                 None if worst > stop_at else "stop del mese della cassa di prova"),
        ]
    items += [
        item(
            "paused",
            "Progressione attiva",
            "Progressione in pausa: riparte quando l'amministratore lo conferma" if paused
            else ("Cassa unica ferma (stop del mese o pausa): riparte con la progressione" if stopped else None),
        ),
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
        "bank": _money(bank),
        "cassa_unica": nprog is not None,
        "in_play": _money(in_play),
        "exposure_after": _money(exposure_after),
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
        "_bank": bank,
    }


def _paper_state(db: Session, prog: AnalystSegniProgression, nprog: Any, rules: dict[str, Any], now: datetime) -> pb.PaperState | None:
    """Cassa di prova della progressione, se e' in prova. Prima della prima giocata in prova (anteprima) la cassa di
    prova ancora non c'e': vale la cassa vera di adesso, senza niente in gioco."""
    if prog.mode != S.MODE_PAPER or nprog is None:
        return None
    ps = pb.state(db, prog.user_id, rules)
    if ps is not None:
        return ps
    bank = cu.bank_at(db, nprog, now)
    return pb.PaperState(
        bank=bank, exposure=Decimal("0.00"), cap=S.exposure_cap(bank, rules["exposure_cap_pct"]),
        stop=calc.stop_level(bank, rules["stop_pct"]), month_start=bank,
    )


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
    # riga del «Registro delle modifiche» (immagine 3 del 20/12/2026), con l'etichetta viola del tipo nella pagina
    mode = MODE_TEXT[pe.mode]
    log(
        db, prog.id, by, "aggiunta",
        f"{who} mette {e.home_team} – {e.away_team}, {e.market_label} a {S.fmt_quota(e.quota)}: "
        f"{S.fmt_eur(pe.stake)} € giocati, {mode} (ciclo {pe.cycle_no})"
        + (f", ridotta dal tetto del 10% (catena {S.fmt_eur(pe.chain_stake)} €)" if chk["stake_capped"] else "")
        + (f". Eccezione: {pe.exception_reason}" if pe.is_exception else ""),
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
    """Esposizione: 10, 12, 15, 18 o 20%. Mai oltre il 20% (21% rifiutato). Dal 20/12/2026 non si usa piu': le Segni
    usano l'esposizione della cassa unica, che l'amministratore cambia nelle regole delle progressioni."""
    raise ProgressionError(409, EXPOSURE_UNIFIED)


def set_mode(
    db: Session, prog: AnalystSegniProgression, mode: str, by: int | None, now: datetime | None = None, *, commit: bool = True
) -> None:
    """In prova o a soldi veri (solo l'amministratore). Vale dalle prossime giocate: quelle gia' messe restano com'erano,
    la catena e il ciclo in corso continuano con la loro cassa del ciclo."""
    now = now or _now()
    if mode not in (S.MODE_REAL, S.MODE_PAPER):
        raise ProgressionError(400, "Modalità non valida: reale o carta")
    if prog.mode == mode and (mode == S.MODE_REAL or in_paper(prog, now)):
        return
    extra = ""
    if mode == S.MODE_PAPER:
        bank = pb.open_bank(db, prog.user_id, now)
        if bank is None:
            raise ProgressionError(409, f"Non si può passare in prova: {cu.NO_BANK}")
        _open_span(prog, now)
        extra = f", cassa di prova {S.fmt_eur(pb.bank_at(db, bank, now))} €"
    else:
        _close_span(prog, now)
    before = prog.mode
    prog.mode = mode
    log(db, prog.id, by, "modalita", f"Da «{MODE_TEXT[before]}» a «{MODE_TEXT[mode]}», dalle prossime giocate{extra}. La catena continua com'è", now)
    if commit:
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


def _mode_stats(rows: list[tuple[AnalystSegniEntry, AnalystEntry]]) -> dict[str, Any]:
    """Vinte ed euro separati fra soldi veri e prova (30/12/2026)."""
    decided = [pe for pe, _ in rows if pe.outcome in ("won", "lost")]
    won = sum(1 for pe in decided if pe.outcome == "won")
    return {
        "played": len(rows),
        "closed": len(decided),
        "won": won,
        "win_pct": round(100 * won / len(decided), 1) if decided else None,
        "profit": _money(sum((S.D(pe.profit) for pe in decided), Decimal(0))),
    }


def _chain_after(cur: S.Cycle) -> tuple[Decimal, Decimal]:
    """Prossima puntata della catena se la prossima chiusa e' vinta / persa (regole del 16/12: -1/4 base mai sotto la
    base, +1/2 base)."""
    return max(cur.base, cur.next_stake - cur.quarter), cur.next_stake + cur.half


def detail(db: Session, prog: AnalystSegniProgression, now: datetime | None = None, *, with_log: bool = True) -> dict[str, Any]:
    """Il riquadro di una progressione: conti, ciclo in corso, righe, registro dei cicli (immagine 2 del 16/12).
    Cassa unica (20/12/2026, immagine 4): cassa, esposizione e stop sono quelli della progressione normale; niente cassa
    iniziale propria e niente stop generale a 700 €."""
    now = now or _now()
    st, rows = state(db, prog)
    nprog, nst, rules = unified(db, prog.user_id, now)
    spec = S.KINDS[prog.kind]
    cur = st.current
    in_play = _in_play(rows)
    closed = [(pe, e) for pe, e in rows if pe.outcome in SETTLED]
    decided = [(pe, e) for pe, e in closed if pe.outcome != "void"]
    with_prob = [e for _, e in decided if e.closing_prob is not None]
    clvs = [float(e.clv) for _, e in closed if e.outcome != "void" and e.clv is not None]
    paused = S.is_paused(st, prog.manual_pause, prog.resumed_at)
    ps = _paper_state(db, prog, nprog, rules, now)
    paper_bank = pb.get(db, prog.user_id)
    if ps is not None:
        stopped = ps.stopped
    else:
        stopped = nprog is not None and nprog.status != PROG_ACTIVE
    bank = ps.bank if ps is not None else S.q2(nst.bank_now) if nst is not None else st.bank
    if_won, if_lost = _chain_after(cur)
    cycle_open = [pe for pe, _ in rows if pe.outcome is None]
    ordered = sorted(rows, key=lambda t: (_aware(t[0].added_at) or now, t[0].id))
    payload_rows = [_row_payload(pe, e, st.plays.get(pe.id), i) for i, (pe, e) in enumerate(ordered, start=1)]
    if nprog is not None:
        # cassa unica (Giovanni 20/12/2026): la cassa dopo l'esito e' quella della progressione normale, non la vecchia
        # cassa propria da 1.000 (Asante Kotoko: 946,50, non 996,00). In prova: la cassa di prova dopo l'esito.
        for (pe, _), row in zip(ordered, payload_rows):
            row["bank_after"] = None
            if pe.outcome not in SETTLED or pe.closed_at is None:
                continue
            if pe.mode == S.MODE_REAL:
                row["bank_after"] = _money(cu.bank_at(db, nprog, pe.closed_at))
            elif paper_bank is not None and _aware(pe.added_at) >= _aware(paper_bank.started_at):
                row["bank_after"] = _money(pb.bank_at(db, paper_bank, pe.closed_at))
    if ps is not None:
        exposure_pct, cap, available = S.fmt_pct(rules["exposure_cap_pct"]), ps.cap, ps.available
        general_stop = general_distance = None
    elif nst is not None:
        exposure_pct, cap, available = S.fmt_pct(rules["exposure_cap_pct"]), nst.cap, nst.reference_bank
        general_stop = general_distance = None
    else:  # senza progressione normale: il calcolo di prima, con la cassa propria (le nuove giocate restano sulla carta)
        stop_level = S.general_stop_level(prog.initial_bank)
        exposure_pct, cap, available = S.fmt_pct(prog.exposure_pct), S.exposure_cap(st.bank, prog.exposure_pct), st.bank - in_play
        general_stop, general_distance = stop_level, st.bank - stop_level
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
        "paused": paused or stopped,
        "manual_pause": bool(prog.manual_pause),
        "general_stop_hit": st.last_general_stop_at is not None and paused and not prog.manual_pause,
        "bank_stopped": stopped,
        "resumed_at": _iso(prog.resumed_at),
        "opened_at": _iso(prog.opened_at),
        # cassa unica: la cassa e' quella della progressione normale dell'analista (stessa cifra in tutte e tre)
        "cassa_unica": nprog is not None,
        "progression_id": nprog.id if nprog is not None else None,
        "initial_bank": None if nprog is not None else _money(prog.initial_bank),
        "bank": _money(bank),
        "in_play": _money(in_play),
        "available": _money(available),
        "exposure_pct": exposure_pct,
        "exposure_cap": _money(cap),
        "exposure_open": _money(ps.exposure if ps is not None else nst.exposure if nst is not None else in_play),
        # in prova: le due casse, una accanto all'altra (30/12/2026)
        "real_bank": _money(nst.bank_now) if nst is not None else None,
        "paper_start_bank": _money(paper_bank.start_bank) if paper_bank is not None else None,
        "paper_since": _iso(paper_bank.started_at) if paper_bank is not None else None,
        "month_stop": _money(ps.stop if ps is not None else nst.stop if nst is not None else None),
        "exposure_options": [] if nprog is not None else [S.fmt_pct(x) for x in S.EXPOSURE_OPTIONS],
        "cycle": {
            **_cycle_payload(cur),
            "games_of": S.CYCLE_GAMES,
            "open": len(cycle_open),
            "open_stake": _money(sum((S.D(pe.stake) for pe in cycle_open), Decimal(0))),
            "next_stake": _money(cur.next_stake),
            "next_if_won": _money(if_won),
            "next_if_lost": _money(if_lost),
            "half": _money(cur.half),
            "quarter": _money(cur.quarter),
            "to_stop_win": _money(cur.stop_win - cur.pnl),
            "to_stop_loss": _money(cur.pnl + cur.stop_loss),
        },
        "next_stake": _money(S.next_stake(st, bank)),
        "stake_cap": _money(S.pct_of(bank, S.STAKE_CAP_PCT)),
        "general_stop": _money(general_stop),
        "general_stop_distance": _money(general_distance),
        "won": sum(1 for pe, _ in closed if pe.outcome == "won"),
        "lost": sum(1 for pe, _ in closed if pe.outcome == "lost"),
        "void": sum(1 for pe, _ in closed if pe.outcome == "void"),
        "open": len(cycle_open),
        # vinte contro attese: la somma delle probabilita' di chiusura senza margine (solo gare con chiusura letta)
        "expected_wins": round(sum(float(e.closing_prob) for e in with_prob), 2) if with_prob else None,
        "expected_wins_on": len(with_prob),
        "won_with_prob": sum(1 for e in with_prob if e.outcome == "won"),
        "clv_avg": round(sum(clvs) / len(clvs), 4) if clvs else None,
        "clv_n": len(clvs),
        "by_mode": {m: _mode_stats([(pe, e) for pe, e in rows if pe.mode == m]) for m in (S.MODE_REAL, S.MODE_PAPER)},
        "rows": payload_rows,
        "cycles": [_cycle_payload(c) for c in st.cycles],
        "rules": {
            "cycle_bank_pct": f"{S.CYCLE_BANK_PCT:g}",
            "base_pct": f"{S.BASE_PCT:g}",
            "stop_win_pct": f"{S.STOP_WIN_PCT:g}",
            "stop_loss_pct": f"{S.STOP_LOSS_PCT:g}",
            "stake_cap_pct": f"{S.STAKE_CAP_PCT:g}",
            "exposure_pct": exposure_pct,
            "day_cap_pct": f"{S.D(rules['day_cap_pct']):g}",
            "month_stop_pct": f"{S.D(rules['stop_pct']):g}",
            "cycle_games": S.CYCLE_GAMES,
        },
    }
    if nprog is None:
        out["rules"]["general_stop_pct"] = f"{S.GENERAL_STOP_PCT:g}"
    if with_log:
        logs = db.execute(
            select(AnalystSegniLog).where(AnalystSegniLog.progression_id == prog.id).order_by(AnalystSegniLog.at.desc(), AnalystSegniLog.id.desc()).limit(60)
        ).scalars().all()
        who = names(db, {x.user_id for x in logs})
        out["log"] = [{"at": _iso(x.at), "action": x.action, "detail": x.detail, "user_name": who.get(x.user_id or 0)} for x in logs]
    return out


def preview(db: Session, user_id: int, kind: str, now: datetime) -> dict[str, Any]:
    """Riquadro vuoto (immagine 4): «nessuna giocata ancora», con cassa del ciclo e base sulla cassa unica di oggi."""
    nprog = cu.normal_progression(db, user_id)
    paper = pb.get(db, user_id) if S.KINDS[kind]["start_mode"] == S.MODE_PAPER else None
    bank = None
    if nprog is not None:
        bank = pb.bank_at(db, paper, now) if paper is not None else cu.bank_at(db, nprog, now)
    c = S.new_cycle(1, bank, now) if bank is not None else None
    return {
        "kind": kind,
        "title": S.KINDS[kind]["title"],
        "min_text": S.KINDS[kind]["min_text"],
        "mode": S.KINDS[kind]["start_mode"],
        "cassa_unica": nprog is not None,
        "bank": _money(bank),
        "cycle_bank": _money(c.cycle_bank) if c else None,
        "base": _money(c.base) if c else None,
        "stop_win": _money(c.stop_win) if c else None,
        "stop_loss": _money(-c.stop_loss) if c else None,
        "games_of": S.CYCLE_GAMES,
    }


def mini(db: Session, user_id: int, now: datetime) -> dict[str, Any]:
    """Riga piccola sotto ogni analista in «Tutte le casse» (immagine 2 del 20/12): per X e X PT ciclo, giocate del
    ciclo, in corso e prossima puntata, oppure «nessuna giocata ancora»."""
    out: dict[str, Any] = {}
    for kind in (S.KIND_X, S.KIND_XPT):
        p = progression(db, user_id, kind)
        rows = _rows(db, p) if p is not None else []
        if p is None or not rows:
            pv = preview(db, user_id, kind, now)
            out[kind] = {"kind": kind, "label": cu.SEGNI_LABELS[kind], "empty": True, "mode": p.mode if p else pv["mode"], "cycle": 1,
                         "games": 0, "games_of": S.CYCLE_GAMES, "open": 0, "open_stake": "0.00", "base": pv["base"], "next_stake": pv["base"]}
            continue
        d = detail(db, p, now, with_log=False)
        c = d["cycle"]
        out[kind] = {"kind": kind, "label": cu.SEGNI_LABELS[kind], "empty": False, "mode": p.mode, "cycle": c["number"], "games": c["games"],
                     "games_of": S.CYCLE_GAMES, "open": c["open"], "open_stake": c["open_stake"], "base": c["base"], "next_stake": d["next_stake"]}
    return out


def log_items(db: Session, limit: int = 40) -> list[dict[str, Any]]:
    """Le righe del registro Segni per il «Registro delle modifiche» di «Tutte le casse», con l'etichetta del tipo."""
    rows = db.execute(
        select(AnalystSegniLog, AnalystSegniProgression.kind)
        .join(AnalystSegniProgression, AnalystSegniProgression.id == AnalystSegniLog.progression_id, isouter=True)
        .order_by(AnalystSegniLog.at.desc(), AnalystSegniLog.id.desc())
        .limit(limit)
    ).all()
    who = names(db, {lg.user_id for lg, _ in rows if lg.user_id})
    return [
        {
            "at": _iso(lg.at),
            "user_name": who.get(lg.user_id) if lg.user_id else "Sistema",
            "action": lg.action,
            "detail": lg.detail,
            "segni_label": cu.SEGNI_LABELS.get(kind or "", "Segni"),
        }
        for lg, kind in rows
    ]


def board(db: Session, user_id: int | None, now: datetime | None = None) -> dict[str, Any]:
    """Le progressioni Segni visibili (dell'analista, o di tutti per l'amministratore), per analista. Dal 20/12/2026 c'e'
    ogni analista con la cassa unica aperta, anche senza Segni: i riquadri vuoti hanno la loro anteprima (previews)."""
    now = now or _now()
    sync(db, None, now)
    db.commit()
    progs = all_progressions(db, user_id)
    by_user: dict[int, dict[str, Any]] = {}

    def slot(uid: int) -> dict[str, Any]:
        return by_user.setdefault(uid, {"user_id": uid, "user_name": names(db, {uid}).get(uid), "X": None, "XPT": None, "previews": {}})

    from app.models.analyst_progression import PROG_CLOSED, AnalystProgression

    q = select(AnalystProgression.user_id).where(AnalystProgression.status != PROG_CLOSED)
    if user_id is not None:
        q = q.where(AnalystProgression.user_id == user_id)
    for uid in sorted({int(u) for u in db.execute(q).scalars()}):
        slot(uid)
    for p in progs:
        slot(p.user_id)[p.kind] = detail(db, p, now)
    for uid, s in by_user.items():
        for kind in (S.KIND_X, S.KIND_XPT):
            if s[kind] is None:
                s["previews"][kind] = preview(db, uid, kind, now)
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
