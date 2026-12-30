"""Chiusura in diretta delle giocate in progressione (06/12/2026).

Prima una giocata in progressione si chiudeva solo quando la partita risultava finita in Cecchino Today, e Today
aggiorna i risultati della giornata solo al giro delle 06:00 del giorno dopo: le giocate restavano «in corso» tutto
il giorno e occupavano il tetto di esposizione. Decisioni dell'utente del 06/12/2026:

- si controllano SOLO le giocate del Diario messe in una progressione (Giovanni, Cristian), mai il resto di Today,
  che continua ad aggiornarsi come prima (giro del mattino o pulsante);
- una giocata si chiude appena il suo esito e' certo, vinta o persa: Over PT 0.5 al primo gol, Under PT 1.5 al
  secondo gol del primo tempo, tutti i mercati del primo tempo all'intervallo, Over al gol che supera la linea,
  Under (finale) persa al gol che la supera; 1X2, doppie chance e Under vinto solo a fine partita (90 minuti);
- contro i gol annullati dal VAR un gol vale solo se e' stato segnato almeno 5 minuti di gioco prima (o se lo si
  e' gia' visto a un controllo di almeno 5 minuti prima); intervallo e fine partita valgono subito;
- il giro delle 06:00 ricontrolla ogni giocata chiusa qui con il finale ufficiale di Today: se l'esito non torna lo
  corregge, ricalcola la riga della progressione e lo scrive nel registro (reconcile_live_settled);
- una chiamata API-Football per gruppi di 20 partite (fixtures?ids=), tetto di chiamate al giorno;
- schedine (12/12/2026): si controllano le gambe finche' la schedina e' aperta; persa alla prima gamba persa.

Rinviate, cancellate, abbandonate o a tavolino (09/12/2026): giocata nulla subito, la puntata torna in cassa. Le sospese
o interrotte no: possono riprendere; se restano ferme ci pensa la chiusura del Diario (settle_entries, dopo 6 ore).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.analyst_journal import ENTRY_LOST, ENTRY_PENDING, ENTRY_VOID, ENTRY_WON, AnalystEntry
from app.models.analyst_progression import AnalystProgression, AnalystProgressionEntry
from app.models.cecchino_today_fixture import CecchinoTodayFixture

logger = logging.getLogger(__name__)

JOB_ID = "analyst_live_settle"
BATCH = 20
DAILY_CALL_CAP = 400
GOAL_CONFIRM_MIN = 5  # minuti di gioco dopo il gol prima di darlo per buono (VAR)
OBS_CONFIRM = timedelta(minutes=5)  # un punteggio gia' visto almeno 5 minuti prima vale come confermato
LOOKBACK = timedelta(hours=12)  # giocate con calcio d'inizio nelle ultime 12 ore (il resto lo chiude il mattino)
SLOW_AFTER = timedelta(hours=3)  # oltre 3 ore dal calcio d'inizio si ricontrolla ogni 30 minuti
SLOW_EVERY = timedelta(minutes=30)
FINAL_ONLY_FROM = timedelta(minutes=100)  # 1X2 e simili: si chiede solo da 100 minuti dopo il calcio d'inizio
ROME = ZoneInfo("Europe/Rome")

FINISHED = frozenset({"FT", "AET", "PEN"})
# 09/12/2026: rinviata, cancellata, abbandonata o assegnata a tavolino = giocata nulla subito (puntata in cassa)
VOID_NOW = frozenset({"PST", "CANC", "ABD", "AWD", "WO"})
VOID_LABELS = {
    "PST": "rinviata", "CANC": "cancellata", "ABD": "abbandonata", "AWD": "assegnata a tavolino",
    "WO": "assegnata a tavolino", "SUSP": "sospesa", "INT": "interrotta",
}
FIRST_HALF = "1H"
AFTER_HALF = frozenset({"HT", "2H", "ET", "BT", "P"})  # primo tempo concluso, partita non finita
AFTER_90 = frozenset({"ET", "BT", "P"})  # 90 minuti conclusi (supplementari, intervallo, rigori)
IN_PLAY_90 = frozenset({"1H", "HT", "2H", "LIVE"})

# mercati che si possono chiudere prima della fine: linea dei gol e periodo
PT_LINES = {"OVER_PT_0_5": ("over", 0.5), "OVER_PT_1_5": ("over", 1.5), "UNDER_PT_0_5": ("under", 0.5), "UNDER_PT_1_5": ("under", 1.5)}
PT_RESULT = frozenset({"HOME_PT", "DRAW_PT", "AWAY_PT"})
FT_LINES = {
    "OVER_0_5": ("over", 0.5), "OVER_1_5": ("over", 1.5), "OVER_2_5": ("over", 2.5), "OVER_3_5": ("over", 3.5),
    "UNDER_0_5": ("under", 0.5), "UNDER_1_5": ("under", 1.5), "UNDER_2_5": ("under", 2.5), "UNDER_3_5": ("under", 3.5),
}
EARLY_MARKETS = frozenset(PT_LINES) | PT_RESULT | frozenset(FT_LINES)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _parse(ts: Any) -> datetime | None:
    try:
        return _aware(datetime.fromisoformat(str(ts)))
    except (TypeError, ValueError):
        return None


def _int(v: Any) -> int | None:
    try:
        return None if v is None else int(v)
    except (TypeError, ValueError):
        return None


def _pair(block: Any) -> tuple[int, int] | None:
    if not isinstance(block, dict):
        return None
    h, a = _int(block.get("home")), _int(block.get("away"))
    return None if h is None or a is None else (h, a)


def _score(p: tuple[int, int] | None) -> str | None:
    return None if p is None else f"{p[0]}-{p[1]}"


# --- lettura della risposta API-Football ----------------------------------------------------------------------


def _period_of_minute(elapsed: int) -> int:
    return 1 if elapsed <= 45 else (2 if elapsed <= 90 else 3)


def _current_period(status: str, elapsed: int | None) -> float:
    if status == FIRST_HALF:
        return 1
    if status == "HT":
        return 1.5
    if status == "2H":
        return 2
    if status in AFTER_90:
        return 3
    if status in FINISHED:
        return 4
    return _period_of_minute(elapsed or 0)


def snapshot(item: dict[str, Any], prev_obs: dict[str, Any] | None, now: datetime) -> dict[str, Any]:
    """Stato della partita utile alla decisione: stato, minuto, gol attuali, gol confermati, primo tempo, 90'."""
    fx = item.get("fixture") or {}
    st = fx.get("status") or {}
    status = str(st.get("short") or "").upper()
    elapsed = _int(st.get("elapsed"))
    minute = (elapsed or 0) + (_int(st.get("extra")) or 0)
    goals = (0, 0) if status in ("NS", "TBD", "") else (_pair(item.get("goals")) or (0, 0))
    total = goals[0] + goals[1]
    score = item.get("score") or {}
    ht = _pair(score.get("halftime"))
    ft = _pair(score.get("fulltime"))

    # gol dagli eventi: valgono quelli segnati almeno 5 minuti di gioco fa, o in un periodo gia' concluso
    cur_period = _current_period(status, elapsed)
    by_events = 0
    has_events = False
    for ev in item.get("events") or []:
        if str(ev.get("type") or "").lower() != "goal" or "missed" in str(ev.get("detail") or "").lower():
            continue
        has_events = True
        t = ev.get("time") or {}
        g_el = _int(t.get("elapsed")) or 0
        g_min = g_el + (_int(t.get("extra")) or 0)
        if cur_period > _period_of_minute(g_el) or minute - g_min >= GOAL_CONFIRM_MIN:
            by_events += 1
    confirmed = min(by_events, total)
    # punteggio gia' visto almeno 5 minuti fa (campionati senza eventi, o eventi in ritardo)
    if prev_obs:
        at = _parse(prev_obs.get("at"))
        prev_total = _int(prev_obs.get("total"))
        if at is not None and prev_total is not None and now - at >= OBS_CONFIRM and prev_obs.get("status") not in ("NS", "TBD"):
            confirmed = max(confirmed, min(prev_total, total))
    return {
        "status": status,
        "minute": minute,
        "goals": goals,
        "total": total,
        "confirmed": confirmed,
        "ht": ht,
        "ft": ft,
        "has_events": has_events,
    }


