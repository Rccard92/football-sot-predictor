"""Progressioni del Diario: letture e scritture sul database (i calcoli sono in progression.py).

- gli esiti seguono la chiusura delle giocate gia' esistente (settle_entries): la riga calcola l'utile sulla
  propria puntata, la puntata della giocata (analyst_entries.stake) non si tocca;
- ensure_month_closes chiude i mesi passati e si puo' rifare senza danni: la chiamano tutte le letture delle
  progressioni e il cron leggero delle 00:05;
- ogni scrittura lascia una riga nel registro (analyst_progression_log).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystEntry, AnalystEntryReview, AnalystSetting
from app.models.analyst_progression import (
    MONTH_APPROVED,
    MONTH_TO_APPROVE,
    PROG_ACTIVE,
    PROG_CLOSED,
    PROG_PAUSED,
    PROG_STOP,
    AnalystProgression,
    AnalystProgressionEntry,
    AnalystProgressionLog,
    AnalystProgressionMonth,
)
from app.models.app_user import ROLE_ADMIN, AppUser
from app.services.analyst import cassa_unica as cu
from app.services.analyst import day_limits
from app.services.analyst import progression as calc
from app.services.analyst import progression_combo as combo
from app.services.analyst.leagues import league_admitted
from app.services.analyst.live_entries import add_open as live_add_open
from app.services.analyst.late_entries import is_late, late_text
from app.services.analyst.live_entries import annulled_text, badge_text, is_live, live_payload
from app.services.analyst.live_settle import live_note
from app.services.reserve_teams import reserve_in

STATUS_LABELS = {PROG_ACTIVE: "Attiva", PROG_PAUSED: "In pausa", PROG_STOP: "Stop del mese", PROG_CLOSED: "Chiusa"}
MONTH_STATUS_LABELS = {MONTH_TO_APPROVE: "Da approvare", MONTH_APPROVED: "Approvata", "aperto": "Aperto"}
REMOVE_MIN = 5
SETTLED = ("won", "lost", "void")
LOW_QUOTA = Decimal("1.45")  # Capitolo 2 del 16/12/2026: etichetta rossa «SOTTO 1,45», nessun blocco


class ProgressionError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _money(v: Any) -> str | None:
    return None if v is None else f"{calc.q2(v):.2f}"


# --- regole e registro ----------------------------------------------------------------------------


def load_rules(db: Session) -> dict[str, Any]:
    row = db.get(AnalystSetting, calc.RULES_KEY)
    return calc.normalize_rules(row.value_json if row else None)


def save_rules(db: Session, raw: dict[str, Any], user_id: int | None, now: datetime | None = None) -> dict[str, Any]:
    try:
        rules = calc.validate_rules(raw)
    except ValueError as exc:
        raise ProgressionError(400, str(exc)) from None
    before = load_rules(db)
    row = db.get(AnalystSetting, calc.RULES_KEY)
    if row is None:
        db.add(AnalystSetting(key=calc.RULES_KEY, value_json=rules, updated_by=user_id))
    else:
        row.value_json = rules
        row.updated_by = user_id
    changed = [f"{k}: {before.get(k)} → {rules[k]}" for k in rules if str(before.get(k)) != str(rules[k])]
    log(db, None, user_id, "regole", "Regole modificate: " + ("; ".join(changed) or "nessun cambio"), now)
    db.commit()
    return rules


def log(db: Session, progression_id: int | None, user_id: int | None, action: str, detail: str, now: datetime | None = None) -> None:
    db.add(AnalystProgressionLog(progression_id=progression_id, user_id=user_id, action=action, detail=detail, at=now or _now()))


def names(db: Session, ids: set[int | None]) -> dict[int, str]:
    clean = {i for i in ids if i}
    if not clean:
        return {}
    rows = db.execute(select(AppUser.id, AppUser.first_name, AppUser.last_name).where(AppUser.id.in_(clean))).all()
    return {uid: f"{fn} {ln}".strip() for uid, fn, ln in rows}


# --- righe ------------------------------------------------------------------------------------------

MODE_REAL, MODE_PAPER = "reale", "carta"
# righe sulla carta: nessuna doppia nuova ci finisce piu' (02/01/2027, la terza aperta si salva normalmente con un avviso)
_REAL_ROW = or_(AnalystProgressionEntry.mode.is_(None), AnalystProgressionEntry.mode != MODE_PAPER)


def paper_combos(db: Session, prog: AnalystProgression) -> list[tuple[AnalystProgressionEntry, AnalystEntry]]:
    """Doppie sulla carta non tolte."""
    return list(
        db.execute(
            select(AnalystProgressionEntry, AnalystEntry)
            .join(AnalystEntry, AnalystEntry.id == AnalystProgressionEntry.entry_id)
            .where(
                AnalystProgressionEntry.progression_id == prog.id,
                AnalystProgressionEntry.removed_at.is_(None),
                AnalystProgressionEntry.mode == MODE_PAPER,
            )
            .order_by(AnalystProgressionEntry.day, AnalystProgressionEntry.id)
        ).all()
    )


def sync_entry_money(pe: AnalystProgressionEntry, e: AnalystEntry) -> None:
    """La scheda della giocata porta la puntata e l'utile del registro (30/12/2026, punti 3 e 4: vale il registro)."""
    if combo.is_combo(pe):
        return
    e.stake = float(calc.q2(pe.stake))
    if pe.profit is not None:
        e.profit = float(calc.q2(pe.profit))


def _rows(db: Session, prog: AnalystProgression, month: date | None = None) -> list[tuple[AnalystProgressionEntry, AnalystEntry]]:
    q = (
        select(AnalystProgressionEntry, AnalystEntry)
        .join(AnalystEntry, AnalystEntry.id == AnalystProgressionEntry.entry_id)
        .where(AnalystProgressionEntry.progression_id == prog.id, AnalystProgressionEntry.removed_at.is_(None), _REAL_ROW)
    )
    if month is not None:
        q = q.where(AnalystProgressionEntry.day >= month, AnalystProgressionEntry.day < calc.next_month(month))
    out = list(db.execute(q).all())
    out.sort(key=lambda t: (t[0].day, _aware(t[0].kickoff) or datetime.min.replace(tzinfo=timezone.utc), t[0].id))
    return out


def _calc_rows(rows: list[tuple[AnalystProgressionEntry, AnalystEntry]]) -> list[calc.Row]:
    return [
        calc.Row(
            day=pe.day, stake=calc.D(pe.stake), profit=None if pe.profit is None else calc.D(pe.profit), kickoff=pe.kickoff, settled_at=pe.settled_at
        )
        for pe, _ in rows
    ]


def calc_rows_all(
    db: Session, prog: AnalystProgression, rows: list[tuple[AnalystProgressionEntry, AnalystEntry]], month: date | None = None
) -> list[calc.Row]:
    """Cassa unica (20/12/2026): le righe dei conti sono quelle della progressione piu' le giocate Segni a soldi veri
    dell'analista nello stesso mese, in coda (le prime len(rows) restano allineate alle righe della progressione)."""
    return _calc_rows(rows) + cu.calc_rows(cu.segni_rows(db, prog.user_id, month or prog.month))


def settle_rows(db: Session, prog: AnalystProgression, now: datetime | None = None) -> int:
    """Le righe aperte prendono l'esito della giocata appena e' chiusa; poi si controlla lo stop del mese. Dal 20/12/2026
    anche le giocate Segni dell'analista (cassa unica): una persa Segni conta per lo stop come una persa normale."""
    now = now or _now()
    touched = 0
    for pe, e in _rows(db, prog) + paper_combos(db, prog):
        if pe.profit is not None:
            continue
        outcome, profit = combo.row_result(db, pe, e)
        if outcome is not None:
            pe.outcome = outcome
            pe.profit = calc.q2(profit)  # euro al centesimo (30/12/2026): la somma delle schede e' l'utile del mese
            pe.settled_at = now
            sync_entry_money(pe, e)
            touched += 1
    if cu.enabled(db):
        from app.services.analyst import segni_db as sdb

        touched += sdb.sync(db, None, now, user_id=prog.user_id, check_stop=False)
    if touched:
        db.flush()
        _check_stop(db, prog, now)
    return touched


def _check_stop(db: Session, prog: AnalystProgression, now: datetime) -> None:
    if prog.status != PROG_ACTIVE:
        return
    rules = load_rules(db)
    rows = calc_rows_all(db, prog, _rows(db, prog, prog.month))
    bank = calc.bank_now(prog.month_start_bank, rows)
    if calc.is_stop(bank, prog.month_start_bank, rules["stop_pct"]):
        prog.status = PROG_STOP
        log(
            db, prog.id, None, "stop",
            f"Stop del mese: cassa {calc.fmt_eur(bank)} € ≤ {calc.fmt_eur(calc.stop_level(prog.month_start_bank, rules['stop_pct']))} €",
            now,
        )


# --- chiusura dei mesi --------------------------------------------------------------------------------


def ensure_month_closes(db: Session, now: datetime | None = None, progression_id: int | None = None) -> int:
    """Chiude i mesi finiti di ogni progressione aperta. Si puo' rifare senza danni: un mese gia' chiuso
    non si chiude due volte (vincolo progression_id + month). Un mese con giocate ancora in corso aspetta."""
    now = now or _now()
    current = calc.month_of(calc.rome_day(now))
    rules = load_rules(db)
    q = select(AnalystProgression).where(AnalystProgression.status != PROG_CLOSED)
    if progression_id is not None:
        q = q.where(AnalystProgression.id == progression_id)
    closed = 0
    for prog in db.execute(q).scalars().all():
        settle_rows(db, prog, now)
        while prog.month < current:
            rows = _rows(db, prog, prog.month)
            if any(pe.profit is None for pe, _ in rows) or cu.has_open(cu.segni_rows(db, prog.user_id, prog.month)):
                break  # si chiude quando sono arrivati tutti gli esiti (anche delle Segni a soldi veri)
            if db.execute(
                select(AnalystProgressionMonth.id).where(AnalystProgressionMonth.progression_id == prog.id, AnalystProgressionMonth.month == prog.month)
            ).first() is None:
                _close_one(db, prog, rows, rules, now)
                closed += 1
            _start_next_month(db, prog, now)
        closed += _close_paper(db, prog.user_id, now)
    if closed or db.dirty or db.new:
        db.commit()
    return closed


def _close_paper(db: Session, user_id: int, now: datetime) -> int:
    """Mesi finiti della cassa di prova delle Segni (30/12/2026, punti 8 e 10)."""
    if not cu.enabled(db):
        return 0
    from app.services.analyst import paper_bank as pb

    return pb.ensure_month_closes(db, user_id, now)


def _close_one(db: Session, prog: AnalystProgression, rows, rules: dict[str, Any], now: datetime) -> AnalystProgressionMonth:
    segni = cu.segni_rows(db, prog.user_id, prog.month)
    crow = _calc_rows(rows) + cu.calc_rows(segni)
    end = calc.bank_now(prog.month_start_bank, crow)
    mc = calc.close_month(prog.month_start_bank, end, prog.hwm)
    dd = calc.max_drawdown_pct(prog.month_start_bank, [b for _, b in calc.day_end_banks(prog.month_start_bank, crow)])
    m = AnalystProgressionMonth(
        progression_id=prog.id,
        month=prog.month,
        pct=prog.pct,
        start_bank=mc.start_bank,
        end_bank=mc.end_bank,
        hwm_before=mc.hwm_before,
        distributable=mc.distributable,
        admin_share=mc.admin_share,
        reinvest=mc.reinvest,
        analyst_share=mc.analyst_share,
        next_bank=mc.next_bank,
        hwm_after=mc.hwm_after,
        to_recover=mc.to_recover,
        max_drawdown_pct=dd,
        plays=len(rows) + len(segni),
        won=sum(1 for pe, _ in rows if pe.outcome == "won") + cu.won(segni),
        status=MONTH_TO_APPROVE,
        closed_at=now,
    )
    db.add(m)
    log(
        db, prog.id, None, "chiusura",
        f"Chiusura di {calc.month_name(prog.month)}: cassa {calc.fmt_eur(mc.end_bank)} €. La cassa continua così, "
        "se un amministratore non sceglie «Riporta a 1.000 €» prima della prima giocata del mese nuovo.",
        now,
    )
    from app.services.analyst import capital as cap

    cap.open_move(db, prog.user_id, cap.KIND_REAL, prog.month, mc.start_bank, mc.end_bank)
    prog.month_start_bank = mc.next_bank
    prog.hwm = mc.hwm_after
    db.flush()
    return m


