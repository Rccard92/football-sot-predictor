"""«Consigli del tool» sopra il pulsante di salvataggio (Word unico di Giovanni del 30/12/2026, punti 5, 6, 12 e 13).

Solo avvisi: nessuno blocca, nessuno chiede un motivo. Quello che l'analista ha visto si salva con la giocata
(advice_json) e non si ricalcola piu'.

- probabilità corretta: quante volte e' uscito davvero lo stesso segno quando il Cecchino dava una probabilita' nella
  stessa fascia di 5 punti, su tutte le gare finite del Diario PRIMA del giorno della giocata. Con meno di 200 casi n.d.
  La tabella si ricalcola una volta alla settimana, nel giro del mattino dell'archivio;
- «Modello troppo sicuro» da 75% in su, con i numeri veri delle giocate degli analisti;
- tetto del giorno, quota sotto 1,45 e partita gia' giocata da un altro analista.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystEntry, AnalystSetting
from app.services.analyst import progression as calc

logger = logging.getLogger(__name__)

TABLE_KEY = "prob_corretta"
MIN_CASES = 200
EVERY_DAYS = 7
BAND = 5
SURE_FROM = 75.0
SURE_TTL_S = 600
_sure_cache: dict[int, tuple[float, dict[str, Any]]] = {}


def band_of(prob_pct: float) -> int:
    """Fascia di 5 punti: 72,3 -> 70 (70-75). 100 sta in 95-100."""
    return min(95, max(0, int(prob_pct // BAND) * BAND))


def band_label(band: int) -> str:
    return f"{band}-{band + BAND}%"


# --- tabella settimanale --------------------------------------------------------------------------------------------


def build_table(db: Session, *, now: datetime | None = None, chunk: int = 7) -> dict[str, Any]:
    """Conta segno per segno e fascia per fascia, una settimana di gare alla volta (memoria bassa)."""
    from app.models.cecchino_today_fixture import CecchinoTodayFixture
    from app.services.analyst.storico import archive_signs

    now = now or datetime.now(timezone.utc)
    today = calc.rome_day(now)
    days = sorted(
        d for (d,) in db.execute(
            select(CecchinoTodayFixture.scan_date)
            .where(CecchinoTodayFixture.scan_date < today, CecchinoTodayFixture.eligibility_status == "eligible")
            .distinct()
        ).all()
    )
    cells: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    first = last = None
    for i in range(0, len(days), chunk):
        for day, key, _q, qc, won, _prob in archive_signs(db, days[i : i + chunk]):
            if not qc:
                continue
            c = cells[key][str(band_of(100.0 / qc))]
            c[0] += 1
            c[1] += 1 if won else 0
            first = day if first is None or day < first else first
            last = day if last is None or day > last else last
        db.expunge_all()  # solo letture: le partite lette non restano in memoria
    value = {
        "computed_at": now.isoformat(),
        "from": first.isoformat() if first else None,
        "to": last.isoformat() if last else None,
        "cells": {k: {b: v for b, v in sorted(bs.items())} for k, bs in sorted(cells.items())},
    }
    row = db.get(AnalystSetting, TABLE_KEY)
    if row is None:
        db.add(AnalystSetting(key=TABLE_KEY, value_json=value, updated_by=None))
    else:
        row.value_json = value
    db.commit()
    return value


def table(db: Session) -> dict[str, Any] | None:
    row = db.get(AnalystSetting, TABLE_KEY)
    return (row.value_json or None) if row is not None else None


def rebuild_if_due(db: Session, now: datetime | None = None) -> bool:
    """Una volta alla settimana, dal giro del mattino dell'archivio (subito se la tabella manca)."""
    now = now or datetime.now(timezone.utc)
    t = table(db)
    if t is not None:
        try:
            done = datetime.fromisoformat(str(t.get("computed_at")))
        except ValueError:
            done = None
        if done is not None and calc.rome_day(now) - calc.rome_day(done) < timedelta(days=EVERY_DAYS):
            return False
    build_table(db, now=now)
    return True


def corrected(t: dict[str, Any] | None, market_key: str, prob_pct: float | None, day: date | None = None) -> dict[str, Any] | None:
    """Probabilita' corretta del segno. day = giorno della giocata: la tabella vale solo se contiene gare finite prima."""
    if prob_pct is None:
        return None
    band = band_of(float(prob_pct))
    out: dict[str, Any] = {"tool_pct": round(float(prob_pct), 1), "band": band_label(band), "pct": None, "n": 0, "from": None, "to": None}
    if not t:
        return out
    until = t.get("to")
    if day is not None and until and str(until) >= day.isoformat():
        return out
    n, won = ((t.get("cells") or {}).get(str(market_key)) or {}).get(str(band)) or [0, 0]
    out.update({"n": int(n), "from": t.get("from"), "to": until})
    if int(n) >= MIN_CASES:
        out["pct"] = round(100.0 * int(won) / int(n), 1)
    return out


# --- «modello troppo sicuro» --------------------------------------------------------------------------------------------