# --- decisione --------------------------------------------------------------------------------------------------


def _official(market_key: str, ft: tuple[int, int] | None, ht: tuple[int, int] | None) -> str | None:
    from app.services.cecchino_data_lab.run_v2.settlement import evaluate_market_outcome_v2

    result = {
        "fulltime": {"home": ft[0] if ft else None, "away": ft[1] if ft else None},
        "halftime": {"home": ht[0] if ht else None, "away": ht[1] if ht else None},
    }
    won = evaluate_market_outcome_v2(market_key, result).get("won")
    if won is None:
        return None
    return ENTRY_WON if won else ENTRY_LOST


def decide(market_key: str, snap: dict[str, Any]) -> tuple[str | None, str | None]:
    """(esito, fase) se l'esito della giocata e' gia' certo, altrimenti (None, None).

    fase: "in_corso" (gol confermato a partita in corso), "intervallo" (mercati del primo tempo), "finale"."""
    status = snap["status"]
    key = (market_key or "").upper()
    confirmed = int(snap.get("confirmed") or 0)
    is_pt = key in PT_LINES or key in PT_RESULT

    if status in VOID_NOW:
        return ENTRY_VOID, "annullata"

    if status in FINISHED:
        ft = snap.get("ft") or snap.get("goals")
        ht = snap.get("ht")
        out = _official(key, ft, ht)
        return (out, "finale") if out else (None, None)

    if is_pt:
        if status in AFTER_HALF:
            ht = snap.get("ht") or (snap.get("goals") if status == "HT" else None)
            if ht is None:
                return None, None
            out = _official(key, None, ht)
            return (out, "intervallo") if out else (None, None)
        if status == FIRST_HALF and key in PT_LINES:
            side, line = PT_LINES[key]
            if confirmed > line:
                return (ENTRY_WON if side == "over" else ENTRY_LOST), "in_corso"
        return None, None

    if status in AFTER_90:
        # supplementari o rigori: i 90 minuti sono finiti, vale il risultato dei 90 (score.fulltime)
        ft = snap.get("ft")
        if ft is None:
            return None, None
        out = _official(key, ft, snap.get("ht"))
        return (out, "finale") if out else (None, None)

    if status in IN_PLAY_90 and key in FT_LINES:
        side, line = FT_LINES[key]
        if confirmed > line:
            return (ENTRY_WON if side == "over" else ENTRY_LOST), "in_corso"
    return None, None