def _start_next_month(db: Session, prog: AnalystProgression, now: datetime) -> None:
    prog.month = calc.next_month(prog.month)
    if prog.status == PROG_STOP:  # il 1° del mese lo stato torna «attiva» da solo
        prog.status = PROG_ACTIVE
        log(db, prog.id, None, "riattivata", f"1° {prog.month:%m/%Y}: lo stop del mese finisce, progressione di nuovo attiva", now)
    # 30/12/2026 (Word unico, punto 11): il 1° di ogni mese la percentuale torna al 2% per tutti
    if calc.D(prog.pct) != calc.MONTH_PCT:
        log(db, prog.id, None, "cambio_pct", f"1° {prog.month:%m/%Y}: la percentuale torna da {calc.D(prog.pct):g}% a {calc.MONTH_PCT:g}%", now)
        prog.pct = calc.MONTH_PCT
    _clear_pct_request(prog)


def _clear_pct_request(prog: AnalystProgression) -> None:
    prog.pct_next = None
    prog.pct_next_requested_at = prog.pct_next_requested_by = None
    prog.pct_next_approved_at = prog.pct_next_approved_by = None


# --- stato di una progressione (carte, righe, grafico) --------------------------------------------------


def clv_values(db: Session, user_id: int) -> list[float]:
    """CLV dell'analista (formula del 18/11/2026) sulle giocate chiuse con chiusura letta, dal vivo (prompt del 05/12, punto 1)."""
    return [
        float(v)
        for (v,) in db.execute(
            select(AnalystEntry.clv).where(AnalystEntry.user_id == user_id, AnalystEntry.clv.is_not(None), AnalystEntry.outcome.in_(SETTLED))
        ).all()
    ]


@dataclass
class State:
    rows: list[tuple[AnalystProgressionEntry, AnalystEntry]]
    calc_rows: list[calc.Row]
    bank_now: Decimal
    bank_morning: Decimal
    exposure: Decimal
    cap: Decimal
    stop: Decimal
    # stake secondo la quota (07/12/2026): una sola cassa di riferimento, massimo per il calo, calo attuale
    reference_bank: Decimal = Decimal(0)
    peak: Decimal = Decimal(0)
    calo: Decimal = Decimal(0)
    coef_calo: Decimal = Decimal(1)
    # cassa in tempo reale (12/12/2026, punto 2): se vincono tutte le giocate aperte
    if_all_won: Decimal = Decimal(0)
    # cassa unica (20/12/2026): le giocate Segni a soldi veri del mese, gia' dentro calc_rows (in coda)
    segni: list = field(default_factory=list)


def _peak_start(db: Session, prog: AnalystProgression) -> Decimal:
    """Massimo per il calo portato dai mesi chiusi (risposta 1 di Giovanni, 08/12/2026): cassa piu' alta a fine giornata
    da quando la progressione e' attiva; dopo un mese con ricarica o prelievo riparte dalla cassa del mese dopo
    (30/12/2026: «Riporta a 1.000 €» fa ripartire il massimo). Non tocca hwm."""
    peak = calc.D(prog.initial_bank)
    closes = db.execute(
        select(AnalystProgressionMonth)
        .where(AnalystProgressionMonth.progression_id == prog.id, AnalystProgressionMonth.month < prog.month)
        .order_by(AnalystProgressionMonth.month)
    ).scalars()
    for m in closes:
        peak = calc.calo_peak(peak, m.start_bank, calc_rows_all(db, prog, _rows(db, prog, m.month), m.month))
        if calc.q2(m.next_bank) != calc.q2(m.end_bank):
            peak = calc.D(m.next_bank)
    return peak


def state(db: Session, prog: AnalystProgression, now: datetime, rules: dict[str, Any]) -> State:
    rows = _rows(db, prog, prog.month)
    segni = cu.segni_rows(db, prog.user_id, prog.month)
    crow = _calc_rows(rows) + cu.calc_rows(segni)
    today = calc.rome_day(now)
    morning = calc.bank_morning(prog.month_start_bank, crow, today)
    bank = calc.bank_now(prog.month_start_bank, crow)
    # 12/12/2026: la puntata si calcola sulla cassa DISPONIBILE (chiusa - puntate in corso, punto 4). Il calo e i tetti
    # (esposizione, giorno) restano sulla cassa chiusa: una giocata aperta non e' una perdita, e il caso peggiore lo
    # guarda lo stop del mese (punto 5)
    closed = calc.q2(bank)
    ref = calc.available_bank(bank, crow)
    peak = calc.calo_peak(_peak_start(db, prog), prog.month_start_bank, crow)
    calo = calc.calo_pct(peak, closed)
    to_collect = sum((calc.D(pe.stake) * combo.paying_quota(db, pe) for pe, _ in rows if pe.profit is None), Decimal(0))
    to_collect += sum((calc.D(pe.stake) * calc.D(pe.quota) for pe, _, _ in segni if pe.outcome is None), Decimal(0))
    return State(
        rows=rows,
        calc_rows=crow,
        bank_now=bank,
        bank_morning=morning,
        exposure=calc.open_exposure(crow),
        cap=calc.exposure_cap(closed, rules["exposure_cap_pct"]),
        stop=calc.stop_level(prog.month_start_bank, rules["stop_pct"]),
        reference_bank=ref,
        peak=peak,
        calo=calo,
        coef_calo=calc.coef_calo(calo),
        if_all_won=calc.q2(ref + to_collect),
        segni=segni,
    )


def _leg_payload(quota: Decimal, e: AnalystEntry) -> dict[str, Any]:
    return {
        "entry_id": e.id,
        "home_team": e.home_team,
        "away_team": e.away_team,
        "league_name": e.league_name,
        "kickoff": _aware(e.kickoff).isoformat() if e.kickoff else None,
        "market_label": e.market_label,
        "quota": f"{quota:.2f}",
        "state": {"won": "vinta", "lost": "persa", "void": "nulla"}.get(e.outcome or "", "in_corso"),
        "result_ht": e.result_ht,
        "result_ft": e.result_ft,
        "live_note": live_note(e),
    }


def _row_payload(db: Session, pe: AnalystProgressionEntry, e: AnalystEntry, bank_after: Decimal | None) -> dict[str, Any]:
    out = _single_payload(pe, e, bank_after)
    out.update({"kind": "singola", "title": f"{e.home_team} – {e.away_team}", "legs": [], "paying_quota": None, "paper": False, "paper_reason": None})
    out["added_at"] = _aware(pe.added_at).isoformat() if pe.added_at else None
    if not combo.is_combo(pe):
        return out
    # schedina (12/12/2026): una riga sola con le due gare; squadre e segno riassumono le gambe per chi non le legge
    legs = combo.legs(db, pe)
    paying = combo.paying_quota(db, pe)
    games = [f"{x.home_team} – {x.away_team}" for _, x in legs]
    out.update(
        {
            "kind": "doppia",
            "paper": pe.mode == MODE_PAPER,
            "paper_reason": pe.paper_reason,
            "bookmaker": pe.bookmaker,
            "clv": combo.clv(db, pe)[0],
            "expected": combo.clv(db, pe)[1],
            "title": " + ".join(games),
            "legs": [_leg_payload(q, x) for q, x in legs],
            "paying_quota": f"{paying:.2f}" if calc.q2(paying) != calc.q2(pe.quota) else None,
            "home_team": games[0] if games else e.home_team,
            "away_team": games[1] if len(games) > 1 else "",
            "league_name": " + ".join(dict.fromkeys(x.league_name or "n.d." for _, x in legs)),
            "market_label": " + ".join(x.market_label for _, x in legs),
            "live_note": None, "live": None, "live_badge": None, "live_annulled": None, "late_note": None, "out_of_rule": None,
        }
    )
    return out


def segni_row_payload(spe: Any, e: AnalystEntry, kind: str, bank_after: Decimal | None) -> dict[str, Any]:
    """Una giocata Segni X o X PT con la stessa forma delle righe della progressione (cassa unica, 20/12/2026), per la
    home «Progressioni live»: etichetta viola segni_label, row_id negativo (non si confonde con le righe normali)."""
    if spe.outcome is None:
        state_ = "in_corso"
    else:
        state_ = {"won": "vinta", "lost": "persa", "void": "nulla"}.get(spe.outcome or "", "nulla")
    return {
        "row_id": -int(spe.id),
        "entry_id": e.id,
        "day": spe.day.isoformat(),
        "kickoff": _aware(spe.kickoff).isoformat() if spe.kickoff else None,
        "home_team": e.home_team,
        "away_team": e.away_team,
        "league_name": e.league_name,
        "market_label": e.market_label,
        "quota": f"{calc.D(spe.quota):.2f}",
        "pct": None,
        "bank_morning": _money(spe.bank_at_insert),
        "bank_at_save": _money(spe.bank_at_insert),
        "low_quota": calc.q2(spe.quota) < LOW_QUOTA,
        "settled_at": _aware(spe.closed_at).isoformat() if spe.closed_at else None,
        "stake": _money(spe.stake),
        "state": state_,
        "profit": _money(spe.profit),
        "bank_after": _money(bank_after),
        "is_exception": bool(spe.is_exception),
        "exception_reason": spe.exception_reason,
        "live_note": live_note(e),
        "live": live_payload(e),
        "live_badge": badge_text(e),
        "live_annulled": annulled_text(e),
        "late_note": late_text(e),
        "out_of_rule": None,
        "reference_bank": _money(spe.bank_at_insert),
        "stake_coef_quota": None,
        "stake_coef_calo": None,
        "calo_pct": None,
        "stake_formula": None,
        "stake_note": None,
        "kind": "singola",
        "title": f"{e.home_team} – {e.away_team}",
        "legs": [],
        "paying_quota": None,
        "added_at": _aware(spe.added_at).isoformat() if spe.added_at else None,
        "segni_kind": kind,
        "segni_label": cu.SEGNI_LABELS.get(kind, "Segni"),
        "segni_mode": spe.mode,
    }


def _out_of_rule_note(e: AnalystEntry, pe: AnalystProgressionEntry) -> str | None:
    from app.services.analyst.segni_auto import OUT_OF_RULE, out_of_rule

    return OUT_OF_RULE if out_of_rule(e, pe.added_at) else None


def _single_payload(pe: AnalystProgressionEntry, e: AnalystEntry, bank_after: Decimal | None) -> dict[str, Any]:
    if pe.profit is None:
        state_ = "in_corso"
    else:
        state_ = {"won": "vinta", "lost": "persa", "void": "nulla"}.get(pe.outcome or "", "nulla")
    return {
        "row_id": pe.id,
        "entry_id": e.id,
        "day": pe.day.isoformat(),
        "kickoff": _aware(pe.kickoff).isoformat() if pe.kickoff else None,
        "home_team": e.home_team,
        "away_team": e.away_team,
        "league_name": e.league_name,
        "market_label": e.market_label,
        "quota": f"{calc.D(pe.quota):.2f}",
        "pct": f"{calc.D(pe.pct):g}",
        "bank_morning": _money(pe.bank_morning),
        # Capitolo 3 del 16/12/2026: stesso valore con il nome giusto (bank_morning resta per chi lo legge gia')
        "bank_at_save": _money(pe.bank_morning),
        # Capitolo 2 del 16/12/2026: quota presa della riga sotto 1,45 (schedina: la quota totale)
        "low_quota": calc.q2(pe.quota) < LOW_QUOTA,
        "settled_at": _aware(pe.settled_at).isoformat() if pe.settled_at else None,
        "stake": _money(pe.stake),
        "state": state_,
        "profit": _money(pe.profit),
        "bank_after": _money(bank_after),
        "is_exception": bool(pe.is_exception),
        "exception_reason": pe.exception_reason,
        "live_note": live_note(e),  # chiusa in diretta (06/12/2026)
        # giocata LIVE (06/12/2026, correzioni punto 10): stessi campi di entries[].live, None per il pre-gara
        "live": live_payload(e),
        "live_badge": badge_text(e),
        "live_annulled": annulled_text(e),  # CF 06/12/2026: resta in progressione, segnata con il motivo
        "late_note": late_text(e),  # registrata a posteriori da un amministratore (06/12/2026)
        # 20/12/2026: X o X PT messa qui dopo la regola del 17/12 (resta, i soldi sono stati giocati davvero)
        "out_of_rule": _out_of_rule_note(e, pe),
        # stake secondo la quota (07/12/2026): campi aggiunti; None sulle righe salvate prima (stake fisso)
        "reference_bank": _money(pe.bank_morning),
        "stake_coef_quota": None if pe.coef_quota is None else f"{calc.D(pe.coef_quota):.6f}",
        "stake_coef_calo": None if pe.coef_calo is None else f"{calc.D(pe.coef_calo):.2f}",
        "calo_pct": None if pe.calo_pct is None else f"{calc.D(pe.calo_pct):.2f}",
        "stake_formula": (
            None if pe.coef_quota is None or pe.coef_calo is None else calc.stake_formula(pe.pct, pe.coef_quota, pe.coef_calo)
        ),
        "stake_note": pe.stake_note,
    }


