"""Letture pubbliche della V5: giocate del giorno e confronto giornaliero di tutti i motori sullo stesso metro."""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.services.audit.models_compare import load_plays, summarize
from app.services.cecchino.cecchino_bet_builder_results import roi_stats
from app.services.cecchino_v5.players_live import EXTRA_MARKETS, M1_MARKETS, PLAYER_GROUP_KEY, PLAYER_LABEL
from app.services.cecchino_v5.constants import (
    COMBO_GIOC_KEY,
    COMBO_GIOC_LABEL,
    COMBO_KEY,
    COMBO_LABEL,
    CONS_MARKETS,
    CONS_PREFIX,
    LEAGUE_LEADS,
    PLAYABLE_STATS,
    PROB_STATS,
    STAT_SPECIALISTS,
    STATUS_ADVISED,
    STATUS_CONS_SHOWN,
    STATUS_PLAYABLE,
    VALORE_KEY,
    VALORE_LABEL,
    VERSION,
)
from app.services.cecchino_v5.pipeline import plays_for_day

ROME = ZoneInfo("Europe/Rome")
# Il calcolo a freddo dura circa un minuto (Bet Builder e acquistabilita'): la pagina riceve subito l'ultima
# versione e, se ha piu' di 10 minuti, la si ricalcola in sottofondo.
CACHE_SECONDS = 600

# Nome italiano e famiglia di ogni motore del confronto (le chiavi sono quelle di app/services/audit/models_compare.py).
ENGINE_LABELS: dict[str, tuple[str, str]] = {
    "bet_builder": ("Bet Builder", "Bet Builder"),
    "v25_evidenza": ("V2.5 in evidenza", "Today"),
    "v3_evidenza": ("V3 in evidenza", "Today"),
    "v32_evidenza": ("V3.2 in evidenza (osservazione)", "Today"),
    "v25_evidenza_senza_v3": ("V2.5 in evidenza senza V3 (osservazione)", "Today"),
    "v25_indice": ("V2.5 indice ≥ 70", "Today"),
    "v3_indice": ("V3 indice ≥ 70", "Today"),
    "combo": ("Combo V2.5 + V3", "Today"),
    "kpi_segnali": ("Segnali KPI", "Segnali"),
    "segnali_si": ("Segnali SI", "Segnali"),
    "acquistabilita_v1": ("Acquistabilità V1 ≥ 70", "Segnali"),
    "v4": ("V4 shortlist", "V4"),
    **{f"v5_{s.key}": (f"V5 {s.label}", "V5") for s in STAT_SPECIALISTS},
    f"v5_{VALORE_KEY}": (f"V5 {VALORE_LABEL}", "V5"),
    **{f"v5_{lead.key}": (f"V5 {lead.label} (osservazione)", "V5") for lead in LEAGUE_LEADS},
    f"v5_{COMBO_KEY}": ("V5 Combo (quota = prodotto delle singole)", "V5"),
    f"v5_{COMBO_GIOC_KEY}": ("V5 Combo giocabili (quota = prodotto delle singole)", "V5"),
    **{f"v5_gioc_{key}": (f"V5 Giocabili {label.lower()}", "V5") for key, label in PLAYABLE_STATS.values()},
    **{f"v5_{CONS_PREFIX}{key}": (f"V5 Scheda: {label.lower()} (consigli mostrati)", "V5") for key, label, _, _ in CONS_MARKETS},
    "tutti_i_mercati": ("Tutti i mercati (riferimento)", "Riferimento"),
}
ENGINE_ORDER = list(ENGINE_LABELS)
# caricatori di app/services/audit/models_compare.py usati quando i moduli legacy sono congelati
FROZEN_COMPARE_LOADERS = {"v4", "v5"}
ADVISED_ENGINES = {f"v5_{s.key}" for s in STAT_SPECIALISTS if s.status == STATUS_ADVISED}
PLAYABLE_ENGINES = {f"v5_gioc_{key}" for key, _ in PLAYABLE_STATS.values()}
V5_ENGINES = {k for k in ENGINE_LABELS if k.startswith("v5_")}

_cache: dict[int, tuple[float, dict[str, Any]]] = {}
_refreshing: set[int] = set()
_lock = threading.Lock()


def today_rome() -> date:
    return datetime.now(timezone.utc).astimezone(ROME).date()


def _engine_meta(engine: str) -> dict[str, Any]:
    label, family = ENGINE_LABELS.get(engine, (engine, "Altro"))
    meta: dict[str, Any] = {"engine": engine, "label": label, "family": family}
    if engine in V5_ENGINES:
        if engine in ADVISED_ENGINES:
            meta["v5_status"] = "consigliata"
        elif engine in PLAYABLE_ENGINES:
            meta["v5_status"] = STATUS_PLAYABLE
        else:
            meta["v5_status"] = "osservazione"
    return meta


def _order(engine: str) -> int:
    return ENGINE_ORDER.index(engine) if engine in ENGINE_ORDER else len(ENGINE_ORDER)


def engines_compare(db: Session, *, days: int = 30) -> dict[str, Any]:
    """Totali del periodo, tabella per giorno e profitto cumulato di ogni motore (1 unita' a giocata)."""
    with _lock:
        hit = _cache.get(days)
    if hit is None:
        return _compute(db, days)
    if time.time() - hit[0] >= CACHE_SECONDS:
        _refresh_in_background(days)
    return hit[1]