def tool_prob(tool: dict[str, Any] | None) -> float | None:
    """Probabilita' del tool salvata con la giocata, in percento."""
    t = tool or {}
    raw = t.get("probability", t.get("prob_cecchino"))
    try:
        p = float(raw) if raw is not None else None
    except (TypeError, ValueError):
        return None
    return None if p is None else (p * 100 if p <= 1 else p)


def sure_stats(db: Session) -> dict[str, Any]:
    """Giocate chiuse degli analisti (fuori le registrate a posteriori) con probabilita' del tool da 75% in su."""
    key = id(db.get_bind())
    hit = _sure_cache.get(key)
    if hit and time.monotonic() - hit[0] < SURE_TTL_S:
        return hit[1]
    from app.services.analyst.live_entries import in_report

    n = won = 0
    units = 0.0
    for e in db.execute(select(AnalystEntry).where(AnalystEntry.outcome.in_(("won", "lost")))).scalars():
        p = tool_prob(e.tool_json)
        if p is None or p < SURE_FROM or not in_report(e):
            continue
        n += 1
        won += 1 if e.outcome == "won" else 0
        units += float(e.profit_units if e.profit_units is not None else (float(e.quota) - 1 if e.outcome == "won" else -1))
    out = {"n": n, "won": won, "win_pct": round(100 * won / n) if n else None, "roi_pct": round(100 * units / n) if n else None}
    _sure_cache[key] = (time.monotonic(), out)
    return out


def sure_text(st: dict[str, Any]) -> str:
    if not st.get("n"):
        return "Modello troppo sicuro: da 75% in su il tool dà probabilità più alte di quelle vere."
    roi = int(st["roi_pct"])
    sign = "−" if roi < 0 else "+"
    return (
        f"Modello troppo sicuro. Sulle giocate degli analisti con probabilità del tool dal 75% in su si è vinto il {st['win_pct']}% "
        f"({st['n']} giocate, resa {sign}{abs(roi)}%)."
    )


# --- riquadro -----------------------------------------------------------------------------------------------------------


def build(db: Session, entry: AnalystEntry, *, prob_pct: float | None, now: datetime) -> dict[str, Any]:
    """I consigli per una giocata non ancora salvata (o appena salvata): voci con tono e testo, e i numeri usati."""
    from app.services.analyst import day_limits
    from app.services.analyst import progression_db as pdb
    from app.services.analyst.segni_auto import is_segni_market

    items: list[dict[str, Any]] = []
    day = calc.rome_day(entry.kickoff, entry.match_date)
    if entry.quota is not None and calc.q2(entry.quota) < calc.STAKE_MIN_QUOTA:
        items.append({"key": "low_quota", "tone": "red", "text": "SOTTO 1,45: la puntata è quella di quota 1,45, non di più."})
    if not is_segni_market(entry.market_key):  # le Segni sono in prova: non contano nelle giocate del giorno
        count = day_limits.check(db, int(entry.user_id), day)
        if count.get("warning"):
            items.append({"key": "day_count", "tone": "yellow", "text": count["warning"]})
    for other in pdb.shared_plays(db, int(entry.user_id), entry):
        items.append({"key": "shared", "tone": "yellow", "text": other["text"]})
    if prob_pct is not None and prob_pct >= SURE_FROM:
        items.append({"key": "too_sure", "tone": "yellow", "text": sure_text(sure_stats(db))})
    fair = corrected(table(db), entry.market_key, prob_pct, day)
    return {"at": now.isoformat(), "items": items, "probability": fair}


def for_leg(db: Session, e: AnalystEntry, now: datetime) -> dict[str, Any] | None:
    """Consigli per la gamba di una doppia (02/01/2027), dalla giocata gia' salvata. Fuori la quota sotto 1,45 e il conto
    del giorno: in una doppia la puntata segue la quota totale e vale una giocata sola. Non blocca mai il salvataggio."""
    try:
        saved = ((e.advice_json or {}).get("probability") or {}).get("tool_pct")
        with db.no_autoflush:
            out = build(db, e, prob_pct=saved if saved is not None else tool_prob(e.tool_json), now=now)
    except Exception:  # noqa: BLE001
        logger.warning("consigli della doppia non calcolati", exc_info=True)
        return None
    return {**out, "items": [x for x in out["items"] if x["key"] not in ("low_quota", "day_count")]}


def add_corrected(bands: list[dict[str, Any]], entries: list[AnalystEntry], t: dict[str, Any] | None) -> None:
    """Colonna «probabilità corretta» delle fasce del Report: media sulle giocate chiuse della fascia. Vale il numero
    salvato con la giocata; per quelle di prima si usa la tabella di adesso, solo se finisce prima della giocata."""
    for b in bands:
        vals = []
        if b.get("low") is not None:
            for e in entries:
                p = tool_prob(e.tool_json)
                if p is None or not (b["low"] <= p < b["high"]) or e.outcome not in ("won", "lost"):
                    continue
                saved = ((getattr(e, "advice_json", None) or {}).get("probability") or {}).get("pct")
                if saved is None:
                    saved = (corrected(t, e.market_key, p) or {}).get("pct")
                if saved is not None:
                    vals.append(float(saved))
        b["corrected_pct"] = round(sum(vals) / len(vals), 1) if vals else None
        b["corrected_n"] = len(vals)