def summary(db: Session, prog: AnalystProgression, now: datetime, rules: dict[str, Any], user_names: dict[int, str]) -> dict[str, Any]:
    st = state(db, prog, now, rules)
    closed_n = sum(1 for r in st.calc_rows if r.profit is not None)
    return {
        "id": prog.id,
        "user_id": prog.user_id,
        "user_name": user_names.get(prog.user_id),
        "status": prog.status,
        "status_label": STATUS_LABELS.get(prog.status, prog.status),
        "pct": f"{calc.D(prog.pct):g}",
        "pct_next": None if prog.pct_next is None else f"{calc.D(prog.pct_next):g}",
        "pct_next_approved": prog.pct_next_approved_at is not None,
        "initial_bank": _money(prog.initial_bank),
        "month": prog.month.isoformat(),
        "month_start_bank": _money(prog.month_start_bank),
        "hwm": _money(prog.hwm),
        "opened_at": _aware(prog.opened_at).isoformat(),
        "closed_at": _aware(prog.closed_at).isoformat() if prog.closed_at else None,
        "rebuilt_from": prog.rebuilt_from.isoformat() if prog.rebuilt_from else None,
        "bank_now": _money(st.bank_now),
        "month_profit": _money(st.bank_now - calc.D(prog.month_start_bank)),
        "month_profit_pct": f"{((st.bank_now / calc.D(prog.month_start_bank) - 1) * 100):.1f}" if calc.D(prog.month_start_bank) else None,
        "bank_morning": _money(st.bank_morning),
        "next_stake": _money(calc.quota_stake(st.reference_bank, prog.pct, calc.STAKE_REF_QUOTA, st.coef_calo)),
        "exposure": _money(st.exposure),
        "exposure_cap": _money(st.cap),
        "stop_level": _money(st.stop),
        "stop_distance": _money(st.bank_now - st.stop),
        "stop_bar": calc.stop_bar(st.bank_now, prog.month_start_bank, rules["stop_pct"]),
        # cassa unica (20/12/2026): giocate, vinte ed esposizione contano anche le Segni a soldi veri
        "plays_closed": closed_n,
        "plays_open": len(st.calc_rows) - closed_n,
        "plays_won": sum(1 for pe, _ in st.rows if pe.outcome == "won") + cu.won(st.segni),
        "segni_plays": len(st.segni),
        "segni_won": cu.won(st.segni),
        "max_drawdown_pct": f"{calc.max_drawdown_pct(prog.month_start_bank, [b for _, b in calc.day_end_banks(prog.month_start_bank, st.calc_rows)]):.1f}",
        # stake secondo la quota (prompt del 07/12/2026, risposte dell'08/12): campi aggiunti, nessuno tolto.
        # next_stake qui sopra e' lo stake a quota 1,40 con il coefficiente calo di adesso.
        **_stake_card(prog, st, rules),
        # Capitolo 2 del 16/12/2026: nel riquadro dell'analista, le giocate del mese sotto 1,45 e da 1,45 in su
        # (dal 20/12/2026 con le Segni a soldi veri: stessa cassa)
        "quota_145": quota_145_rows(list(st.rows) + [(pe, e) for pe, e, _ in st.segni]),
        # Word unico del 30/12/2026: consiglio sul calo (punto 11), riquadro Doppie (9), fine mese e ricariche (10)
        "calo_advice": calc.CALO_ADVICE if calc.calo_advice(prog.month_start_bank, st.calc_rows) else None,
        "doppie": doppie_stats(db, prog, st.rows),
        "capital": _capital_card(db, prog, now, rules),
    }


def _capital_card(db: Session, prog: AnalystProgression, now: datetime, rules: dict[str, Any]) -> dict[str, Any]:
    from app.services.analyst import capital as cap

    return {"choice": cap.choice_state(db, prog, now, rules), "year": cap.year_payload(db, prog.user_id, calc.rome_day(now).year)}


MAX_OPEN_COMBOS = 2  # doppie aperte insieme consigliate: dalla terza solo l'avviso giallo (02/01/2027), mai un blocco


def doppie_stats(db: Session, prog: AnalystProgression, rows: list[tuple[AnalystProgressionEntry, AnalystEntry]]) -> dict[str, Any]:
    """Riquadro «Doppie» del mese: giocate, vinte contro attese (chiusura senza margine), euro, CLV medio, aperte."""
    mine = [pe for pe, _ in rows if combo.is_combo(pe)]
    decided = [pe for pe in mine if pe.outcome in ("won", "lost")]
    data = {pe.id: combo.clv(db, pe) for pe in mine}
    clvs = [data[pe.id][0] for pe in mine if pe.outcome != "void" and data[pe.id][0] is not None]
    with_exp = [pe for pe in decided if data[pe.id][1] is not None]
    opened = [pe for pe in mine if pe.profit is None]
    return {
        "played": len(mine),
        "closed": sum(1 for pe in mine if pe.profit is not None),
        "won": sum(1 for pe in decided if pe.outcome == "won"),
        "won_with_closing": sum(1 for pe in with_exp if pe.outcome == "won"),
        "expected_wins": round(sum(data[pe.id][1] for pe in with_exp), 2) if with_exp else None,
        "profit": _money(sum((calc.D(pe.profit) for pe in mine if pe.profit is not None), Decimal(0))),
        "clv_avg": round(sum(clvs) / len(clvs), 4) if clvs else None,
        "clv_n": len(clvs),
        "open": len(opened),
        "open_stake": _money(sum((calc.D(pe.stake) for pe in opened), Decimal(0))),
        "max_open": MAX_OPEN_COMBOS,
        "paper": sum(1 for pe, _ in paper_combos(db, prog) if calc.month_of(pe.day) == prog.month),
    }


def quota_145_rows(rows: list[tuple[Any, AnalystEntry]]) -> list[dict[str, Any]]:
    """Righe della progressione del mese divise sotto 1,45 / da 1,45 in su (quota della riga; schedina = quota totale):
    giocate, chiuse, vinte, resa in unita' (1 unita' per giocata) e in euro (utile della riga). Le righe Segni hanno gli
    stessi campi (quota, esito, utile)."""
    out = []
    for band, label in (("sotto", "Giocate sotto 1,45"), ("sopra", "Giocate da 1,45 in su")):
        mine = [pe for pe, _ in rows if (calc.q2(pe.quota) < LOW_QUOTA) == (band == "sotto")]
        closed = [pe for pe in mine if pe.profit is not None and pe.outcome in ("won", "lost")]
        units = sum((calc.D(pe.quota) - 1 if pe.outcome == "won" else Decimal(-1) for pe in closed), Decimal(0))
        out.append(
            {
                "band": band,
                "label": label,
                "entries": len(mine),
                "settled": len(closed),
                "won": sum(1 for pe in closed if pe.outcome == "won"),
                "profit_units": f"{units:.2f}",
                "profit": _money(sum((calc.D(pe.profit) for pe in mine if pe.profit is not None), Decimal(0))),
            }
        )
    return out


def _stake_card(prog: AnalystProgression, st: State, rules: dict[str, Any]) -> dict[str, Any]:
    def at(q: str) -> str | None:
        return _money(calc.quota_stake(st.reference_bank, prog.pct, q, st.coef_calo))

    return {
        # cassa in tempo reale (12/12/2026, punto 2): disponibile = chiusa - puntate in corso
        "bank_available": _money(st.reference_bank),
        "bank_if_all_won": _money(st.if_all_won),
        # punto 5: con le giocate aperte tutte perse la prossima puntata porterebbe allo stop -> niente nuove giocate
        # finche' non si chiudono (non e' lo stop del mese: quello scatta solo su perdite vere)
        "stop_worst_blocked": bool(
            prog.status == PROG_ACTIVE
            and st.exposure > 0
            and st.reference_bank - calc.quota_stake(st.reference_bank, prog.pct, calc.STAKE_REF_QUOTA, st.coef_calo) <= st.stop
        ),
        "reference_bank": _money(st.reference_bank),
        "calo_peak": _money(st.peak),
        "calo_pct": f"{st.calo:.2f}",
        "stake_coef_calo": f"{st.coef_calo:.2f}",
        "next_stake_quota": f"{calc.STAKE_REF_QUOTA:.2f}",
        "next_stake_formula": f"{calc.fmt_pct(prog.pct)}% × coeff. fino a quota 1,45 × calo {calc.fmt_coef_calo(st.coef_calo)} = {calc.fmt_eur(at('1.40'))} €",
        "next_stake_examples": [{"quota": q, "stake": at(q)} for q in ("1.30", "1.40", "1.45", "2.00")],
        "day_cap_pct": f"{calc.D(rules['day_cap_pct']):g}",
        "day_cap": _money(calc.day_cap(st.bank_now, rules["day_cap_pct"])),
    }


def recent_rows(db: Session, user_id: int | None, now: datetime, limit: int = 8) -> dict[str, Any]:
    """Riquadro «In progressione» della Dashboard (06/12/2026): le giocate in progressione del mese delle progressioni
    non chiuse (dell'analista, o di tutti per l'amministratore). Prima le aperte (per calcio d'inizio), poi le chiuse
    piu' recenti; open_count = giocate aperte in progressione («In gioco adesso»)."""
    q = select(AnalystProgression).where(AnalystProgression.status != PROG_CLOSED)
    if user_id is not None:
        q = q.where(AnalystProgression.user_id == user_id)
    progs = list(db.execute(q).scalars().all())
    nm = names(db, {p.user_id for p in progs})
    epoch = datetime.min.replace(tzinfo=timezone.utc)
    opened: list[tuple[datetime, dict[str, Any]]] = []
    closed: list[tuple[datetime, dict[str, Any]]] = []
    for prog in progs:
        rows = _rows(db, prog, prog.month)
        # cassa unica (20/12/2026): la «Cassa dopo» conta anche le Segni a soldi veri chiuse prima
        afters = calc.running_banks(prog.month_start_bank, calc_rows_all(db, prog, rows))
        for (pe, e), a in zip(rows, afters):
            item = _row_payload(db, pe, e, a)
            item["user_name"] = nm.get(prog.user_id)
            ko = _aware(pe.kickoff) or epoch
            (opened if pe.profit is None else closed).append((ko, item))
    opened.sort(key=lambda t: t[0])
    closed.sort(key=lambda t: t[0], reverse=True)
    return {
        "has_progression": bool(progs),
        "open_count": len(opened),
        "rows": [i for _, i in opened + closed][:limit],
    }