# --- giocate da controllare ---------------------------------------------------------------------------------------


def open_progression_entries(db: Session, now: datetime) -> list[AnalystEntry]:
    """Giocate aperte messe in progressione (riga non tolta), da sole o in una schedina aperta, partite nelle ultime 12 ore."""
    from app.services.analyst.progression_combo import active_combos, leg_ids

    # niente DISTINCT sulle righe intere: Postgres non confronta le colonne json; si filtra per id
    in_progression = select(AnalystProgressionEntry.entry_id).where(
        AnalystProgressionEntry.removed_at.is_(None),
        AnalystProgressionEntry.profit.is_(None),
    )
    legs = [i for pe in active_combos(db, open_only=True) for i in leg_ids(pe)]
    # 17/12/2026: anche le giocate aperte delle progressioni Segni X e X PT (la X PT si chiude a fine primo tempo)
    from app.models.analyst_segni import AnalystSegniEntry

    in_segni = select(AnalystSegniEntry.entry_id).where(AnalystSegniEntry.removed_at.is_(None), AnalystSegniEntry.outcome.is_(None))
    q = select(AnalystEntry).where(
        or_(AnalystEntry.id.in_(in_progression), AnalystEntry.id.in_(legs), AnalystEntry.id.in_(in_segni)),
        AnalystEntry.outcome == ENTRY_PENDING,
        AnalystEntry.kickoff.is_not(None),
        AnalystEntry.kickoff <= now,
        AnalystEntry.kickoff >= now - LOOKBACK,
    )
    return list(db.execute(q).scalars().all())


