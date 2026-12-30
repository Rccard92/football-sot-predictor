"""«Progressioni live» in cima alla home (09/12/2026).

Una sola lettura per la home: per ogni analista con una progressione non chiusa un riepilogo (cassa, mese, oggi,
calo) e le giocate divise in tre gruppi: in campo adesso, da giocare, chiuse di recente. Ogni giocata porta i loghi
delle squadre (dalla partita di Today) e, se iniziata, minuto e punteggio visti dal cron della chiusura in diretta
(ogni 10 minuti, live_settle_json.obs): nessuna chiamata API-Football da qui.

L'analista vede solo la sua progressione, gli amministratori tutte (come il riquadro /recent).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystEntry
from app.models.analyst_progression import PROG_CLOSED, AnalystProgression, AnalystProgressionEntry
from app.models.app_user import AppUser
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.services.analyst import cassa_unica as cu
from app.services.analyst import progression as calc
from app.services.analyst import progression_combo as combo
from app.services.analyst import progression_db as pdb

ROME = ZoneInfo("Europe/Rome")
CLOSED_DAYS = 10  # chiuse degli ultimi 10 giorni
CLOSED_LIMIT = 16

STATUS_LABELS = {
    "TBD": "da definire", "NS": "non iniziata", "1H": "1° tempo", "HT": "intervallo", "2H": "2° tempo",
    "ET": "supplementari", "BT": "pausa supplementari", "P": "rigori", "LIVE": "in corso", "FT": "finita",
    "AET": "finita ai supplementari", "PEN": "finita ai rigori", "SUSP": "sospesa", "INT": "interrotta",
    "PST": "rinviata", "CANC": "cancellata", "ABD": "abbandonata", "AWD": "a tavolino", "WO": "a tavolino",
}
IN_PLAY = frozenset({"1H", "HT", "2H", "ET", "BT", "P", "LIVE"})
FINISHED = frozenset({"FT", "AET", "PEN"})


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def first_names(db: Session, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = db.execute(select(AppUser.id, AppUser.first_name, AppUser.last_name).where(AppUser.id.in_(ids))).all()
    return {uid: (fn or ln or f"Analista {uid}").strip() for uid, fn, ln in rows}


def logos(db: Session, entries: list[AnalystEntry]) -> dict[int, dict[str, str | None]]:
    """Loghi di squadre e campionato per giocata (entry id), dalla partita di Today; per id interno o del fornitore."""
    by_today = {e.today_fixture_id for e in entries if e.today_fixture_id}
    by_provider = {int(e.provider_fixture_id) for e in entries if e.provider_fixture_id and not e.today_fixture_id}
    fx_by_id: dict[int, CecchinoTodayFixture] = {}
    fx_by_provider: dict[int, CecchinoTodayFixture] = {}
    if by_today:
        for fx in db.execute(select(CecchinoTodayFixture).where(CecchinoTodayFixture.id.in_(by_today))).scalars():
            fx_by_id[fx.id] = fx
    if by_provider:
        for fx in db.execute(select(CecchinoTodayFixture).where(CecchinoTodayFixture.provider_fixture_id.in_(by_provider))).scalars():
            if fx.provider_fixture_id is not None:
                fx_by_provider[int(fx.provider_fixture_id)] = fx
    out: dict[int, dict[str, str | None]] = {}
    for e in entries:
        fx = fx_by_id.get(e.today_fixture_id) if e.today_fixture_id else None
        if fx is None and e.provider_fixture_id:
            fx = fx_by_provider.get(int(e.provider_fixture_id))
        out[e.id] = {
            "home_logo": getattr(fx, "home_team_logo_url", None),
            "away_logo": getattr(fx, "away_team_logo_url", None),
            "league_logo": getattr(fx, "league_logo_url", None),
        }
    return out


def _trend(market_key: str, status: str, score: str | None, ht: str | None) -> str | None:
    """«won» / «lost» se la partita finisse adesso (solo indicazione per la card, non chiude nulla)."""
    from app.services.analyst.live_settle import _official

    def pair(s: str | None) -> tuple[int, int] | None:
        try:
            h, a = str(s).split("-")
            return int(h), int(a)
        except (AttributeError, ValueError):
            return None

    goals = pair(score)
    if goals is None or status not in IN_PLAY | FINISHED:
        return None
    half = pair(ht) or (goals if status == "1H" else None)
    try:
        return _official(market_key, goals, half)
    except Exception:  # noqa: BLE001 - mercato non riconosciuto: niente indicazione
        return None


def watch_payload(e: AnalystEntry) -> dict[str, Any] | None:
    obs = (e.live_settle_json or {}).get("obs") or {}
    status = str(obs.get("status") or "").upper()
    if not status:
        return None
    score = obs.get("score")
    return {
        "status": status,
        "status_label": STATUS_LABELS.get(status, status.lower()),
        "minute": obs.get("minute"),
        "score": score,
        "seen_at": obs.get("at"),
        "in_play": status in IN_PLAY,
        "finished": status in FINISHED,
        "trend": _trend(e.market_key, status, score, e.result_ht),
    }


def _paper_bank(db: Session, prog: AnalystProgression, rules: dict[str, Any]) -> str | None:
    """Cassa di prova delle Segni (30/12/2026, punto 8), None finche' nessuna e' in prova."""
    if not cu.enabled(db):
        return None
    from app.services.analyst import paper_bank as pb

    return pdb._money(pb.state(db, prog.user_id, rules).bank) if pb.get(db, prog.user_id) is not None else None


def board(db: Session, user_id: int | None, now: datetime) -> dict[str, Any]:
    q = select(AnalystProgression).where(AnalystProgression.status != PROG_CLOSED)
    if user_id is not None:
        q = q.where(AnalystProgression.user_id == user_id)
    progs = list(db.execute(q.order_by(AnalystProgression.user_id)).scalars().all())
    nm = first_names(db, {p.user_id for p in progs})
    full = pdb.names(db, {p.user_id for p in progs})
    rules = pdb.load_rules(db)
    today = calc.rome_day(now)
    epoch = datetime.min.replace(tzinfo=timezone.utc)

    analysts: list[dict[str, Any]] = []
    items: list[tuple[AnalystProgressionEntry, AnalystEntry, dict[str, Any]]] = []
    segni_items: list[tuple[Any, AnalystEntry, dict[str, Any]]] = []
    for prog in progs:
        st = pdb.state(db, prog, now, rules)
        afters = calc.running_banks(prog.month_start_bank, st.calc_rows)
        after_by_id = {pe.id: a for (pe, _), a in zip(st.rows, afters)}
        rows = list(st.rows)
        # le chiuse degli ultimi giorni del mese prima (il 1° del mese la lista non resta vuota)
        if (today - prog.month).days < CLOSED_DAYS:
            prev = calc.month_of(prog.month - timedelta(days=1))
            rows = pdb._rows(db, prog, prev) + rows
        day_rows = [pe for pe, _ in st.rows if pe.day == today]
        day_closed = [pe for pe in day_rows if pe.profit is not None]
        summ = pdb.summary(db, prog, now, rules, full)
        analysts.append(
            {
                "user_id": prog.user_id,
                "name": nm.get(prog.user_id),
                "full_name": full.get(prog.user_id),
                "progression_id": prog.id,
                "status": prog.status,
                "status_label": summ["status_label"],
                "pct": summ["pct"],
                "bank_now": summ["bank_now"],
                "bank_available": summ["bank_available"],
                "exposure": summ["exposure"],
                "month_start_bank": summ["month_start_bank"],
                "month_profit": summ["month_profit"],
                "month_profit_pct": summ["month_profit_pct"],
                "calo_pct": summ.get("calo_pct"),
                "plays_won": summ["plays_won"],
                "plays_closed": summ["plays_closed"],
                "open_count": summ["plays_open"],
                # Word unico del 30/12/2026: consiglio sul calo, riquadro Doppie, fine mese e ricariche, cassa di prova
                "calo_advice": summ["calo_advice"],
                "doppie": summ["doppie"],
                "capital": summ["capital"],
                "paper_bank": _paper_bank(db, prog, rules),
                "today": {
                    "plays": len(day_rows),
                    "closed": len(day_closed),
                    "won": sum(1 for pe in day_closed if pe.outcome == "won"),
                    "lost": sum(1 for pe in day_closed if pe.outcome == "lost"),
                    "profit": pdb._money(sum((calc.D(pe.profit) for pe in day_closed), calc.D(0))),
                },
            }
        )
        paper = [(pe, e) for pe, e in pdb.paper_combos(db, prog) if pe.profit is None or pe.day >= today - timedelta(days=CLOSED_DAYS)]
        for pe, e in rows + paper:
            item = pdb._row_payload(db, pe, e, after_by_id.get(pe.id))
            item["user_id"] = prog.user_id
            item["user_name"] = nm.get(prog.user_id)
            item["progression_id"] = prog.id
            items.append((pe, e, item))
        # cassa unica (20/12/2026): anche le giocate Segni X e X PT, con l'etichetta viola; «Cassa dopo» per quelle a
        # soldi veri del mese (in coda ai conti della progressione), niente per quelle sulla carta
        after_segni = {spe.id: a for (spe, _, _), a in zip(st.segni, afters[len(st.rows):])}
        for spe, e, kind in cu.segni_rows(db, prog.user_id, None, with_paper=True):
            if spe.outcome is not None and spe.day < today - timedelta(days=CLOSED_DAYS):
                continue
            item = pdb.segni_row_payload(spe, e, kind, after_segni.get(spe.id))
            item["user_id"] = prog.user_id
            item["user_name"] = nm.get(prog.user_id)
            item["progression_id"] = prog.id
            segni_items.append((spe, e, item))

    logo_map = logos(db, [x for pe, e, _ in items for x in combo.entries_of(db, pe, e)] + [e for _, e, _ in segni_items])
    live: list[tuple[datetime, dict[str, Any]]] = []
    upcoming: list[tuple[datetime, dict[str, Any]]] = []
    closed: list[tuple[datetime, dict[str, Any]]] = []
    since = now - timedelta(days=CLOSED_DAYS)
    for pe, e, item in items:
        ko = _aware(pe.kickoff) or epoch
        item.update(logo_map.get(e.id, {}))
        item["country_name"] = e.country_name
        item["market_key"] = e.market_key
        item["watch"] = watch_payload(e)
        item["result_ft"] = e.result_ft
        item["result_ht"] = e.result_ht
        item["settled_at"] = _aware(pe.settled_at).isoformat() if pe.settled_at else None
        if combo.is_combo(pe):  # schedina: loghi, minuto e punteggio stanno su ogni gara
            item.update({"watch": None, "result_ft": None, "result_ht": None, "home_logo": None, "away_logo": None, "league_logo": None})
            by_id = {x.id: x for _, x in combo.legs(db, pe)}
            for leg in item["legs"]:
                leg.update(logo_map.get(leg["entry_id"], {}))
                leg["watch"] = watch_payload(by_id[leg["entry_id"]])
        if pe.profit is not None:
            done = _aware(pe.settled_at) or ko
            if done >= since:
                closed.append((done, item))
        elif ko > now:
            upcoming.append((ko, item))
        else:
            live.append((ko, item))
    for spe, e, item in segni_items:
        ko = _aware(spe.kickoff) or epoch
        item.update(logo_map.get(e.id, {}))
        item.update({"country_name": e.country_name, "market_key": e.market_key, "watch": watch_payload(e), "result_ft": e.result_ft, "result_ht": e.result_ht})
        if spe.outcome is not None:
            done = _aware(spe.closed_at) or ko
            if done >= since:
                closed.append((done, item))
        elif ko > now:
            upcoming.append((ko, item))
        else:
            live.append((ko, item))
    live.sort(key=lambda t: t[0])
    upcoming.sort(key=lambda t: t[0])
    closed.sort(key=lambda t: t[0], reverse=True)
    return {
        "now": now.isoformat(),
        "today": today.isoformat(),
        "has_progression": bool(progs),
        "analysts": analysts,
        "live": [i for _, i in live],
        "upcoming": [i for _, i in upcoming],
        "closed": [i for _, i in closed[:CLOSED_LIMIT]],
        "refresh_note": "Minuto e punteggio si aggiornano ogni 10 minuti circa, ogni 2 con la pagina Progressioni aperta.",
    }