def detail(db: Session, prog: AnalystProgression, now: datetime) -> dict[str, Any]:
    rules = load_rules(db)
    st = state(db, prog, now, rules)
    nm = names(db, {prog.user_id})
    afters = calc.running_banks(prog.month_start_bank, st.calc_rows)
    clvs = clv_values(db, prog.user_id)
    last = db.execute(
        select(AnalystProgressionMonth).where(AnalystProgressionMonth.progression_id == prog.id).order_by(AnalystProgressionMonth.month.desc())
    ).scalars().first()
    return {
        "progression": summary(db, prog, now, rules, nm),
        "rows": [_row_payload(db, pe, e, a) for (pe, e), a in zip(st.rows, afters)],
        "chart": [{"day": d.isoformat(), "bank": _money(b)} for d, b in calc.day_end_banks(prog.month_start_bank, st.calc_rows)],
        "menu": calc.pct_menu(clvs, rules),
        "clv": {"plays": len(clvs), "mean_pct": round(sum(clvs) / len(clvs) * 100, 1) if clvs else None},
        "last_month": {"id": last.id, "month": last.month.isoformat()} if last else None,
        "rules": rules,
        "today": calc.rome_day(now).isoformat(),
        # quote delle ultime 200 giocate chiuse: la simulazione «Cosa può succedere in 4 mesi» pesca da qui
        "odds_sample": [
            f"{calc.D(q):.2f}"
            for (q,) in db.execute(
                select(AnalystEntry.quota)
                .where(AnalystEntry.user_id == prog.user_id, AnalystEntry.outcome.in_(SETTLED))
                .order_by(AnalystEntry.kickoff.desc(), AnalystEntry.id.desc())
                .limit(200)
            ).all()
        ],
    }


def month_payload(m: AnalystProgressionMonth, user_names: dict[int, str]) -> dict[str, Any]:
    return {
        "id": m.id,
        "month": m.month.isoformat(),
        "pct": f"{calc.D(m.pct):g}",
        "plays": m.plays,
        "won": m.won,
        "start_bank": _money(m.start_bank),
        "end_bank": _money(m.end_bank),
        "hwm_before": _money(m.hwm_before),
        "distributable": _money(m.distributable),
        "admin_share": _money(m.admin_share),
        "reinvest": _money(m.reinvest),
        "analyst_share": _money(m.analyst_share),
        "next_bank": _money(m.next_bank),
        "hwm_after": _money(m.hwm_after),
        "to_recover": _money(m.to_recover),
        "max_drawdown_pct": None if m.max_drawdown_pct is None else f"{calc.D(m.max_drawdown_pct):.1f}",
        "status": m.status,
        "status_label": MONTH_STATUS_LABELS.get(m.status, m.status),
        "approved_by": user_names.get(m.approved_by) if m.approved_by else None,
        "approved_at": _aware(m.approved_at).isoformat() if m.approved_at else None,
    }


def months(db: Session, prog: AnalystProgression, now: datetime) -> dict[str, Any]:
    """Storico dei mesi (P3-14) piu' il mese in corso come «Aperto», con le giocate di ogni mese."""
    rules = load_rules(db)
    closes = list(
        db.execute(select(AnalystProgressionMonth).where(AnalystProgressionMonth.progression_id == prog.id).order_by(AnalystProgressionMonth.month)).scalars()
    )
    nm = names(db, {prog.user_id} | {m.approved_by for m in closes})
    out = [month_payload(m, nm) for m in closes]
    top = int(calc.D(rules["max_pct"]))
    for m, payload in zip(closes, out):
        # nota sotto lo storico (P3-14): le stesse giocate con la percentuale piu' alta del menu
        plays = [(pe.day, combo.paying_quota(db, pe), pe.outcome or "void") for pe, _ in _rows(db, prog, m.month)]
        payload["rebuilt"] = prog.rebuilt_from is not None and m.month < calc.month_of(_aware(prog.opened_at).astimezone(calc.ROME).date())
        payload["what_if"] = (
            {"pct": top, "end_bank": _money(calc.replay(m.start_bank, plays, top, rules["stop_pct"]))}
            if plays and calc.D(m.pct) != top
            else None
        )
    if prog.status != PROG_CLOSED:
        st = state(db, prog, now, rules)
        live = calc.close_month(prog.month_start_bank, st.bank_now, prog.hwm)
        out.append(
            {
                "id": None,
                "month": prog.month.isoformat(),
                "pct": f"{calc.D(prog.pct):g}",
                "plays": len(st.rows) + len(st.segni),
                "won": sum(1 for pe, _ in st.rows if pe.outcome == "won") + cu.won(st.segni),
                **{k: v for k, v in live.as_dict().items()},
                "max_drawdown_pct": f"{calc.max_drawdown_pct(prog.month_start_bank, [b for _, b in calc.day_end_banks(prog.month_start_bank, st.calc_rows)]):.1f}",
                "status": "aperto",
                "status_label": "Aperto",
                "approved_by": None,
                "approved_at": None,
                "rebuilt": False,
                "what_if": None,
            }
        )
    return {"progression": summary(db, prog, now, rules, nm), "months": out, "rules": rules}


def month_rows(db: Session, prog: AnalystProgression, month: date) -> list[dict[str, Any]]:
    rows = _rows(db, prog, month)
    start = db.execute(
        select(AnalystProgressionMonth.start_bank).where(AnalystProgressionMonth.progression_id == prog.id, AnalystProgressionMonth.month == month)
    ).scalar_one_or_none()
    if start is None:
        start = prog.month_start_bank
    afters = calc.running_banks(start, calc_rows_all(db, prog, rows, month))
    return [_row_payload(db, pe, e, a) for (pe, e), a in zip(rows, afters)]


# --- aggiunta e tolta -----------------------------------------------------------------------------------


def is_exception(db: Session, e: AnalystEntry) -> bool:
    """Come «fuori regola» del Diario (stessa regola di analyst_journal._is_exception)."""
    from app.services.analyst.rules import QUOTA_CODES, entry_codes, load_rules as load_diary_rules, uses_checklist

    if getattr(e, "is_exception", None) is not None and not uses_checklist(e):
        return bool(e.is_exception)
    tags = {t for (tg,) in db.execute(select(AnalystEntryReview.tags).where(AnalystEntryReview.entry_id == e.id)).all() for t in (tg or [])}
    return bool(entry_codes(e, load_diary_rules(db), tags) & set(QUOTA_CODES))


def _started(e: AnalystEntry, now: datetime) -> bool:
    ko = _aware(e.kickoff)
    if ko is not None:
        return ko <= now
    return e.match_date < calc.rome_day(now)


def _match_key(e: AnalystEntry) -> tuple:
    """La partita di una giocata: id del fornitore, poi id di Today, poi squadre e data."""
    if e.provider_fixture_id is not None:
        return ("p", int(e.provider_fixture_id))
    if e.today_fixture_id is not None:
        return ("t", int(e.today_fixture_id))
    return ("n", (e.home_team or "").strip().lower(), (e.away_team or "").strip().lower(), e.match_date)


def _counts_for_day(pe: AnalystProgressionEntry, e: AnalystEntry) -> bool:
    """Per il tetto del giorno contano le giocate in progressione non nulle (risposta 6 di Giovanni, 08/12/2026:
    se la gara diventa nulla lo stake si libera subito)."""
    return pe.outcome != "void" and (combo.is_combo(pe) or e.outcome != "void")


def _bank_checks(
    prog: AnalystProgression, st: State, rules: dict[str, Any], stake: Decimal, day: date, others: list[tuple[AnalystProgressionEntry, AnalystEntry]]
) -> dict[str, Any]:
    """I controlli sui soldi, uguali per singole e schedine: esposizione, stop del mese sul caso peggiore, tetto del
    giorno. I tetti sono in percentuale della cassa chiusa; lo stop guarda la cassa come se le giocate aperte e questa
    fossero tutte perse (12/12/2026, punto 5)."""
    exposure_after = st.exposure + stake
    day_total = calc.q2(sum((calc.q2(pe.stake) for pe, x in others if pe.day == day and _counts_for_day(pe, x)), Decimal(0)))
    # cassa unica (20/12/2026): il tetto del giorno del 12% conta anche le Segni a soldi veri (non nulle)
    day_total += calc.q2(
        sum((calc.q2(pe.stake) for pe, x, _ in st.segni if pe.day == day and pe.outcome != "void" and x.outcome != "void"), Decimal(0))
    )
    day_after = day_total + stake
    dcap = calc.day_cap(st.bank_now, rules["day_cap_pct"])
    day_pct = f"{calc.D(rules['day_cap_pct']):g}"
    worst = st.reference_bank - stake
    real_ok = prog.status == PROG_ACTIVE and st.bank_now > st.stop
    stop_reason = None
    if not real_ok:
        stop_reason = "Stop del mese raggiunto: nessuna nuova giocata fino al 1° del mese"
    elif worst <= st.stop:
        stop_reason = (
            f"Se le giocate aperte e questa andassero tutte perse la cassa scenderebbe a {calc.fmt_eur(worst)} €, allo stop del mese "
            f"({calc.fmt_eur(st.stop)} €). Si sblocca quando si chiudono le giocate in corso"
        )
    return {
        "exposure_after": exposure_after,
        "day_total": day_total,
        "day_after": day_after,
        "day_cap": dcap,
        "exposure": {
            "key": "exposure",
            "label": f"Esposizione dopo: {calc.fmt_eur(exposure_after)} € (massimo {calc.fmt_eur(st.cap)} €)",
            "ok": exposure_after <= st.cap,
            "reason": None if exposure_after <= st.cap else f"Supera il tetto del {calc.D(rules['exposure_cap_pct']):g}% della cassa",
        },
        "stop": {
            "key": "stop",
            "label": f"Stop del mese lontano: se perdono tutte restano {calc.fmt_eur(worst)} € (stop a {calc.fmt_eur(st.stop)} €)",
            "ok": stop_reason is None,
            "reason": stop_reason,
        },
        "day": {
            "key": "day_cap",
            "label": f"Stake del giorno dopo: {calc.fmt_eur(day_after)} € (massimo {calc.fmt_eur(dcap)} €, {day_pct}%)",
            "ok": day_after <= dcap,
            "reason": None if day_after <= dcap else f"tetto del giorno {day_pct}%",
        },
    }


def _bank_fields(prog: AnalystProgression, st: State, stake: Decimal, quota: Any, coef_q: Decimal, money: dict[str, Any], day: date) -> dict[str, Any]:
    """Campi della conferma uguali per singole e schedine (le chiavi con _ restano sul server)."""
    ref = st.reference_bank
    return {
        "pct": f"{calc.D(prog.pct):g}",
        "bank_morning": _money(ref),  # colonna «Cassa al salvataggio»: dal 12/12/2026 la cassa disponibile
        "stake": _money(stake),
        "reference_bank": _money(ref),
        "bank_after_stake": _money(ref - stake),
        "stake_coef_quota": f"{coef_q:.6f}",
        "stake_coef_calo": f"{st.coef_calo:.2f}",
        "calo_pct": f"{st.calo:.2f}",
        "calo_peak": _money(st.peak),
        "stake_formula": calc.stake_formula(prog.pct, coef_q, st.coef_calo),
        "day": day.isoformat(),
        "day_stake_total": _money(money["day_total"]),
        "day_stake_after": _money(money["day_after"]),
        "day_cap": _money(money["day_cap"]),
        "potential_win": _money(calc.potential_win(stake, quota)),
        "exposure_before": _money(st.exposure),
        "exposure_after": _money(money["exposure_after"]),
        "exposure_cap": _money(st.cap),
        "_day": day,
        "_morning": ref,
        "_stake": stake,
        "_coef_quota": coef_q,
        "_coef_calo": st.coef_calo,
        "_calo": st.calo,
        "_peak": calc.q2(st.peak),
    }