def _refresh_in_background(days: int) -> None:
    with _lock:
        if days in _refreshing:
            return
        _refreshing.add(days)

    def run() -> None:
        try:
            warm(days)
        finally:
            with _lock:
                _refreshing.discard(days)

    threading.Thread(target=run, name=f"engines-compare-{days}", daemon=True).start()


def warm(days: int = 30) -> None:
    """Calcolo in una sessione di sola lettura propria (avvio dell'app e aggiornamento in sottofondo)."""
    from app.services.audit.readonly import readonly_session

    gen = readonly_session()
    db = next(gen)
    try:
        _compute(db, days)
    except Exception:  # noqa: BLE001 - resta la versione precedente
        logging.getLogger(__name__).exception("confronto motori non aggiornato (%s giorni)", days)
    finally:
        gen.close()


def _compute(db: Session, days: int) -> dict[str, Any]:
    now = time.time()
    date_to = today_rome()
    date_from = date_to - timedelta(days=days - 1)
    from app.core.legacy_freeze import legacy_modules_enabled

    # 05/12/2026: con i moduli legacy congelati il confronto carica solo V4 e V5. Bet Builder, segnali e
    # acquistabilita' erano il calcolo pesante che gonfiava la memoria del server (fino a 12 GB).
    only = None if legacy_modules_enabled() else FROZEN_COMPARE_LOADERS
    plays, errors = load_plays(db, date_from, date_to, only=only)

    totals = []
    for row in summarize(plays, "engine"):
        engine = row["group"][0]
        totals.append({**_engine_meta(engine), **{k: v for k, v in row.items() if k != "group"}})
    totals.sort(key=lambda r: _order(r["engine"]))

    by_day: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in summarize(plays, "engine_day"):
        engine, day = row["group"]
        by_day[day][engine] = {"plays": row["plays"], "won": row["won"], "profit": row["profit"], "roi_pct": row["roi_pct"]}
    day_list = sorted(by_day, reverse=True)

    engines_seen = sorted({r["engine"] for r in totals}, key=_order)
    cumulative: dict[str, list[dict[str, Any]]] = {}
    for engine in engines_seen:
        running = 0.0
        series = []
        for day in sorted(by_day):
            cell = by_day[day].get(engine)
            if cell is None:
                continue
            running += cell["profit"]
            series.append({"day": day, "profit": round(running, 2)})
        cumulative[engine] = series

    payload = {
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "days": days,
        "engines": [_engine_meta(e) for e in engines_seen],
        "totals": totals,
        "daily": [{"day": d, "engines": by_day[d]} for d in day_list],
        "cumulative": cumulative,
        "errors": errors,
        "v5_version": VERSION,
        "computed_at": datetime.now(timezone.utc).isoformat(),
    }
    with _lock:
        _cache[days] = (now, payload)
    return payload


def v5_day(db: Session, day: date) -> dict[str, Any]:
    plays = plays_for_day(db, day)
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in plays:
        key = p["specialist"]
        if key.startswith(("gioc_", "prob_")):  # casa, ospite e totale insieme, per statistica
            key = key.rsplit("_", 1)[0]
        groups[key].append(p)
    specialists = [
        {"key": s.key, "label": s.label, "status": s.status} for s in STAT_SPECIALISTS
    ] + [{"key": VALORE_KEY, "label": VALORE_LABEL, "status": "osservazione"}] + [
        {"key": lead.key, "label": lead.label, "status": "osservazione"} for lead in LEAGUE_LEADS
    ] + [{"key": COMBO_KEY, "label": COMBO_LABEL, "status": "osservazione"}] + [
        {"key": COMBO_GIOC_KEY, "label": COMBO_GIOC_LABEL, "status": "osservazione"}
    ] + [
        {"key": f"gioc_{key}", "label": f"Giocabili {label.lower()}", "status": STATUS_PLAYABLE} for key, label in PLAYABLE_STATS.values()
    ] + [
        {"key": f"prob_{PLAYABLE_STATS[stat][0]}", "label": f"Linee probabili {PLAYABLE_STATS[stat][1].lower()} (senza quota, profitto alla quota minima)", "status": "osservazione"}
        for stat in PROB_STATS
    ] + [{"key": PLAYER_GROUP_KEY, "label": PLAYER_LABEL, "status": "osservazione"}] + [
        {"key": m["group"], "label": m["label"], "status": "osservazione"} for m in M1_MARKETS.values()
    ] + [
        {"key": g, "label": m["label"], "status": "osservazione"} for g, m in EXTRA_MARKETS.items()
    ] + [
        # scheda per mercato (07/12/2026): il riepilogo conta solo i consigli mostrati, le nascoste misurano il mercato
        {"key": f"{CONS_PREFIX}{key}", "label": f"Scheda V5: {label.lower()}", "status": "consiglio"} for key, label, _, _ in CONS_MARKETS
    ]
    out = []
    for s in specialists:
        items = groups.get(s["key"], [])
        counted = [p for p in items if p["status"] == STATUS_CONS_SHOWN] if s["key"].startswith(CONS_PREFIX) else items
        settled = [(p["result"] == "vinta", p["quota"]) for p in counted if p["result"] in ("vinta", "persa")]
        out.append({**s, "plays": items, "summary": roi_stats(settled)})
    return {"day": day.isoformat(), "version": VERSION, "specialists": out}