def due_for_check(entry: AnalystEntry, now: datetime) -> bool:
    ko = _aware(entry.kickoff)
    if ko is None:
        return False
    if (entry.market_key or "").upper() not in EARLY_MARKETS and now - ko < FINAL_ONLY_FROM:
        return False
    if now - ko > SLOW_AFTER:
        last = _parse((entry.live_settle_json or {}).get("last_check"))
        if last is not None and now - last < SLOW_EVERY:
            return False
    return True


WATCH_UNTIL = FINAL_ONLY_FROM  # dopo, se il mercato non e' gia' chiuso, ci pensa due_for_check


def due_for_watch(entry: AnalystEntry, now: datetime) -> bool:
    """Punteggio dal vivo per la home (09/12/2026): anche le giocate che si chiudono solo a fine partita (1X2,
    doppie chance) si chiedono dal calcio d'inizio, nello stesso gruppo da 20, per mostrare minuto e punteggio.
    Non si decide nulla prima di FINAL_ONLY_FROM: lo fa sempre due_for_check."""
    ko = _aware(entry.kickoff)
    return ko is not None and timedelta(0) <= now - ko < WATCH_UNTIL


def _provider_id(db: Session, entry: AnalystEntry) -> int | None:
    if entry.provider_fixture_id:
        return int(entry.provider_fixture_id)
    fx = db.get(CecchinoTodayFixture, entry.today_fixture_id) if entry.today_fixture_id else None
    return int(fx.provider_fixture_id) if fx is not None and fx.provider_fixture_id else None


def calls_today(db: Session, now: datetime) -> int:
    from app.models.api_usage_event import ApiUsageEvent

    local = now.astimezone(ROME)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    return int(
        db.execute(select(func.count()).select_from(ApiUsageEvent).where(ApiUsageEvent.job_id == JOB_ID, ApiUsageEvent.created_at >= start)).scalar()
        or 0
    )


# --- giro ---------------------------------------------------------------------------------------------------------


def _apply_live(entry: AnalystEntry, outcome: str, phase: str, snap: dict[str, Any], now: datetime) -> None:
    from app.services.analyst.journal import _apply

    ht = snap.get("ht") if phase != "in_corso" else None
    if phase == "intervallo" and ht is None and snap.get("status") == "HT":
        ht = snap.get("goals")
    ft = (snap.get("ft") or snap.get("goals")) if phase == "finale" or snap.get("status") in FINISHED else None
    _apply(entry, outcome, _score(ht), _score(ft), now)
    info = dict(entry.live_settle_json or {})
    info.update(
        {
            "phase": phase,
            "status": snap.get("status"),
            "minute": snap.get("minute"),
            "score": _score(snap.get("goals")),
            "decided_at": now.isoformat(),
            "outcome": outcome,
            "verified": None,
        }
    )
    if outcome == ENTRY_VOID:
        info["void_status"] = snap.get("status")
    entry.settle_source = "live"
    entry.live_settle_json = info