def add_checks(db: Session, prog: AnalystProgression, e: AnalystEntry, now: datetime, cap_reason: str | None = None) -> dict[str, Any]:
    """I controlli del riquadro di conferma (P2b-5), rifatti dal server anche alla conferma. Dal 07/12/2026 lo stake
    segue la quota e il calo, e si aggiungono (in coda, gli altri restano al loro posto) una giocata per partita e il
    tetto del giorno. Dal 17/12/2026 in coda anche il tetto di giocate al giorno dell'analista (day_limits)."""
    rules = load_rules(db)
    st = state(db, prog, now, rules)
    day = calc.rome_day(_aware(e.kickoff), e.match_date)
    coef_q = calc.coef_quota(e.quota)
    stake = calc.quota_stake(st.reference_bank, prog.pct, e.quota, st.coef_calo)
    others = [(pe, x) for pe, x in st.rows if combo.is_combo(pe) or x.id != e.id]
    # una sola singola per partita; la stessa partita puo' stare anche in una schedina (risposta del 12/12/2026)
    same_match = any(_match_key(x) == _match_key(e) for pe, x in others if not combo.is_combo(pe))
    money = _bank_checks(prog, st, rules, stake, day, others)
    exc = is_exception(db, e)
    reason = (e.exception_reason or "").strip()
    res = reserve_in(e.home_team, e.away_team)
    admitted = league_admitted(e.country_name, e.league_name)
    # giocata LIVE (punto 10): si mette in progressione solo subito dopo il salvataggio, poi non si toglie mai
    live_ok = live_add_open(e, now)
    # registrata a posteriori da un amministratore (06/12/2026): la gara e' iniziata ma la giocata e' stata presa
    late_ok = is_late(e)
    not_started = not _started(e, now) or live_ok or late_ok
    checks = [
        {
            "key": "not_started",
            "label": (
                "Registrata a posteriori da un amministratore"
                if late_ok
                else "Giocata live appena salvata: dopo non si toglie più" if live_ok else "Gara non ancora iniziata"
            ),
            "ok": not_started,
            "reason": None if not_started else ("Giocata live: si mette in progressione solo subito dopo il salvataggio" if is_live(e) else "La gara è già iniziata"),
        },
        {
            "key": "admitted",
            "label": "Campionato ammesso, nessuna squadra riserva",
            "ok": admitted and not res,
            "reason": None if admitted and not res else ("Campionato non ammesso" if not admitted else f"Squadra riserva: {res}"),
        },
        {
            "key": "rules",
            "label": f"Eccezione: {reason}" if exc and reason else "Dentro le regole del Diario (non eccezione)",
            "ok": (not exc) or bool(reason),
            "reason": None if (not exc) or reason else "Eccezione senza motivo scritto nella giocata",
        },
        money["exposure"],
        money["stop"],
        {
            "key": "one_per_match",
            "label": "Prima giocata in progressione su questa partita",
            "ok": not same_match,
            "reason": "già una giocata su questa partita" if same_match else None,
        },
        money["day"],
    ]
    count = day_limits.check(db, prog.user_id, day, cap_reason)
    checks.append(count)
    exc_out, reason_out = _with_cap_exception(exc, reason or None, count)
    return {
        "entry_id": e.id,
        "home_team": e.home_team,
        "away_team": e.away_team,
        "market_label": e.market_label,
        "quota": f"{calc.D(e.quota):.2f}",
        "kickoff": _aware(e.kickoff).isoformat() if e.kickoff else None,
        **_bank_fields(prog, st, stake, e.quota, coef_q, money, day),
        "checks": checks,
        "ok": all(c["ok"] for c in checks),
        "is_exception": exc_out,
        "exception_reason": reason_out,
        "warnings": entry_warnings(db, prog.user_id, [e], count, quota=e.quota),
    }


def entry_warnings(db: Session, user_id: int, entries: list[AnalystEntry], count: dict[str, Any], *, quota: Any, is_combo: bool = False) -> list[dict[str, Any]]:
    """Avvisi del riquadro di conferma (30/12/2026): informano e basta, nessuno blocca e nessuno chiede un motivo."""
    out: list[dict[str, Any]] = []
    if count.get("warning"):
        out.append({"key": "day_count", "tone": "yellow", "text": count["warning"]})
    if calc.q2(quota) < LOW_QUOTA:
        out.append({"key": "low_quota", "tone": "red", "text": "SOTTO 1,45: la puntata è quella di quota 1,45"})
    for e in entries:
        for other in shared_plays(db, user_id, e):
            out.append({"key": "shared", "tone": "yellow", "text": other["text"]})
    if is_combo:
        out.append({"key": "margin", "tone": "yellow", "text": "Margine doppio: in una doppia il margine del bookmaker si paga su tutte e due le gare"})
        singles = [
            e for e in entries
            if db.execute(select(AnalystProgressionEntry.id).where(AnalystProgressionEntry.active_key == e.id)).first() is not None
        ]
        for e in singles:
            out.append({"key": "also_single", "tone": "yellow", "text": f"{e.home_team} – {e.away_team} è già giocata da singola: sono due giocate separate"})
    else:
        for e in entries:
            if any(e.id in combo.leg_ids(pe) for pe in combo.active_combos(db, open_only=True)):
                out.append({"key": "also_combo", "tone": "yellow", "text": f"{e.home_team} – {e.away_team} è già in una doppia: sono due giocate separate"})
    return out


def shared_plays(db: Session, user_id: int, e: AnalystEntry) -> list[dict[str, Any]]:
    """Giocate vere degli altri analisti sulla stessa partita (30/12/2026, punto 13): singole, gambe delle doppie e
    Segni a soldi veri, di qualunque mercato, aperte o chiuse."""
    from app.models.analyst_segni import AnalystSegniEntry

    q = select(AnalystEntry).where(AnalystEntry.user_id != int(user_id))
    if e.provider_fixture_id is not None:
        q = q.where(AnalystEntry.provider_fixture_id == e.provider_fixture_id)
    elif e.today_fixture_id is not None:
        q = q.where(AnalystEntry.today_fixture_id == e.today_fixture_id)
    else:
        q = q.where(AnalystEntry.home_team == e.home_team, AnalystEntry.away_team == e.away_team, AnalystEntry.match_date == e.match_date)
    others = list(db.execute(q.order_by(AnalystEntry.id)).scalars())
    if not others:
        return []
    ids = [x.id for x in others]
    real = set(db.execute(select(AnalystProgressionEntry.entry_id).where(AnalystProgressionEntry.active_key.in_(ids), _REAL_ROW)).scalars())
    for pe in combo.active_combos(db):
        if pe.mode != MODE_PAPER:
            real |= set(combo.leg_ids(pe)) & set(ids)
    if cu.enabled(db):
        real |= set(
            db.execute(select(AnalystSegniEntry.entry_id).where(AnalystSegniEntry.active_key.in_(ids), AnalystSegniEntry.mode == MODE_REAL)).scalars()
        )
    nm = names(db, {x.user_id for x in others})
    out = []
    for x in others:
        if x.id not in real:
            continue
        state_ = {"won": "chiusa, vinta", "lost": "chiusa, persa", "void": "chiusa, nulla"}.get(x.outcome or "", "aperta")
        out.append(
            {
                "entry_id": x.id, "user_id": x.user_id, "user_name": nm.get(x.user_id), "market_label": x.market_label,
                "quota": f"{calc.D(x.quota):.2f}", "state": state_,
                "text": f"Già giocata da {nm.get(x.user_id) or 'un altro analista'}: {x.market_label} a {calc.fmt_quota(x.quota)} ({state_})",
            }
        )
    return out


def _with_cap_exception(exc: bool, reason: str | None, count: dict[str, Any]) -> tuple[bool, str | None]:
    """Oltre il tetto di giocate al giorno con il motivo (17/12/2026): la riga diventa eccezione, motivi uniti."""
    extra = count.get("exception")
    if not extra:
        return exc, reason
    return True, "; ".join(x for x in (reason, extra) if x)


def _public(chk: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in chk.items() if not k.startswith("_")}


def preconditions(db: Session, prog: AnalystProgression, e: AnalystEntry) -> str | None:
    if prog.status == PROG_CLOSED:
        return "Progressione chiusa"
    if prog.status == PROG_PAUSED:
        return "Progressione in pausa"
    if e.user_id != prog.user_id:
        return "La giocata non è dell'analista di questa progressione"
    if db.execute(select(AnalystProgressionEntry.id).where(AnalystProgressionEntry.active_key == e.id)).first() is not None:
        return "La giocata è già in progressione"
    if _in_segni(db, e.id):
        return "La giocata è in una progressione Segni (X o X PT): sta in una sola progressione"
    if _segni_market(e):
        return _segni_refusal()
    if calc.month_of(calc.rome_day(_aware(e.kickoff), e.match_date)) != prog.month:
        return "La giocata è di un altro mese: si aggiunge nel suo mese"
    return None


def _segni_market(e: AnalystEntry) -> bool:
    from app.services.analyst.segni_auto import is_segni_market

    return is_segni_market(e.market_key)


def _segni_refusal() -> str:
    """20/12/2026 (Giovanni e amministratore): una X o una X PT non entra mai nella progressione del mese."""
    from app.services.analyst.segni_auto import NOT_IN_MONTH

    return NOT_IN_MONTH


def _in_segni(db: Session, entry_id: int) -> bool:
    """Casse separate (16/12/2026): una giocata in una progressione Segni non entra in questa, e viceversa."""
    from app.models.analyst_segni import AnalystSegniEntry

    return db.execute(select(AnalystSegniEntry.id).where(AnalystSegniEntry.active_key == entry_id)).first() is not None


def check_entry(db: Session, prog: AnalystProgression, e: AnalystEntry, now: datetime, cap_reason: str | None = None) -> dict[str, Any]:
    pre = preconditions(db, prog, e)
    chk = add_checks(db, prog, e, now, cap_reason)
    out = _public(chk)
    out["blocked"] = pre
    out["ok"] = chk["ok"] and pre is None
    return out


def _ready_to_add(db: Session, prog: AnalystProgression, now: datetime) -> None:
    """Prima di ogni acquisto: esiti arrivati e mesi passati chiusi, cosi' la cassa e' quella di adesso."""
    ensure_month_closes(db, now, prog.id)
    settle_rows(db, prog, now)
    if prog.month != calc.month_of(calc.rome_day(now)):
        raise ProgressionError(409, "Chiusura del mese precedente in attesa degli ultimi esiti: riprova più tardi")


def _refuse_if_failed(chk: dict[str, Any]) -> None:
    if not chk["ok"]:
        failed = "; ".join(c["reason"] or c["label"] for c in chk["checks"] if not c["ok"])
        raise ProgressionError(409, f"Non si può aggiungere: {failed}")


def add_entry(
    db: Session, prog: AnalystProgression, e: AnalystEntry, user_id: int | None, now: datetime | None = None, cap_reason: str | None = None
) -> dict[str, Any]:
    now = now or _now()
    _ready_to_add(db, prog, now)
    pre = preconditions(db, prog, e)
    if pre:
        raise ProgressionError(409, pre)
    chk = add_checks(db, prog, e, now, cap_reason)
    _refuse_if_failed(chk)
    pe = AnalystProgressionEntry(
        progression_id=prog.id,
        entry_id=e.id,
        active_key=e.id,
        day=chk["_day"],
        kickoff=e.kickoff,
        quota=calc.D(e.quota),
        pct=prog.pct,
        bank_morning=chk["_morning"],
        stake=chk["_stake"],
        is_exception=bool(chk["is_exception"]),
        exception_reason=chk["exception_reason"],
        added_at=now,
        added_by=user_id,
        coef_quota=calc.q6(chk["_coef_quota"]),
        coef_calo=chk["_coef_calo"],
        calo_pct=chk["_calo"],
        calo_peak=chk["_peak"],
        mode=MODE_REAL,
    )
    db.add(pe)
    sync_entry_money(pe, e)  # la scheda porta la puntata del registro
    _first_real_play(db, prog, now)
    who = names(db, {prog.user_id}).get(prog.user_id, "L'analista")
    # Registro (07/12/2026, punto 6): «… a 1,36 (20,26 €: 2% × coeff. quota 1,054 × calo 1)»
    log(
        db, prog.id, user_id, "aggiunta",
        f"{who} mette in progressione {e.home_team} – {e.away_team}, {e.market_label} a {calc.fmt_quota(e.quota)} "
        f"({calc.fmt_eur(pe.stake)} €: {chk['stake_formula']})."
        + (f" Eccezione: {pe.exception_reason}" if pe.is_exception else ""),
        now,
    )
    db.commit()
    return _public(chk)


def _first_real_play(db: Session, prog: AnalystProgression, now: datetime) -> None:
    """Prima giocata vera del mese nuovo: la scelta di fine mese si chiude (30/12/2026, punto 10)."""
    from app.services.analyst import capital as cap

    cap.lock_choice(db, prog, now)


# --- doppie: due gare insieme (12/12/2026, regole complete del 30/12/2026) ------------------------------------


