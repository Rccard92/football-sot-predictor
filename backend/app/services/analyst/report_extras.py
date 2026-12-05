"""Calcoli del Report del Diario chiesti da Giovanni il 03/12/2026 (prompt 13-21). Tutto si calcola in lettura:
le giocate salvate non cambiano mai.

- copertura (prompt 19, regola corretta dal CF il 05/12/2026 sera, prompt E): giocata su un segno piu' largo nella
  stessa direzione, fuori SOLO per la quota minima, quando il segno stretto della stessa gara aveva book >= quota
  Cecchino (niente x1,15) nella stessa lettura (la seconda a 75' se la giocata e' stata salvata dopo, altrimenti
  quella del mattino). Coppie (stretto -> largo): Under 2,5 -> Under 3,5; Over 2,5 -> Over 1,5; 1 -> 1X; 2 -> X2;
  Over PT 1,5 -> Over PT 0,5; Under PT 0,5 -> Under PT 1,5; X -> 1X o X2; Under 1,5 -> Under 2,5. R1, Under in
  squilibrio, segni da evitare, anomalia e R2 sul segno largo sono divieti veri: mai copertura. La checklist
  incompleta e' solo un avviso;
- soglia consigliata (prompt 21): giocate dell'analista oltre la soglia del giorno o nello stesso orario (entro 15
  minuti): solo una riga informativa, la giocata resta dentro o fuori regola come prima;
- storico delle tre domande di "Prima di salvare" (prompt 15), conto delle eccezioni (prompt 16), fasce della
  probabilita' del tool (prompt 18).
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_extra import AnalystOddsRead
from app.models.analyst_journal import ENTRY_LOST, ENTRY_WON, AnalystEntry
from app.models.cecchino_today_fixture import CecchinoTodayFixture

# segno piu' largo -> segni stretti della stessa direzione
COVER_FROM: dict[str, tuple[str, ...]] = {
    "UNDER_3_5": ("UNDER_2_5",),
    "UNDER_2_5": ("UNDER_1_5",),
    "OVER_1_5": ("OVER_2_5",),
    "OVER_PT_0_5": ("OVER_PT_1_5",),
    "UNDER_PT_1_5": ("UNDER_PT_0_5",),
    "ONE_X": ("HOME", "DRAW"),
    "X_TWO": ("AWAY", "DRAW"),
}
# il segno largo e' copertura solo se e' fuori per la quota minima e per nient'altro (05/12/2026 sera, prompt E)
COVER_ONLY = frozenset({"sotto_minimo"})
SAME_SLOT = timedelta(minutes=15)
# 05/12/2026 (correttivi del 04/12, prompt 6): anche "sotto 60" e la riga "n.d.", la somma torna alle giocate chiuse
PROB_BANDS = ((0, 60), (60, 65), (65, 70), (70, 75), (75, 80), (80, 101))
FASCIA_CODES = {"sotto_minimo", "sopra_massimo"}


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _num(v: Any) -> float | None:
    try:
        out = float(v)
    except (TypeError, ValueError):
        return None
    return out if out > 1 else None


def coverage_ids(
    db: Session,
    entries: list[AnalystEntry],
    codes: dict[int, set[str]] | None = None,
    rules: dict[str, Any] | None = None,
) -> set[int]:
    """Giocate fuori regola che sono una copertura (la lista va gia' filtrata sulle eccezioni).

    Dal 05/12/2026 sera (prompt E, regola corretta dal CF): e' copertura quando l'unico motivo per cui la giocata
    e' fuori regola e' la quota MINIMA del segno largo e il segno stretto della stessa gara aveva book >= quota
    Cecchino nella stessa lettura (niente x1,15, nessun'altra regola sul segno stretto). Le altre restano eccezioni
    con il loro codice. rules non serve piu' (resta per chi la passa)."""
    from app.services.analyst.rules import QUOTA_CODES

    def only_quota(e: AnalystEntry) -> bool:
        if codes is None:
            return True
        mine = codes.get(int(e.id), set()) & set(QUOTA_CODES)
        return mine == COVER_ONLY

    candidates = [e for e in entries if e.market_key in COVER_FROM and e.today_fixture_id and only_quota(e)]
    if not candidates:
        return set()
    ids = {int(e.today_fixture_id) for e in candidates}
    fixtures = {int(f.id): f for f in db.execute(select(CecchinoTodayFixture).where(CecchinoTodayFixture.id.in_(ids))).scalars()}
    reads = {
        int(r.today_fixture_id): r
        for r in db.execute(
            select(AnalystOddsRead).where(AnalystOddsRead.today_fixture_id.in_(ids), AnalystOddsRead.kind == "t75", AnalystOddsRead.status == "ok")
        ).scalars()
    }
    out: set[int] = set()
    for e in candidates:
        fx = fixtures.get(int(e.today_fixture_id))
        if fx is None:
            continue
        kpi = {str(r["market_key"]): r for r in ((fx.kpi_panel_json or {}).get("rows") or []) if isinstance(r, dict) and r.get("market_key")}
        read = reads.get(int(e.today_fixture_id))
        later = (read.markets_json or {}) if read is not None and _aware(read.read_at) and _aware(e.created_at) and _aware(read.read_at) <= _aware(e.created_at) else {}
        if narrow_cover(e.market_key, kpi, later) is not None:
            out.add(int(e.id))
    return out


def narrow_cover(market_key: str, kpi: dict[str, dict[str, Any]], later: dict[str, Any]) -> dict[str, Any] | None:
    """Il segno stretto che copre il segno largo: book >= quota Cecchino nella STESSA lettura (later = seconda lettura
    se la giocata e' venuta dopo, altrimenti {} = quote del mattino). None se nessuno."""
    for narrow in COVER_FROM.get(market_key, ()):
        row = kpi.get(narrow) or {}
        book = _num(later.get(narrow)) if later else _num(row.get("quota_book"))
        qc = _num(row.get("quota_cecchino"))
        if book and qc and book >= qc:
            return {"key": narrow, "quota": book, "quota_cecchino": qc}
    return None


def narrow_inside(rules: dict[str, Any] | None, market_key: str, kpi: dict[str, dict[str, Any]], later: dict[str, Any], match_type: str | None) -> bool:
    """Compatibilita': dal 05/12/2026 sera conta solo book >= quota Cecchino del segno stretto (rules e tipo ignorati)."""
    return narrow_cover(market_key, kpi, later) is not None


def _it(v: float) -> str:
    return f"{v:.2f}".replace(".", ",")


def sign_coverage(signs: list[dict[str, Any]]) -> None:
    """Sulla scheda (prompt E): sul segno largo fuori SOLO per la quota minima scrive «copertura possibile: Under 2,5 a
    1,95 ≥ Cecchino 1,93» quando il segno stretto, nella stessa lettura, ha book >= quota Cecchino."""
    by_key = {s["key"]: s for s in signs}
    for s in signs:
        if s["key"] not in COVER_FROM or {r.get("code") for r in s.get("reasons") or []} != set(COVER_ONLY):
            continue
        for narrow in COVER_FROM[s["key"]]:
            n = by_key.get(narrow)
            if not n or not n.get("q") or not n.get("quota_cecchino") or n.get("q_source") != s.get("q_source"):
                continue
            if float(n["q"]) >= float(n["quota_cecchino"]):
                label = str(n.get("label") or narrow).replace(".", ",")
                s["coverage"] = {
                    "key": narrow,
                    "label": label,
                    "quota": n["q"],
                    "quota_cecchino": n["quota_cecchino"],
                    "text": f"copertura possibile: {label} a {_it(float(n['q']))} ≥ Cecchino {_it(float(n['quota_cecchino']))}",
                }
                break


# prompt J del 05/12/2026 sera: gol attesi stimati dalle probabilita' Under/Over del Cecchino (Poisson)
UNDER_LINES = {"UNDER_0_5": 0, "UNDER_1_5": 1, "UNDER_2_5": 2, "UNDER_3_5": 3}
OVER_LINES = {"OVER_0_5": 0, "OVER_1_5": 1, "OVER_2_5": 2, "OVER_3_5": 3}
XG_ESTIMATED = "stimati dalle probabilità"
XG_MISSING = "n.d. — Cecchino non li fornisce per questo campionato"


def _poisson_cdf(lam: float, k: int) -> float:
    term = total = math.exp(-lam)
    for i in range(1, k + 1):
        term *= lam / i
        total += term
    return total


def expected_goals_from_probs(probs: dict[str, float | None]) -> float | None:
    """Gol attesi (totale) dalle probabilita' del Cecchino: il lambda di Poisson che meglio rifa' P(gol <= k) delle
    linee Under (l'Over vale 1 - Under della stessa linea). None con meno di due linee: non si stima da una sola."""
    points: dict[int, float] = {}
    for key, k in UNDER_LINES.items():
        p = probs.get(key)
        if p is not None and 0 < float(p) < 1:
            points[k] = float(p)
    for key, k in OVER_LINES.items():
        p = probs.get(key)
        if k not in points and p is not None and 0 < float(p) < 1:
            points[k] = 1 - float(p)
    if len(points) < 2:
        return None
    best, best_err = None, float("inf")
    for step in range(10, 801):  # lambda da 0,10 a 8,00 gol
        lam = step / 100
        err = sum((_poisson_cdf(lam, k) - p) ** 2 for k, p in points.items())
        if err < best_err:
            best, best_err = lam, err
    return round(best, 2) if best is not None else None


def advice_beyond(entries: list[AnalystEntry], *, day_limit: int, slot_limit: int) -> set[int]:
    """Giocate oltre la soglia consigliata: oltre la N-esima del giorno, o oltre la N-esima entro 15 minuti di via."""
    by_day: dict[tuple[int, Any], list[AnalystEntry]] = defaultdict(list)
    for e in entries:
        by_day[(int(e.user_id), e.match_date)].append(e)
    out: set[int] = set()
    for plays in by_day.values():
        plays.sort(key=lambda x: (_aware(x.created_at) or datetime.min.replace(tzinfo=timezone.utc), int(x.id)))
        for i, e in enumerate(plays):
            if i + 1 > day_limit:
                out.add(int(e.id))
                continue
            ko = _aware(e.kickoff)
            if ko is None:
                continue
            same = [p for p in plays[: i + 1] if _aware(p.kickoff) and abs(_aware(p.kickoff) - ko) <= SAME_SLOT]
            if len(same) > slot_limit:
                out.add(int(e.id))
    return out


def advice_counts(db: Session, user_id: int, match_date: Any, kickoff: datetime | None) -> tuple[int, int]:
    """(giocate dell'analista nel giorno della gara, giocate entro 15 minuti dal via) gia' salvate."""
    plays = db.execute(select(AnalystEntry.kickoff).where(AnalystEntry.user_id == user_id, AnalystEntry.match_date == match_date)).all()
    ko = _aware(kickoff)
    same = sum(1 for (k,) in plays if ko and _aware(k) and abs(_aware(k) - ko) <= SAME_SLOT)
    return len(plays), same


def _summary(plays: list[AnalystEntry]) -> dict[str, Any]:
    settled = [e for e in plays if e.outcome in (ENTRY_WON, ENTRY_LOST)]
    units = round(sum(float(e.profit_units or 0) for e in settled), 2)
    return {
        "entries": len(plays),
        "settled": len(settled),
        "won": sum(1 for e in settled if e.outcome == ENTRY_WON),
        "lost": sum(1 for e in settled if e.outcome == ENTRY_LOST),
        "units": units,
        "roi_pct": round(100 * units / len(settled), 1) if settled else None,
        "win_pct": round(100 * sum(1 for e in settled if e.outcome == ENTRY_WON) / len(settled), 1) if settled else None,
    }


def answer_stats(entries: list[AnalystEntry]) -> dict[str, dict[str, Any]]:
    """Per ogni domanda e risposta (es. assenze = si): giocate chiuse, vinte, unita', resa."""
    by: dict[tuple[str, str], list[AnalystEntry]] = defaultdict(list)
    for e in entries:
        for key, value in (getattr(e, "answers_json", None) or {}).items():
            by[(str(key), str(value))].append(e)
    return {f"{k}:{v}": _summary(plays) for (k, v), plays in by.items()}


def exception_summary(entries: list[AnalystEntry]) -> dict[str, Any]:
    return _summary(entries)


def prob_bands(entries: list[AnalystEntry]) -> list[dict[str, Any]]:
    """Resa reale per fascia della probabilita' del tool: sotto 60, 60-65, ..., oltre 80 e n.d. (senza probabilita')."""

    def prob_of(e: AnalystEntry) -> float | None:
        tool = e.tool_json or {}
        prob = tool.get("probability", tool.get("prob_cecchino"))
        try:
            p = float(prob) if prob is not None else None
        except (TypeError, ValueError):
            return None
        return None if p is None else (p * 100 if p <= 1 else p)

    probs = [(e, prob_of(e)) for e in entries]
    rows = []
    for low, high in PROB_BANDS:
        plays = [e for e, p in probs if p is not None and low <= p < high]
        band = "sotto 60" if low == 0 else "oltre 80" if high > 100 else f"{low}-{high}"
        rows.append({"band": band, "low": low, "high": high, **_summary(plays)})
    rows.append({"band": "n.d.", "low": None, "high": None, **_summary([e for e, p in probs if p is None])})
    return rows