def run_live_settle(
    db: Session,
    client: Any,
    now: datetime | None = None,
    *,
    daily_cap: int = DAILY_CALL_CAP,
) -> dict[str, Any]:
    """Un giro: chiede le partite delle giocate aperte in progressione e chiude quelle con esito certo."""
    from app.services.analyst import progression_db as pdb
    from app.services.analyst.progression_combo import rows_with_entry

    now = now or _now()
    out: dict[str, Any] = {"open": 0, "checked": 0, "calls": 0, "settled": 0, "skipped_cap": False, "errors": 0, "decisions": []}
    entries = open_progression_entries(db, now)
    out["open"] = len(entries)
    todo: dict[int, list[tuple[AnalystEntry, bool]]] = {}
    for e in entries:
        decide_now = due_for_check(e, now)
        if not decide_now and not due_for_watch(e, now):
            continue
        pid = _provider_id(db, e)
        if pid:
            todo.setdefault(pid, []).append((e, decide_now))
    if not todo:
        return out
    used = calls_today(db, now)
    ids = sorted(todo)
    touched_progressions: set[int] = set()
    for i in range(0, len(ids), BATCH):
        if used + out["calls"] >= daily_cap:
            out["skipped_cap"] = True
            logger.warning("chiusura in diretta: tetto di %s chiamate al giorno raggiunto", daily_cap)
            break
        chunk = ids[i : i + BATCH]
        try:
            items = client.get_fixtures_by_ids(chunk)
        except Exception:  # noqa: BLE001 - un gruppo non ferma gli altri
            logger.warning("chiusura in diretta: gruppo non scaricato", exc_info=True)
            out["errors"] += 1
            continue
        out["calls"] += 1
        by_id = {int((it.get("fixture") or {}).get("id") or 0): it for it in items}
        for pid in chunk:
            item = by_id.get(pid)
            if item is None:
                continue
            for e, decide_now in todo[pid]:
                out["checked"] += 1
                info = dict(e.live_settle_json or {})
                snap = snapshot(item, info.get("obs"), now)
                info["last_check"] = now.isoformat()
                # score (09/12/2026): il punteggio per le card della home e le notifiche dei gol
                info["obs"] = {
                    "at": now.isoformat(), "total": snap["total"], "status": snap["status"], "minute": snap["minute"],
                    "score": _score(snap["goals"]),
                }
                e.live_settle_json = info
                # rinviata/annullata: nulla appena il via e' passato, anche per i mercati 1X2 (09/12/2026)
                if not decide_now and snap["status"] not in VOID_NOW:
                    continue
                outcome, phase = decide(e.market_key, snap)
                if outcome is None:
                    continue
                _apply_live(e, outcome, phase or "finale", snap, now)
                out["settled"] += 1
                out["decisions"].append(
                    {"entry_id": e.id, "match": f"{e.home_team} - {e.away_team}", "market": e.market_key, "outcome": outcome, "phase": phase,
                     "minute": snap["minute"], "score": _score(snap["goals"])}
                )
                touched_progressions.update(int(pe.progression_id) for pe in rows_with_entry(db, e.id))
    db.flush()
    for prog_id in touched_progressions:
        prog = db.get(AnalystProgression, prog_id)
        if prog is not None:
            pdb.settle_rows(db, prog, now)
    _sync_segni(db, now)
    db.commit()
    return out


def _sync_segni(db: Session, now: datetime) -> None:
    """Righe delle progressioni Segni (17/12/2026): prendono l'esito appena la giocata del Diario e' chiusa."""
    from app.services.analyst import segni_db

    try:
        segni_db.sync(db, None, now)
    except Exception:  # noqa: BLE001 - le progressioni del 05/12 non si fermano per le Segni
        logger.exception("chiusura delle righe Segni non riuscita")


def settle_from_journal(db: Session, now: datetime | None = None) -> dict[str, int]:
    """Chiusura del Diario anche dal cron (09/12/2026): rinviate e annullate, anche piu' vecchie di 12 ore, diventano
    nulle senza che nessuno apra la pagina; le righe della progressione prendono l'esito (la puntata torna in cassa)."""
    from app.services.analyst import progression_db as pdb
    from app.services.analyst.journal import settle_entries

    now = now or _now()
    touched = settle_entries(db, now=now)
    prog_ids = {
        int(pid)
        for (pid,) in db.execute(
            select(AnalystProgressionEntry.progression_id).where(
                AnalystProgressionEntry.removed_at.is_(None),
                AnalystProgressionEntry.profit.is_(None),
            )
        ).all()
    }
    rows = 0
    for pid in sorted(prog_ids):
        prog = db.get(AnalystProgression, pid)
        if prog is not None:
            rows += pdb.settle_rows(db, prog, now)
    _sync_segni(db, now)
    db.commit()
    return {"entries": touched, "rows": rows}


# --- ricontrollo del mattino ------------------------------------------------------------------------------------