def combo_entries(db: Session, prog: AnalystProgression, entry_ids: Any) -> list[AnalystEntry]:
    """Le due giocate scelte, nell'ordine del via. Errore se non sono due giocate diverse dell'analista."""
    try:
        ids = list(dict.fromkeys(int(i) for i in entry_ids or []))
    except (TypeError, ValueError):
        raise ProgressionError(400, "Giocate della doppia non valide") from None
    if len(ids) != calc.COMBO_LEGS:
        raise ProgressionError(400, f"Una doppia ha esattamente {calc.COMBO_LEGS} gare")
    out = [db.get(AnalystEntry, i) for i in ids]
    if any(e is None for e in out):
        raise ProgressionError(404, "Giocata non trovata")
    if any(e.user_id != prog.user_id for e in out):
        raise ProgressionError(403, "La giocata non è dell'analista di questa progressione")
    far = datetime.max.replace(tzinfo=timezone.utc)
    return sorted(out, key=lambda e: (_aware(e.kickoff) or far, e.id))


def combo_total_quota(entries: list[AnalystEntry], quota: Any) -> Decimal:
    """Quota totale presa davvero: quella scritta dall'analista (il bookmaker arrotonda a modo suo) o il prodotto."""
    product = calc.combo_quota(e.quota for e in entries)
    if quota in (None, ""):
        return product
    try:
        q = calc.q2(str(quota).replace(",", "."))
    except Exception:  # noqa: BLE001
        raise ProgressionError(400, "Quota totale non valida") from None
    if not q > 1 or abs(q / product - 1) > calc.COMBO_QUOTA_TOLERANCE:
        raise ProgressionError(400, f"Quota totale non valida: il prodotto delle due quote è {calc.fmt_quota(product)}")
    return q


def combo_checks(
    db: Session, prog: AnalystProgression, entries: list[AnalystEntry], total: Decimal, now: datetime, cap_reason: str | None = None
) -> dict[str, Any]:
    """Gli stessi controlli della singola, sulle due gare insieme. La puntata segue la quota totale con la stessa
    formula. Una partita gia' in una singola puo' stare nella schedina; in due schedine no."""
    rules = load_rules(db)
    st = state(db, prog, now, rules)
    first = entries[0]
    day = calc.rome_day(_aware(first.kickoff), first.match_date)
    coef_q = calc.coef_quota(total)
    stake = calc.quota_stake(st.reference_bank, prog.pct, total, st.coef_calo)
    money = _bank_checks(prog, st, rules, stake, day, st.rows)
    keys = [_match_key(e) for e in entries]
    used = {_match_key(x) for pe, _ in st.rows if combo.is_combo(pe) and pe.outcome != "void" for _, x in combo.legs(db, pe)}
    twice = [e for e, k in zip(entries, keys) if k in used]
    started = [e for e in entries if _started(e, now) or is_live(e)]
    outside = [e for e in entries if not league_admitted(e.country_name, e.league_name) or reserve_in(e.home_team, e.away_team)]
    exceptions = [e for e in entries if is_exception(db, e)]
    no_reason = [e for e in exceptions if not (e.exception_reason or "").strip()]
    reasons = "; ".join((e.exception_reason or "").strip() for e in exceptions if (e.exception_reason or "").strip())

    def games(items: list[AnalystEntry]) -> str:
        return ", ".join(f"{e.home_team} – {e.away_team}" for e in items)

    def check(key: str, label: str, reason: str | None) -> dict[str, Any]:
        return {"key": key, "label": label, "ok": reason is None, "reason": reason}

    checks = [
        check("not_started", "Nessuna delle due gare è iniziata", f"Già iniziata o live: {games(started)}" if started else None),
        check("different", "Due partite diverse", "Le due giocate sono sulla stessa partita" if len(set(keys)) < len(keys) else None),
        check("admitted", "Campionati ammessi, nessuna squadra riserva", f"Non ammessa: {games(outside)}" if outside else None),
        check(
            "rules",
            f"Eccezione: {reasons}" if exceptions and not no_reason else "Dentro le regole del Diario (non eccezione)",
            f"Eccezione senza motivo scritto: {games(no_reason)}" if no_reason else None,
        ),
        money["exposure"],
        money["stop"],
        check("one_combo", "Nessuna delle due gare è già in un'altra doppia", f"Già in un'altra doppia: {games(twice)}" if twice else None),
        money["day"],
    ]
    count = day_limits.check(db, prog.user_id, day, cap_reason)  # la doppia vale 1 giocata
    checks.append(count)
    exc_out, reasons_out = _with_cap_exception(bool(exceptions), reasons or None, count)
    warnings = entry_warnings(db, prog.user_id, entries, count, quota=total, is_combo=True)
    # 02/01/2027 («sempre libertà all'analista»): dalla terza doppia aperta insieme solo l'avviso, a soldi veri
    opened = sum(1 for pe, _ in st.rows if combo.is_combo(pe) and pe.profit is None)
    if opened >= MAX_OPEN_COMBOS:
        warnings.insert(0, {"key": "open_combos", "tone": "yellow", "text": f"Hai già {opened} doppie aperte"})
    return {
        "entry_ids": [e.id for e in entries],
        "legs": [_leg_payload(calc.D(e.quota), e) for e in entries],
        "quota": f"{total:.2f}",
        "quota_product": f"{calc.combo_quota(e.quota for e in entries):.2f}",
        "kickoff": _aware(first.kickoff).isoformat() if first.kickoff else None,
        **_bank_fields(prog, st, stake, total, coef_q, money, day),
        "checks": checks,
        "ok": all(c["ok"] for c in checks),
        "is_exception": exc_out,
        "exception_reason": reasons_out,
        "mode": MODE_REAL,
        "bookmaker": _common_book(entries),
        "warnings": warnings,
    }


def _common_book(entries: list[AnalystEntry]) -> str | None:
    """Il book delle due gambe, se e' lo stesso: una doppia si gioca su un bookmaker solo."""
    books = {(e.bookmaker or "").strip() for e in entries}
    return books.pop() or None if len(books) == 1 else None


def combo_options(db: Session, prog: AnalystProgression, now: datetime) -> dict[str, Any]:
    """Le giocate dell'analista che possono fare da gamba, per la finestra «Crea doppia» (02/01/2027). Non scrive nulla."""
    day = calc.rome_day(now)
    rows = db.execute(
        select(AnalystEntry).where(AnalystEntry.user_id == prog.user_id, AnalystEntry.match_date >= day - timedelta(days=1))
    ).scalars().all()
    entries = [e for e in rows if not _started(e, now)]
    fields = entry_fields(db, entries, now)
    far = datetime.max.replace(tzinfo=timezone.utc)
    usable = sorted((e for e in entries if fields[e.id]["can_combo"]), key=lambda e: (_aware(e.kickoff) or far, e.id))
    blocked = {PROG_CLOSED: "Progressione chiusa", PROG_PAUSED: "Progressione in pausa", PROG_STOP: "Stop del mese raggiunto"}.get(prog.status)
    return {
        "progression_id": prog.id,
        "blocked": blocked,
        "options": [
            {
                "entry_id": e.id,
                "today_fixture_id": e.today_fixture_id,
                "match": "|".join(str(x) for x in _match_key(e)),
                "home_team": e.home_team,
                "away_team": e.away_team,
                "league_name": e.league_name,
                "kickoff": _aware(e.kickoff).isoformat() if e.kickoff else None,
                "market_key": e.market_key,
                "market_label": e.market_label,
                "quota": f"{calc.D(e.quota):.2f}",
                "bookmaker": e.bookmaker,
                "in_progression": fields[e.id]["state"] == "in",
            }
            for e in usable
        ],
    }


def combo_preconditions(db: Session, prog: AnalystProgression, entries: list[AnalystEntry]) -> str | None:
    if prog.status == PROG_CLOSED:
        return "Progressione chiusa"
    if prog.status == PROG_PAUSED:
        return "Progressione in pausa"
    if any(calc.month_of(calc.rome_day(_aware(e.kickoff), e.match_date)) != prog.month for e in entries):
        return "Le due gare devono essere nel mese in corso della progressione"
    if any(e.outcome in SETTLED for e in entries):
        return "Una delle due giocate è già chiusa"
    if any(_in_segni(db, e.id) for e in entries):
        return "Una delle due giocate è in una progressione Segni X: sta in una sola progressione"
    if any(_segni_market(e) for e in entries):
        return _segni_refusal()
    key = combo.combo_key([e.id for e in entries])
    if db.execute(select(AnalystProgressionEntry.id).where(AnalystProgressionEntry.combo_key == key)).first() is not None:
        return "Questa doppia è già in progressione"
    return None


def check_combo(db: Session, prog: AnalystProgression, entry_ids: Any, quota: Any, now: datetime, cap_reason: str | None = None) -> dict[str, Any]:
    entries = combo_entries(db, prog, entry_ids)
    total = combo_total_quota(entries, quota)
    chk = combo_checks(db, prog, entries, total, now, cap_reason)
    pre = combo_preconditions(db, prog, entries)
    from app.services.analyst.advice import for_leg

    for leg, e in zip(chk["legs"], entries):  # «Consigli del tool» di tutte e due le gambe
        leg["advice"] = for_leg(db, e, now)
    return {**_public(chk), "blocked": pre, "ok": chk["ok"] and pre is None}


def add_combo(
    db: Session, prog: AnalystProgression, entry_ids: Any, quota: Any, user_id: int | None, now: datetime | None = None, cap_reason: str | None = None,
    *, bookmaker: Any = None,
) -> dict[str, Any]:
    now = now or _now()
    entries = combo_entries(db, prog, entry_ids)
    total = combo_total_quota(entries, quota)
    _ready_to_add(db, prog, now)
    pre = combo_preconditions(db, prog, entries)
    if pre:
        raise ProgressionError(409, pre)
    chk = combo_checks(db, prog, entries, total, now, cap_reason)
    _refuse_if_failed(chk)
    first = entries[0]
    pe = AnalystProgressionEntry(
        progression_id=prog.id,
        entry_id=first.id,
        active_key=None,  # la stessa giocata puo' stare in progressione anche da singola
        combo_key=combo.combo_key([e.id for e in entries]),
        legs_json=[{"entry_id": e.id, "quota": str(calc.D(e.quota))} for e in entries],
        day=chk["_day"],
        kickoff=first.kickoff,
        quota=total,
        pct=prog.pct,
        bank_morning=chk["_morning"],
        stake=chk["_stake"],
        is_exception=bool(chk["is_exception"]),
        exception_reason=chk["exception_reason"],
        added_at=now,
        added_by=user_id,
        coef_quota=calc.q6(chk["_coef_quota"]),
        coef_calo=chk["_coef_calo"],
        calo_pct=chk["_calo"],
        calo_peak=chk["_peak"],
        mode=MODE_REAL,
        bookmaker=(" ".join(str(bookmaker or "").split())[:BOOKMAKER_MAX] or chk["bookmaker"]),
    )
    db.add(pe)
    for x in entries:  # una gamba che non e' anche singola non ha una puntata sua: i soldi sono sulla doppia
        if db.execute(select(AnalystProgressionEntry.id).where(AnalystProgressionEntry.active_key == x.id)).first() is None:
            x.stake = None
    _first_real_play(db, prog, now)
    log(
        db, prog.id, user_id, "aggiunta",
        f"{_author(db, prog, user_id)} mette in progressione la {combo.text(db, pe, first)} a quota {calc.fmt_quota(total)} "
        + f"({calc.fmt_eur(pe.stake)} €: {chk['stake_formula']})."
        + (f" Eccezione: {pe.exception_reason}" if pe.is_exception else ""),
        now,
    )
    db.commit()
    return {**_public(chk), "row_id": pe.id}


BOOKMAKER_MAX = 40


def _author(db: Session, prog: AnalystProgression, user_id: int | None) -> str:
    """Chi scrive nel Registro: l'analista, o l'amministratore che lo fa per lui (02/01/2027)."""
    nm = names(db, {prog.user_id, user_id})
    who = nm.get(prog.user_id, "L'analista")
    if user_id == prog.user_id:
        return who
    admin = nm.get(user_id) if user_id is not None else None
    return f"L'amministratore{f' {admin}' if admin else ''}, per {who},"