def reconcile_live_settled(db: Session, now: datetime | None = None, *, lookback_days: int = 14) -> dict[str, int]:
    """Confronta ogni giocata chiusa in diretta con il finale ufficiale di Today; se l'esito non torna lo corregge,
    ricalcola le righe della progressione e lo scrive nel registro. Si puo' rifare senza danni."""
    from app.core.constants import FINISHED_STATUSES
    from app.services.analyst import progression as calc
    from app.services.analyst import progression_combo as combo
    from app.services.analyst import progression_db as pdb
    from app.services.analyst.journal import _apply

    now = now or _now()
    out = {"checked": 0, "confirmed": 0, "corrected": 0, "waiting": 0}
    rows = db.execute(
        select(AnalystEntry).where(
            AnalystEntry.settle_source == "live",
            AnalystEntry.outcome.in_((ENTRY_WON, ENTRY_LOST)),
            AnalystEntry.settled_at >= now - timedelta(days=lookback_days),
        )
    ).scalars().all()
    for e in rows:
        info = dict(e.live_settle_json or {})
        if info.get("verified") is not None:
            continue
        out["checked"] += 1
        fx = db.get(CecchinoTodayFixture, e.today_fixture_id) if e.today_fixture_id else None
        if fx is None or (fx.fixture_status or "").upper() not in FINISHED_STATUSES:
            out["waiting"] += 1
            continue
        home = fx.score_fulltime_home if fx.score_fulltime_home is not None else fx.goals_home
        away = fx.score_fulltime_away if fx.score_fulltime_away is not None else fx.goals_away
        ft = (int(home), int(away)) if home is not None and away is not None else None
        ht = (int(fx.score_halftime_home), int(fx.score_halftime_away)) if fx.score_halftime_home is not None and fx.score_halftime_away is not None else None
        official = _official(e.market_key, ft, ht)
        if official is None:
            out["waiting"] += 1
            continue
        if official == e.outcome:
            e.result_ht, e.result_ft = _score(ht), _score(ft)
            info.update({"verified": True, "verified_at": now.isoformat()})
            e.live_settle_json = info
            out["confirmed"] += 1
            continue
        before = e.outcome
        _apply(e, official, _score(ht), _score(ft), now)
        info.update({"verified": False, "verified_at": now.isoformat(), "live_outcome": before})
        e.live_settle_json = info
        out["corrected"] += 1
        label = {"won": "vinta", "lost": "persa"}
        for pe in combo.rows_with_entry(db, e.id):
            if pe.profit is None:
                continue  # la riga prendera' l'esito giusto con settle_rows
            # la schedina si ricalcola da tutte le gambe: puo' restare com'era, cambiare o tornare in corso
            outcome, profit = combo.row_result(db, pe, e)
            profit = None if profit is None else calc.q2(profit)
            if outcome == pe.outcome and profit is not None and calc.D(profit) == calc.D(pe.profit):
                continue
            pe.outcome = outcome
            pe.profit = profit
            pe.settled_at = now if outcome else None
            pdb.log(
                db, pe.progression_id, None, "correzione",
                f"{e.home_team} - {e.away_team} ({e.market_label}): chiusa in diretta {label.get(before, before)}, "
                f"il finale ufficiale {_score(ft) or '—'} la da' {label.get(official, official)}. "
                + (f"Doppia: {label.get(outcome or '', 'di nuovo in corso')}." if combo.is_combo(pe) else "Esito corretto."),
                now,
            )
            db.flush()
            prog = db.get(AnalystProgression, pe.progression_id)
            if prog is not None:
                pdb._check_stop(db, prog, now)
    if out["confirmed"] or out["corrected"]:
        db.commit()
    return out


def live_note(entry: Any) -> str | None:
    """Testo breve per il Diario e le Progressioni: quando e come e' stata chiusa in diretta."""
    info = getattr(entry, "live_settle_json", None) or {}
    if getattr(entry, "outcome", None) == ENTRY_VOID and info.get("void_status"):
        return f"Partita {VOID_LABELS.get(str(info['void_status']), 'annullata')}: giocata nulla, la puntata torna in cassa"
    if getattr(entry, "settle_source", None) != "live":
        return None
    phase = info.get("phase")
    if phase == "in_corso":
        text = f"Chiusa in diretta al {info.get('minute')}' ({info.get('score')})"
    elif phase == "intervallo":
        text = "Chiusa all'intervallo"
    else:
        text = "Chiusa al fischio finale"
    if info.get("verified") is True:
        text += " · confermata dal finale"
    elif info.get("verified") is False:
        was = {"won": "vinta", "lost": "persa"}.get(info.get("live_outcome"), info.get("live_outcome"))
        text += f" · corretta col finale ufficiale (in diretta: {was})"
    return text