def _active_row(db: Session, prog: AnalystProgression, entry_id: int | None, row_id: int | None) -> AnalystProgressionEntry:
    """La riga attiva di una singola (id della giocata) o di una schedina (id della riga)."""
    q = select(AnalystProgressionEntry).where(AnalystProgressionEntry.progression_id == prog.id)
    if row_id is not None:
        q = q.where(AnalystProgressionEntry.id == row_id, AnalystProgressionEntry.combo_key.is_not(None))
    else:
        q = q.where(AnalystProgressionEntry.active_key == entry_id)
    pe = db.execute(q).scalar_one_or_none()
    if pe is None:
        raise ProgressionError(404, "La giocata non è in questa progressione")
    return pe


def remove_entry(
    db: Session, prog: AnalystProgression, entry_id: int | None, reason: str, user_id: int | None, now: datetime | None = None, *, row_id: int | None = None
) -> None:
    """Toglie una singola (entry_id) o una schedina (row_id), solo prima del via: la puntata torna subito disponibile."""
    now = now or _now()
    reason = " ".join((reason or "").split())
    if len(reason) < REMOVE_MIN:
        raise ProgressionError(400, f"Il motivo deve avere almeno {REMOVE_MIN} caratteri")
    pe = _active_row(db, prog, entry_id, row_id)
    e = db.get(AnalystEntry, pe.entry_id)
    if e is not None and any(_started(x, now) for x in combo.entries_of(db, pe, e)):
        raise ProgressionError(409, "La gara è iniziata: la giocata resta bloccata nella progressione")
    game = combo.text(db, pe, e) if e else f"giocata {entry_id}"
    if e is not None and not combo.is_combo(pe):
        e.stake = None  # fuori dal registro non c'e' piu' una puntata
    pe.active_key = None
    pe.combo_key = None
    pe.removed_at = now
    pe.removed_by = user_id
    pe.remove_reason = reason
    log(db, prog.id, user_id, "tolta", f"{_author(db, prog, user_id)} toglie dalla progressione {game}. Motivo: {reason}", now)
    db.commit()


def stake_preview(db: Session, prog: AnalystProgression, quota: Any, now: datetime) -> dict[str, Any]:
    """Stake che la progressione darebbe adesso a questa quota (modulo «Aggiungi al diario»): stesso calcolo del
    salvataggio, cosi' la puntata scritta nel Diario e' quella della progressione."""
    try:
        q = calc.D(quota)
    except Exception:  # noqa: BLE001
        raise ProgressionError(400, "Quota non valida") from None
    if not q > 1:
        raise ProgressionError(400, "Quota non valida")
    rules = load_rules(db)
    st = state(db, prog, now, rules)
    coef_q = calc.coef_quota(q)
    stake = calc.quota_stake(st.reference_bank, prog.pct, q, st.coef_calo)
    return {
        "quota": f"{q:.2f}",
        "stake": _money(stake),
        "reference_bank": _money(st.reference_bank),
        "stake_coef_quota": f"{coef_q:.6f}",
        "stake_coef_calo": f"{st.coef_calo:.2f}",
        "calo_pct": f"{st.calo:.2f}",
        "stake_formula": calc.stake_formula(prog.pct, coef_q, st.coef_calo),
        "exposure": _money(st.exposure),
        "exposure_cap": _money(st.cap),
    }


def set_stake(
    db: Session, prog: AnalystProgression, entry_id: int | None, stake: Any, reason: str, user_id: int | None, now: datetime | None = None, *, row_id: int | None = None
) -> None:
    """Lo stake e' calcolato e bloccato (07/12/2026, punto 3): lo cambia solo l'amministratore, con il motivo nel
    Registro, e solo finche' la giocata non e' chiusa."""
    now = now or _now()
    reason = " ".join((reason or "").split())
    if len(reason) < REMOVE_MIN:
        raise ProgressionError(400, f"Il motivo deve avere almeno {REMOVE_MIN} caratteri")
    try:
        new = calc.q2(stake)
    except Exception:  # noqa: BLE001
        raise ProgressionError(400, "Stake non valido") from None
    if new <= 0:
        raise ProgressionError(400, "Stake non valido")
    pe = _active_row(db, prog, entry_id, row_id)
    if pe.profit is not None:
        raise ProgressionError(409, "Giocata già chiusa: lo stake non si cambia più")
    old = calc.q2(pe.stake)
    if new == old:
        raise ProgressionError(409, "Lo stake è già questo")
    pe.stake = new
    pe.stake_note = reason
    e = db.get(AnalystEntry, pe.entry_id)
    if e is not None:
        sync_entry_money(pe, e)  # la puntata del Diario e' sempre quella del registro
    game = combo.text(db, pe, e) if e else f"giocata {entry_id}"
    log(
        db, prog.id, user_id, "stake",
        f"Stake di {game} cambiato dall'amministratore: {calc.fmt_eur(old)} € → {calc.fmt_eur(new)} €. Motivo: {reason}",
        now,
    )
    db.commit()


# --- amministrazione ---------------------------------------------------------------------------------------


def open_progression(
    db: Session,
    analyst_id: int,
    initial_bank: Any,
    pct: Any,
    user_id: int | None,
    now: datetime | None = None,
    start_month: date | None = None,
) -> AnalystProgression:
    """Apre la progressione. Con start_month (1° di un mese passato) la ricostruisce dalle giocate gia' chiuse
    dell'analista, mese per mese, e chiude i mesi finiti (da approvare): e' cosi' che nasce «Novembre (reale)»
    di Cristian, 65 giocate chiuse all'1% -> 1.007,02 EUR. Il mese in corso non si ricostruisce: le sue giocate
    entrano solo con «Metti in progressione», prima del via."""
    now = now or _now()
    current = calc.month_of(calc.rome_day(now))
    if start_month is not None:
        start_month = calc.month_of(start_month)
        if start_month >= current:
            start_month = None  # mese in corso: parte da oggi
    rules = load_rules(db)
    bank = calc.q2(initial_bank if initial_bank not in (None, "") else rules["initial_bank"])
    p = calc.D(pct if pct not in (None, "") else rules["default_pct"])
    if bank <= 0:
        raise ProgressionError(400, "La cassa iniziale deve essere maggiore di zero")
    if p not in {calc.D(x) for x in calc.PCT_OPTIONS} or p > calc.D(rules["max_pct"]):
        raise ProgressionError(400, "Percentuale non valida")
    user = db.get(AppUser, analyst_id)
    if user is None or not user.is_active:
        raise ProgressionError(404, "Analista non trovato")
    if db.execute(select(AnalystProgression.id).where(AnalystProgression.open_key == analyst_id)).first() is not None:
        raise ProgressionError(409, "L'analista ha già una progressione aperta")
    prog = AnalystProgression(
        user_id=analyst_id,
        open_key=analyst_id,
        opened_at=now,
        opened_by=user_id,
        initial_bank=bank,
        pct=p,
        status=PROG_ACTIVE,
        month=start_month or current,
        month_start_bank=bank,
        hwm=bank,
        rebuilt_from=start_month,
    )
    db.add(prog)
    db.flush()
    who = f"{user.first_name} {user.last_name}".strip()
    log(db, prog.id, user_id, "attivata", f"Attivata la progressione di {who}: cassa {calc.fmt_eur(bank)} €, {p:g}%.", now)
    if start_month is not None:
        _rebuild(db, prog, current, rules, user_id, now)
    db.commit()
    return prog


def _rebuild(db: Session, prog: AnalystProgression, current: date, rules: dict[str, Any], user_id: int | None, now: datetime) -> None:
    """Ricostruisce i mesi da prog.month a current (escluso) con le giocate chiuse dell'analista, nell'ordine del
    via, con le regole di sempre: cassa del mattino, puntata = % x cassa del mattino, stop del mese (dopo il giorno
    dello stop le giocate non entrano). Il tetto di esposizione non si applica: sono giocate gia' fatte."""
    entries = list(
        db.execute(select(AnalystEntry).where(AnalystEntry.user_id == prog.user_id, AnalystEntry.outcome.in_(SETTLED))).scalars()
    )
    by_month: dict[date, list[tuple[date, AnalystEntry]]] = {}
    for e in entries:
        day = calc.rome_day(_aware(e.kickoff), e.match_date)
        m = calc.month_of(day)
        if prog.month <= m < current:
            by_month.setdefault(m, []).append((day, e))
    total = skipped = 0
    while prog.month < current:
        items = sorted(
            by_month.get(prog.month, []),
            key=lambda t: (t[0], _aware(t[1].kickoff) or datetime.min.replace(tzinfo=timezone.utc), t[1].id),
        )
        crow: list[calc.Row] = []
        stop_day: date | None = None
        for day, e in items:
            if stop_day is not None and day > stop_day:
                skipped += 1
                continue
            morning = calc.bank_morning(prog.month_start_bank, crow, day)
            stake = calc.stake_for(prog.pct, morning)
            profit = calc.outcome_profit(stake, e.quota, e.outcome)
            db.add(
                AnalystProgressionEntry(
                    progression_id=prog.id,
                    entry_id=e.id,
                    active_key=e.id,
                    day=day,
                    kickoff=e.kickoff,
                    quota=calc.D(e.quota),
                    pct=prog.pct,
                    bank_morning=morning,
                    stake=stake,
                    is_exception=bool(e.is_exception),
                    exception_reason=(e.exception_reason or None) if e.is_exception else None,
                    added_at=now,
                    added_by=user_id,
                    outcome=e.outcome,
                    profit=profit,
                    settled_at=now,
                )
            )
            crow.append(calc.Row(day=day, stake=stake, profit=profit))
            total += 1
            if stop_day is None and calc.is_stop(calc.bank_now(prog.month_start_bank, crow), prog.month_start_bank, rules["stop_pct"]):
                stop_day = day
        db.flush()
        _close_one(db, prog, _rows(db, prog, prog.month), rules, now)
        _start_next_month(db, prog, now)
    who = names(db, {prog.user_id}).get(prog.user_id, "")
    log(
        db, prog.id, user_id, "ricostruita",
        f"Progressione di {who} ricostruita dal 1° {calc.month_name(prog.rebuilt_from, True)} con {total} giocate chiuse"
        + (f" ({skipped} fuori per lo stop del mese)." if skipped else "."),
        now,
    )


def set_status(db: Session, prog: AnalystProgression, action: str, user_id: int | None, now: datetime | None = None) -> None:
    now = now or _now()
    if prog.status == PROG_CLOSED:
        raise ProgressionError(409, "Progressione chiusa")
    who = names(db, {prog.user_id}).get(prog.user_id, "")
    if action == "pause":
        if prog.status == PROG_PAUSED:
            raise ProgressionError(409, "Già in pausa")
        prog.status = PROG_PAUSED
        log(db, prog.id, user_id, "pausa", f"Progressione di {who} messa in pausa dall'amministratore.", now)
    elif action == "resume":
        if prog.status != PROG_PAUSED:
            raise ProgressionError(409, "La progressione non è in pausa")
        rules = load_rules(db)
        st = state(db, prog, now, rules)
        prog.status = PROG_STOP if st.bank_now <= st.stop else PROG_ACTIVE
        log(
            db, prog.id, user_id, "riattivata",
            f"Progressione di {who} riattivata dall'amministratore" + (" (resta lo stop del mese)." if prog.status == PROG_STOP else "."),
            now,
        )
    elif action == "close":
        prog.status = PROG_CLOSED
        prog.open_key = None
        prog.closed_at = now
        log(db, prog.id, user_id, "chiusa", f"Progressione di {who} chiusa dall'amministratore.", now)
    else:
        raise ProgressionError(400, "Azione sconosciuta")
    db.commit()


def request_pct(db: Session, prog: AnalystProgression, pct: Any, user_id: int | None, is_admin: bool, now: datetime | None = None) -> None:
    """La % scelta dal menu va approvata dall'amministratore e vale dalla giocata dopo l'approvazione (30/12/2026, punto
    11); il 1° del mese torna al 2%."""
    now = now or _now()
    rules = load_rules(db)
    try:
        p = int(calc.D(pct))
    except Exception:  # noqa: BLE001
        raise ProgressionError(400, "Percentuale non valida") from None
    menu = {m["pct"]: m for m in calc.pct_menu(clv_values(db, prog.user_id), rules)}
    if p not in menu:
        raise ProgressionError(400, "Percentuale non valida")
    if not menu[p]["enabled"]:
        raise ProgressionError(409, f"Il {p}% non si può chiedere: {menu[p]['reason']}")
    if calc.D(p) == calc.D(prog.pct) and prog.pct_next is None:
        raise ProgressionError(409, f"La progressione è già al {p}%")
    if calc.D(p) == calc.D(prog.pct):  # torna alla % del mese: la richiesta si annulla
        _clear_pct_request(prog)
        log(db, prog.id, user_id, "richiesta_pct", f"Richiesta di cambio percentuale annullata: resta {p}%", now)
    else:
        prog.pct_next = calc.D(p)
        prog.pct_next_requested_at = now
        prog.pct_next_requested_by = user_id
        prog.pct_next_approved_at = prog.pct_next_approved_by = None
        log(db, prog.id, user_id, "richiesta_pct", f"Richiesta: {p}% (da approvare; vale dalla prossima giocata, fino a fine mese)", now)
    db.commit()


def approve_pct(db: Session, prog: AnalystProgression, user_id: int | None, now: datetime | None = None) -> None:
    now = now or _now()
    if prog.pct_next is None:
        raise ProgressionError(409, "Nessuna richiesta di cambio percentuale")
    set_pct(db, prog, prog.pct_next, user_id, now)


def set_pct(db: Session, prog: AnalystProgression, pct: Any, user_id: int | None, now: datetime | None = None) -> None:
    """L'amministratore cambia la percentuale durante il mese: vale dalla prossima giocata, le puntate gia' messe non
    cambiano. Oltre il 2% resta il blocco finche' il CLV non e' positivo su 100 giocate dell'analista (risposta 3)."""
    now = now or _now()
    if prog.status == PROG_CLOSED:
        raise ProgressionError(409, "Progressione chiusa")
    try:
        p = int(calc.D(pct))
    except Exception:  # noqa: BLE001
        raise ProgressionError(400, "Percentuale non valida") from None
    menu = {m["pct"]: m for m in calc.pct_menu(clv_values(db, prog.user_id), load_rules(db))}
    if p not in menu:
        raise ProgressionError(400, "Percentuale non valida")
    if not menu[p]["enabled"]:
        raise ProgressionError(409, f"Il {p}% non si può usare: {menu[p]['reason']}")
    before = calc.D(prog.pct)
    _clear_pct_request(prog)
    if before != calc.D(p):
        prog.pct = calc.D(p)
        log(db, prog.id, user_id, "cambio_pct", f"Percentuale da {before:g}% a {p}%, dalla prossima giocata", now)
    db.commit()


def approve_month(db: Session, month_id: int, user_id: int | None, now: datetime | None = None) -> AnalystProgressionMonth:
    now = now or _now()
    m = db.get(AnalystProgressionMonth, month_id)
    if m is None:
        raise ProgressionError(404, "Chiusura non trovata")
    if m.status == MONTH_APPROVED:
        raise ProgressionError(409, "Chiusura già approvata")
    m.status = MONTH_APPROVED
    m.approved_by = user_id
    m.approved_at = now
    prog = db.get(AnalystProgression, m.progression_id)
    if prog is not None:
        from app.services.analyst import capital as cap

        cap.approve(db, prog.user_id, m.month, user_id, now)
    log(db, m.progression_id, user_id, "approva_chiusura", f"Approvata la chiusura di {m.month:%m/%Y}", now)
    db.commit()
    return m


# --- vista amministratori -------------------------------------------------------------------------------


def analysts(db: Session) -> list[AppUser]:
    """Analisti (D8): chi ha la scheda Diario (o e' amministratore) e ha almeno una giocata."""
    with_plays = {uid for (uid,) in db.execute(select(AnalystEntry.user_id).distinct()).all()}
    users = db.execute(select(AppUser).where(AppUser.is_active.is_(True))).scalars().all()
    return [u for u in users if u.id in with_plays and (u.role == ROLE_ADMIN or "diario-analisi" in (u.tabs_json or []))]


def _without(db: Session, uid: int, name: str | None) -> dict[str, Any]:
    """Riga «Non attivata» della tabella analisti (P4-6): giocate chiuse e vinte nelle Giocate, CLV con il numero."""
    won, closed = db.execute(
        select(func.count().filter(AnalystEntry.outcome == "won"), func.count()).where(AnalystEntry.user_id == uid, AnalystEntry.outcome.in_(SETTLED))
    ).one()
    clvs = clv_values(db, uid)
    return {
        "user_id": uid,
        "user_name": name,
        "plays": int(closed or 0),
        "won": int(won or 0),
        "clv": {"plays": len(clvs), "mean_pct": round(sum(clvs) / len(clvs) * 100, 1) if clvs else None},
    }


def admin_overview(db: Session, now: datetime) -> dict[str, Any]:
    rules = load_rules(db)
    progs = list(db.execute(select(AnalystProgression).order_by(AnalystProgression.opened_at.desc())).scalars())
    people = analysts(db)
    nm = names(db, {p.user_id for p in progs} | {u.id for u in people})
    open_progs = [p for p in progs if p.status != PROG_CLOSED]
    items = []
    total_bank = Decimal(0)
    total_exposure = Decimal(0)
    segni_on = cu.enabled(db)
    if segni_on:
        from app.services.analyst import segni_db as sdb
    for p in open_progs:
        s = summary(db, p, now, rules, nm)
        clvs = clv_values(db, p.user_id)
        s["clv"] = {"plays": len(clvs), "mean_pct": round(sum(clvs) / len(clvs) * 100, 1) if clvs else None}
        # cassa unica (20/12/2026): sotto ogni analista lo stato delle due progressioni Segni
        s["segni"] = sdb.mini(db, p.user_id, now) if segni_on else None
        items.append(s)
        if p.status in (PROG_ACTIVE, PROG_STOP, PROG_PAUSED):
            total_bank += calc.D(s["bank_now"])
        total_exposure += calc.D(s["exposure"])
    with_open = {p.user_id for p in open_progs}
    pending = list(db.execute(select(AnalystProgressionMonth).where(AnalystProgressionMonth.status == MONTH_TO_APPROVE).order_by(AnalystProgressionMonth.month)).scalars())
    last_month = db.execute(select(func.max(AnalystProgressionMonth.month))).scalar_one_or_none()
    shares = (
        list(db.execute(select(AnalystProgressionMonth).where(AnalystProgressionMonth.month == last_month)).scalars()) if last_month else []
    )
    logs = list(db.execute(select(AnalystProgressionLog).order_by(AnalystProgressionLog.at.desc(), AnalystProgressionLog.id.desc()).limit(40)).scalars())
    nm.update(names(db, {lg.user_id for lg in logs} - set(nm)))
    log_items = [
        {"at": _aware(lg.at).isoformat(), "user_name": nm.get(lg.user_id) if lg.user_id else "Sistema", "action": lg.action, "detail": lg.detail, "segni_label": None}
        for lg in logs
    ]
    if segni_on:
        # cassa unica (20/12/2026): nel registro anche le Segni, con l'etichetta viola «Segni X» o «Segni X PT»
        log_items = sorted(log_items + sdb.log_items(db, 40), key=lambda x: x["at"], reverse=True)[:40]
    return {
        "cards": {
            "pending_closes": [{"id": m.id, "progression_id": m.progression_id, "month": m.month.isoformat()} for m in pending],
            "total_bank": _money(total_bank),
            "active_count": sum(1 for p in open_progs if p.status == PROG_ACTIVE),
            "analysts_count": len(people),
            "admin_share": _money(sum((calc.D(m.admin_share) for m in shares), Decimal(0))),
            "analyst_share": _money(sum((calc.D(m.analyst_share) for m in shares), Decimal(0))),
            "shares_month": last_month.isoformat() if last_month else None,
            "shares_status": (
                None if not shares else ("Approvata" if all(m.status == MONTH_APPROVED for m in shares) else "Da approvare")
            ),
            "exposure": _money(total_exposure),
            "exposure_pct": f"{(total_exposure / total_bank * 100):.1f}" if total_bank else "0.0",
        },
        "progressions": items,
        "without": [_without(db, u.id, nm.get(u.id)) for u in people if u.id not in with_open],
        "rules": rules,
        "log": log_items,
    }


# --- colonna «Progressione» di Giocate --------------------------------------------------------------------


def entry_fields(db: Session, entries: list[AnalystEntry], now: datetime) -> dict[int, dict[str, Any]]:
    """Campo aggiunto (mai tolto) alle giocate: stato in progressione, puntata e motivo per cui non si aggiunge."""
    if not entries:
        return {}
    users = {e.user_id for e in entries}
    progs = {
        p.user_id: p
        for p in db.execute(select(AnalystProgression).where(AnalystProgression.open_key.in_(users))).scalars()
    }
    active = {
        pe.entry_id: pe
        for pe in db.execute(
            select(AnalystProgressionEntry).where(AnalystProgressionEntry.active_key.in_([e.id for e in entries]))
        ).scalars()
    }
    # schedine (12/12/2026): la stessa giocata puo' essere anche una gamba
    in_combos: dict[int, list[dict[str, Any]]] = {}
    for pe in combo.active_combos(db, progression_ids={p.id for p in progs.values()}) if progs else []:
        legs = combo.legs(db, pe)
        locked = any(_started(x, now) for _, x in legs)
        for _, x in legs:
            others = [f"{o.home_team} – {o.away_team}" for _, o in legs if o.id != x.id]
            in_combos.setdefault(x.id, []).append(
                {
                    "row_id": pe.id,
                    "progression_id": pe.progression_id,
                    "stake": _money(pe.stake),
                    "quota": f"{calc.D(pe.quota):.2f}",
                    "with": " + ".join(others),
                    "can_remove": not locked,
                }
            )
    out = _entry_states(entries, progs, active, now)
    # 17/12/2026: una giocata in una progressione Segni non si mette anche qui (casse separate)
    from app.models.analyst_segni import AnalystSegniEntry

    in_segni = {
        int(i) for (i,) in db.execute(select(AnalystSegniEntry.entry_id).where(AnalystSegniEntry.active_key.in_([e.id for e in entries]))).all()
    }
    for eid in in_segni:
        if eid in out and out[eid].get("state") == "can_add":
            out[eid]["state"] = "blocked"
            out[eid]["reason"] = "In una progressione Segni"
    for e in entries:
        prog = progs.get(e.user_id)
        out[e.id]["combos"] = in_combos.get(e.id, [])
        # si puo' scegliere per una schedina: progressione attiva, gara non iniziata, non live, non gia' in una schedina
        out[e.id]["can_combo"] = bool(
            prog is not None
            and prog.status == PROG_ACTIVE
            and not _started(e, now)
            and not is_live(e)
            and not in_combos.get(e.id)
            and e.id not in in_segni
            and not _segni_market(e)
            and e.outcome not in SETTLED
            and calc.month_of(calc.rome_day(_aware(e.kickoff), e.match_date)) == prog.month
        )
    return out


def _entry_states(
    entries: list[AnalystEntry], progs: dict[int, AnalystProgression], active: dict[int, AnalystProgressionEntry], now: datetime
) -> dict[int, dict[str, Any]]:
    out: dict[int, dict[str, Any]] = {}
    for e in entries:
        pe = active.get(e.id)
        prog = progs.get(e.user_id)
        started = _started(e, now)
        if pe is not None:
            out[e.id] = {
                "state": "in",
                "progression_id": pe.progression_id,
                "stake": _money(pe.stake),
                "can_remove": not started,
                "reason": None,
            }
            continue
        if prog is None:
            out[e.id] = {"state": "none", "progression_id": None, "stake": None, "can_remove": False, "reason": "Nessuna progressione attiva"}
            continue
        reason = None
        if started and live_add_open(e, now):
            started = False  # giocata live appena salvata: «Metti in progressione» resta possibile per 2 minuti
        if started:
            reason = "Iniziata: non si aggiunge più"
        elif prog.status == PROG_PAUSED:
            reason = "Progressione in pausa"
        elif prog.status == PROG_STOP:
            reason = "Stop del mese raggiunto"
        elif calc.month_of(calc.rome_day(_aware(e.kickoff), e.match_date)) != prog.month:
            reason = "Giocata di un altro mese"
        out[e.id] = {
            "state": "started" if started else ("can_add" if reason is None else "blocked"),
            "progression_id": prog.id,
            "stake": None,
            "can_remove": False,
            "reason": reason,
        }
    return out
