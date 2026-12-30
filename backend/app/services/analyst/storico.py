"""Scarto, storico e report per mercato e fascia di quota (ritocchi del Diario del 17/12/2026, versione 2 del 18/12).

Ritocco 1 · nella scheda la colonna «valore» diventa «scarto» = quota Bet365 / quota Cecchino - 1 (lo stesso numero
di prima, signs.sign_state). Accanto, lo «storico»: la resa avuta in passato dallo STESSO segno con uno scarto della
STESSA fascia, su tutto l'archivio della tabella del Diario (tutte le gare e tutti i segni, giocati o no), alla quota
del mattino e con l'esito finale. Sotto 100 gare «pochi dati»; verde solo se tutto l'intervallo al 95% della resa
sta sopra zero (risposta di Giovanni del 18/12: con circa 95 caselle, qualche positiva per caso e' attesa).
Lo scarto non ha mai il verde.

Ritocco 2 · Tabella A (giocate degli analisti) e Tabella B (tutta la tabella del Diario, il mercato) per gruppo di
segni e fascia di quota: giocate, vinte, vinte attese dalla chiusura senza margine, resa a puntata fissa, CLV medio,
intervallo al 95% della resa, «campione piccolo» sotto 50. Le due tabelle non si mescolano mai.

Ritocco 3 · «Dati da verificare»: campionato senza riga nella tabella dei formati, seconda lettura delle quote
mancante, penalita' in classifica. Solo un avviso e una conferma con un clic: nessuna giocata si blocca.

L'archivio (analyst_sign_daily) si ricostruisce la notte; la chiusura di tutte le gare del Diario si legge dal 18/12
(odds_reads.run_close_read): CLV e vinte attese della Tabella B partono da quel giorno.
"""

from __future__ import annotations

import logging
import math
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable, Iterator
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.constants import FINISHED_STATUSES
from app.models.analyst_extra import AnalystOddsRead
from app.models.analyst_sign_daily import AnalystSignDaily
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.services.analyst.formats import format_of
from app.services.analyst.novig import novig_prob

logger = logging.getLogger(__name__)

_ROME = ZoneInfo("Europe/Rome")
VERSION = "ritocchi 17/12 v2"
MIN_GAMES = 100  # sotto: «pochi dati»
SMALL_SAMPLE = 50  # sotto: «campione piccolo»
Z95 = 1.96
CLOSE_KIND = "close"  # chiusura di tutte le gare del Diario (60 minuti prima del via, Bet365)

SCARTO_BANDS: tuple[tuple[str, str], ...] = (
    ("lt0", "sotto 0%"),
    ("0_5", "da 0% a 5%"),
    ("5_10", "da 5% a 10%"),
    ("10_15", "da 10% a 15%"),
    ("15p", "15% e oltre"),
)
SCARTO_ND = "nd"  # segno senza quota Cecchino: entra nella Tabella B, non nello storico
QUOTA_BANDS: tuple[tuple[str, str], ...] = (
    ("lt145", "sotto 1,45"),
    ("145_159", "1,45-1,59"),
    ("160_199", "1,60-1,99"),
    ("200p", "2,00 e oltre"),
)
GROUPS: tuple[tuple[str, str], ...] = (
    ("secchi", "1 e 2 secchi"),
    ("x", "X"),
    ("doppie", "Doppie chance"),
    ("under", "Under"),
    ("over", "Over"),
    ("pt", "Primo tempo"),
    ("altri", "Altri"),
)
SCARTO_LABEL = dict(SCARTO_BANDS)
QUOTA_LABEL = dict(QUOTA_BANDS)
GROUP_LABEL = dict(GROUPS)

REASON_NO_FORMAT = "campionato senza riga nella tabella dei formati"
REASON_SECOND_READ = "seconda lettura delle quote mancante"
REASON_PENALTY = "penalità in classifica: controlla"
# dal 19/12/2026, dopo il controllo della tabella da parte del CF
REASON_ROW_TO_CHECK = "riga della tabella dei formati ancora da controllare"


# --- fasce e gruppi (puri) ------------------------------------------------------------------------------------------


def scarto_band(value: float | None) -> str:
    """Fascia dello scarto (quota Bet365 / quota Cecchino - 1). Un estremo va nella fascia sopra (5% -> «da 5% a 10%»)."""
    if value is None:
        return SCARTO_ND
    v = float(value)
    if v < 0:
        return "lt0"
    if v < 0.05:
        return "0_5"
    if v < 0.10:
        return "5_10"
    if v < 0.15:
        return "10_15"
    return "15p"


def quota_band(quota: float | None) -> str | None:
    if quota is None:
        return None
    q = round(float(quota), 2)
    if q < 1.45:
        return "lt145"
    if q < 1.60:
        return "145_159"
    if q < 2.00:
        return "160_199"
    return "200p"


def market_group(key: str | None) -> str:
    k = str(key or "")
    if "_PT" in k:
        return "pt"
    if k in ("HOME", "AWAY"):
        return "secchi"
    if k == "DRAW":
        return "x"
    if k in ("ONE_X", "X_TWO", "ONE_TWO"):
        return "doppie"
    if k.startswith("UNDER"):
        return "under"
    if k.startswith("OVER"):
        return "over"
    return "altri"


# --- somme e intervallo al 95% (puri) -------------------------------------------------------------------------------


@dataclass
class Acc:
    n: int = 0
    won: int = 0
    profit_sum: float = 0.0
    profit_sq: float = 0.0
    clv_n: int = 0
    clv_sum: float = 0.0
    exp_sum: float = 0.0
    exp_won: int = 0

    def add(self, won: bool, profit: float, *, clv: float | None = None, prob: float | None = None) -> None:
        self.n += 1
        self.won += 1 if won else 0
        self.profit_sum += profit
        self.profit_sq += profit * profit
        if clv is not None:
            self.clv_n += 1
            self.clv_sum += clv
        if prob is not None:
            self.exp_sum += prob
            self.exp_won += 1 if won else 0

    def merge(self, o: Any) -> None:
        for f in ("n", "won", "profit_sum", "profit_sq", "clv_n", "clv_sum", "exp_sum", "exp_won"):
            setattr(self, f, getattr(self, f) + (getattr(o, f) or 0))


def interval(n: int, profit_sum: float, profit_sq: float) -> tuple[float | None, float | None, float | None]:
    """(resa media, basso, alto) dell'intervallo al 95% della resa a puntata fissa (media +- 1,96 x dev. st. / radice n)."""
    if n <= 0:
        return None, None, None
    mean = profit_sum / n
    if n < 2:
        return mean, None, None
    var = max(0.0, (profit_sq - n * mean * mean) / (n - 1))
    half = Z95 * math.sqrt(var) / math.sqrt(n)
    return mean, mean - half, mean + half


def summary(a: Acc) -> dict[str, Any]:
    roi, low, high = interval(a.n, a.profit_sum, a.profit_sq)
    return {
        "n": a.n,
        "won": a.won,
        "roi": _r(roi),
        "ci_low": _r(low),
        "ci_high": _r(high),
        "clv": _r(a.clv_sum / a.clv_n) if a.clv_n else None,
        "clv_n": a.clv_n,
        "expected": round(a.exp_sum, 2) if a.clv_n or a.exp_sum else None,
        "exp_won": a.exp_won,
        "small": a.n < SMALL_SAMPLE,
    }


def storico_cell(n: int, profit_sum: float, profit_sq: float) -> dict[str, Any]:
    """Una casella dello storico: resa, gare, intervallo; «pochi dati» sotto 100; verde solo con l'intervallo sopra 0."""
    roi, low, high = interval(n, profit_sum, profit_sq)
    few = n < MIN_GAMES
    return {
        "n": int(n),
        "roi": _r(roi),
        "ci_low": _r(low),
        "ci_high": _r(high),
        "few": few,
        "green": bool(not few and low is not None and low > 0),
    }


def _r(v: float | None) -> float | None:
    return None if v is None else round(float(v), 4)


# --- dati da verificare (puro) --------------------------------------------------------------------------------------


def data_check(row: dict[str, Any] | None, country: str | None = None, league: str | None = None) -> dict[str, Any]:
    """Motivi del riquadro giallo «Dati da verificare» (versione 2 del 18/12). La riga della tabella dei formati
    «ancora da controllare» c'e' dal 19/12: il CF ha controllato la tabella e ne restano 9 (risposta 6 del 18/12 sera)."""
    row = row or {}
    c = country if country is not None else row.get("country")
    lg = league if league is not None else row.get("league")
    reasons: list[str] = []
    fmt = format_of(c, lg)
    if fmt is None:
        reasons.append(REASON_NO_FORMAT)
    elif not fmt.verificato:
        reasons.append(REASON_ROW_TO_CHECK)
    yellow = (row.get("reliability") or {}).get("yellow") or []
    if any(str(y).startswith("2ª lettura mancante") for y in yellow):
        reasons.append(REASON_SECOND_READ)
    if row.get("penalties"):
        reasons.append(REASON_PENALTY)
    return {"flag": bool(reasons), "reasons": reasons}


# --- archivio della tabella del Diario ------------------------------------------------------------------------------


def _rome_today() -> date:
    return datetime.now(_ROME).date()


def _profit(won: bool, quota: float) -> float:
    return float(quota) - 1.0 if won else -1.0


def _diario_fixture(f: Any) -> bool:
    from app.services.analyst.leagues import league_admitted
    from app.services.reserve_teams import reserve_in

    return league_admitted(f.country_name, f.league_name) and not reserve_in(f.home_team_name, f.away_team_name)


def archive_signs(db: Session, days: Iterable[date]) -> Iterator[tuple[date, str, float, float | None, bool, float | None]]:
    """(giorno, segno, quota del mattino, quota Cecchino, vinto, probabilita' di chiusura senza margine) di tutti i
    segni delle gare finite del Diario in quei giorni. Una partita spostata conta una volta (riga del giorno piu' recente)."""
    from app.services.cecchino_data_lab.run_v2.settlement import evaluate_market_outcome_v2

    days = sorted(set(days))
    if not days:
        return
    base = (
        CecchinoTodayFixture.eligibility_status == "eligible",
        CecchinoTodayFixture.local_fixture_id.is_not(None),
    )
    rows = db.execute(
        select(CecchinoTodayFixture).where(*base, CecchinoTodayFixture.scan_date.in_(days)).order_by(CecchinoTodayFixture.id)
    ).scalars()
    batch: list[CecchinoTodayFixture] = []

    def flush(fixtures: list[CecchinoTodayFixture]) -> Iterator[tuple[date, str, float, float | None, bool, float | None]]:
        pids = {int(f.provider_fixture_id) for f in fixtures}
        latest = dict(
            db.execute(
                select(CecchinoTodayFixture.provider_fixture_id, func.max(CecchinoTodayFixture.scan_date))
                .where(*base, CecchinoTodayFixture.provider_fixture_id.in_(pids))
                .group_by(CecchinoTodayFixture.provider_fixture_id)
            ).all()
        )
        closes = {
            int(r.today_fixture_id): (r.markets_json or {})
            for r in db.execute(
                select(AnalystOddsRead).where(
                    AnalystOddsRead.today_fixture_id.in_([int(f.id) for f in fixtures]),
                    AnalystOddsRead.kind == CLOSE_KIND,
                    AnalystOddsRead.status == "ok",
                )
            ).scalars()
        }
        for f in fixtures:
            if latest.get(f.provider_fixture_id) != f.scan_date or not _diario_fixture(f):
                continue
            if (f.fixture_status or "").upper() not in FINISHED_STATUSES:
                continue
            home = f.score_fulltime_home if f.score_fulltime_home is not None else f.goals_home
            away = f.score_fulltime_away if f.score_fulltime_away is not None else f.goals_away
            if home is None or away is None:
                continue
            result = {"fulltime": {"home": home, "away": away}, "halftime": {"home": f.score_halftime_home, "away": f.score_halftime_away}}
            close = closes.get(int(f.id))
            for kr in ((f.kpi_panel_json or {}).get("rows") or []):
                if not isinstance(kr, dict) or not kr.get("market_key"):
                    continue
                try:
                    q = float(kr.get("quota_book") or 0)
                    qc = float(kr.get("quota_cecchino") or 0) or None
                except (TypeError, ValueError):
                    continue
                if q <= 1.0:
                    continue
                key = str(kr["market_key"])
                won = evaluate_market_outcome_v2(key, result).get("won")
                if won is None:
                    continue
                prob = novig_prob(close, key) if close else None
                yield f.scan_date, key, q, (qc if qc and qc > 1.0 else None), bool(won), prob

    for f in rows:
        batch.append(f)
        if len(batch) >= 300:
            yield from flush(batch)
            batch = []
    if batch:
        yield from flush(batch)


def accumulate(signs: Iterable[tuple[date, str, float, float | None, bool, float | None]]) -> dict[tuple[date, str, str, str], Acc]:
    cells: dict[tuple[date, str, str, str], Acc] = defaultdict(Acc)
    for day, key, q, qc, won, prob in signs:
        qb = quota_band(q)
        if qb is None:
            continue
        sb = scarto_band(round(q / qc - 1, 4) if qc else None)
        clv = round(q * prob - 1.0, 4) if prob else None
        cells[(day, key, sb, qb)].add(won, _profit(won, q), clv=clv, prob=prob)
    return cells


def days_to_build(db: Session, today: date, recent: int = 14) -> list[date]:
    """Giorni da ricostruire: quelli che non sono ancora nell'archivio e gli ultimi `recent` (esiti e chiusure tardivi)."""
    have = {d for (d,) in db.execute(select(AnalystSignDaily.day).distinct()).all()}
    all_days = {
        d
        for (d,) in db.execute(
            select(CecchinoTodayFixture.scan_date).where(CecchinoTodayFixture.scan_date < today, CecchinoTodayFixture.eligibility_status == "eligible").distinct()
        ).all()
    }
    return sorted(d for d in all_days if d not in have or d >= today - timedelta(days=recent))


def build_archive(db: Session, *, now: datetime | None = None, days: list[date] | None = None, chunk: int = 7) -> dict[str, Any]:
    """Ricostruisce l'archivio dei giorni scelti, una settimana alla volta (memoria bassa). Le righe del giorno si
    aggiornano sul posto: una casella sparita resta con zero segni (nessuna riga si cancella)."""
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(_ROME).date()
    days = days if days is not None else days_to_build(db, today)
    out = {"days": len(days), "signs": 0, "cells": 0}
    for i in range(0, len(days), chunk):
        part = days[i : i + chunk]
        cells = accumulate(archive_signs(db, part))
        existing = {
            (r.day, r.market_key, r.scarto_band, r.quota_band): r
            for r in db.execute(select(AnalystSignDaily).where(AnalystSignDaily.day.in_(part))).scalars()
        }
        for key, acc in cells.items():
            row = existing.pop(key, None)
            if row is None:
                row = AnalystSignDaily(day=key[0], market_key=key[1], scarto_band=key[2], quota_band=key[3])
                db.add(row)
            for f in ("n", "won", "profit_sum", "profit_sq", "clv_n", "clv_sum", "exp_sum", "exp_won"):
                setattr(row, f, getattr(acc, f))
            row.computed_at = now
            out["signs"] += acc.n
            out["cells"] += 1
        for row in existing.values():
            for f in ("n", "won", "profit_sum", "profit_sq", "clv_n", "clv_sum", "exp_sum", "exp_won"):
                setattr(row, f, 0)
            row.computed_at = now
        db.commit()
    clear_cache()
    return out


# --- storico della scheda -------------------------------------------------------------------------------------------

_cache: dict[str, tuple[float, Any]] = {}
CACHE_SECONDS = 600


def clear_cache() -> None:
    _cache.clear()


def storico_map(db: Session) -> dict[str, Any]:
    """{"cells": {(segno, fascia): casella}, "computed_at": ...} su tutto l'archivio (10 minuti in memoria)."""
    hit = _cache.get("map")
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    rows = db.execute(
        select(
            AnalystSignDaily.market_key,
            AnalystSignDaily.scarto_band,
            func.sum(AnalystSignDaily.n),
            func.sum(AnalystSignDaily.profit_sum),
            func.sum(AnalystSignDaily.profit_sq),
        )
        .where(AnalystSignDaily.scarto_band != SCARTO_ND)
        .group_by(AnalystSignDaily.market_key, AnalystSignDaily.scarto_band)
    ).all()
    at = db.execute(select(func.max(AnalystSignDaily.computed_at))).scalar()
    value = {
        "cells": {(str(k), str(b)): storico_cell(int(n or 0), float(s or 0), float(q or 0)) for k, b, n, s, q in rows},
        "computed_at": at.isoformat() if at else None,
    }
    _cache["map"] = (time.monotonic(), value)
    return value


def storico_for(smap: dict[str, Any], key: str, value: float | None) -> dict[str, Any] | None:
    if value is None:
        return None
    band = scarto_band(value)
    cell = (smap.get("cells") or {}).get((key, band)) or storico_cell(0, 0.0, 0.0)
    return {**cell, "band": band, "band_label": SCARTO_LABEL[band], "computed_at": smap.get("computed_at")}


def attach_storico(evaluation: dict[str, Any] | None, smap: dict[str, Any]) -> dict[str, Any] | None:
    """Scarto, fascia e storico su ogni segno della valutazione (il campo «value» resta per compatibilita')."""
    if not evaluation:
        return evaluation
    for s in evaluation.get("signs") or []:
        value = s.get("value")
        s["scarto"] = value
        s["scarto_band"] = scarto_band(value) if value is not None else None
        s["storico"] = storico_for(smap, str(s.get("key")), value)
    return evaluation


def storico_to_save(smap: dict[str, Any], sign: dict[str, Any] | None) -> dict[str, Any] | None:
    """Lo storico mostrato nella scheda per il segno giocato, da salvare con la giocata (mai ricalcolato dopo)."""
    if not sign or sign.get("value") is None:
        return None
    st = storico_for(smap, str(sign.get("key")), sign.get("value"))
    return {"scarto": sign.get("value"), **(st or {}), "version": VERSION}


# --- Tabella A e Tabella B ------------------------------------------------------------------------------------------


def _rows(cells: dict[tuple[str, str], Acc]) -> list[dict[str, Any]]:
    order_g = {g: i for i, (g, _) in enumerate(GROUPS)}
    order_q = {b: i for i, (b, _) in enumerate(QUOTA_BANDS)}
    out = []
    for (g, b), acc in sorted(cells.items(), key=lambda kv: (order_g.get(kv[0][0], 99), order_q.get(kv[0][1], 99))):
        if acc.n <= 0:
            continue
        out.append({"group": g, "group_label": GROUP_LABEL.get(g, g), "band": b, "band_label": QUOTA_LABEL.get(b, b), **summary(acc)})
    return out


def table_a(entries: Iterable[Any]) -> dict[str, Any]:
    """Giocate degli analisti chiuse (vinte o perse; le nulle e quelle aperte restano fuori, come nel termometro),
    per gruppo di segni e fascia della quota presa. Resa a 1 unita', CLV e vinte attese dalla chiusura senza margine."""
    cells: dict[tuple[str, str], Acc] = defaultdict(Acc)
    for e in entries:
        if e.outcome not in ("won", "lost"):
            continue
        qb = quota_band(e.quota)
        if qb is None:
            continue
        won = e.outcome == "won"
        profit = float(e.profit_units) if e.profit_units is not None else _profit(won, float(e.quota))
        cp = getattr(e, "closing_prob", None)
        cells[(market_group(e.market_key), qb)].add(won, profit, clv=float(e.clv) if e.clv is not None else None, prob=float(cp) if cp is not None else None)
    rows = _rows(cells)
    return {"rows": rows, "total": sum(r["n"] for r in rows)}


def table_b(db: Session, date_from: date | None = None, date_to: date | None = None) -> dict[str, Any]:
    """Tutta la tabella del Diario (il mercato): tutti i segni di tutte le gare finite, alla quota del mattino.
    CLV e vinte attese solo da quando si legge la chiusura di tutte le gare («CLV dal ...»)."""
    q = select(
        AnalystSignDaily.market_key,
        AnalystSignDaily.quota_band,
        func.sum(AnalystSignDaily.n),
        func.sum(AnalystSignDaily.won),
        func.sum(AnalystSignDaily.profit_sum),
        func.sum(AnalystSignDaily.profit_sq),
        func.sum(AnalystSignDaily.clv_n),
        func.sum(AnalystSignDaily.clv_sum),
        func.sum(AnalystSignDaily.exp_sum),
        func.sum(AnalystSignDaily.exp_won),
    ).group_by(AnalystSignDaily.market_key, AnalystSignDaily.quota_band)
    first = select(func.min(AnalystSignDaily.day)).where(AnalystSignDaily.clv_n > 0)
    span = select(func.min(AnalystSignDaily.day), func.max(AnalystSignDaily.day)).where(AnalystSignDaily.n > 0)
    if date_from:
        q, first, span = q.where(AnalystSignDaily.day >= date_from), first.where(AnalystSignDaily.day >= date_from), span.where(AnalystSignDaily.day >= date_from)
    if date_to:
        q, first, span = q.where(AnalystSignDaily.day <= date_to), first.where(AnalystSignDaily.day <= date_to), span.where(AnalystSignDaily.day <= date_to)
    cells: dict[tuple[str, str], Acc] = defaultdict(Acc)
    for key, qb, n, won, ps, pq, cn, cs, es, ew in db.execute(q).all():
        cells[(market_group(key), str(qb))].merge(
            Acc(int(n or 0), int(won or 0), float(ps or 0), float(pq or 0), int(cn or 0), float(cs or 0), float(es or 0), int(ew or 0))
        )
    clv_from = db.execute(first).scalar()
    lo, hi = db.execute(span).one()
    at = db.execute(select(func.max(AnalystSignDaily.computed_at))).scalar()
    rows = _rows(cells)
    return {
        "rows": rows,
        "total": sum(r["n"] for r in rows),
        "clv_from": clv_from.isoformat() if clv_from else None,
        "from": lo.isoformat() if lo else None,
        "to": hi.isoformat() if hi else None,
        "computed_at": at.isoformat() if at else None,
    }


# --- giro notturno --------------------------------------------------------------------------------------------------

# dalle 7 (ora italiana), una volta al giorno. Fino al 19/12/2026 era dalle 4, ma le gare del giorno prima diventano
# «finite» solo col ricontrollo delle 6: l'archivio restava indietro di un giorno (CLV del 18/12 mancante il 19/12)
BUILD_HOUR = 7
LOOP_SECONDS = 1800
_LOCK = 20261218


def built_today(db: Session, today: date) -> bool:
    at = db.execute(select(func.max(AnalystSignDaily.computed_at))).scalar()
    if at is None:
        return False
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    return at.astimezone(_ROME).date() >= today


def run_nightly(db: Session, now: datetime | None = None) -> dict[str, Any] | None:
    """Ricostruisce l'archivio se e' mattina (dalle 7) e non e' gia' stato fatto oggi, o se l'archivio e' vuoto."""
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(_ROME)
    empty = db.execute(select(func.count(AnalystSignDaily.id))).scalar() == 0
    if not empty and (local.hour < BUILD_HOUR or built_today(db, local.date())):
        return None
    return build_archive(db, now=now)


def nightly_loop() -> None:
    from app.core.database import SessionLocal

    time.sleep(180)
    while True:
        db = SessionLocal()
        try:
            postgres = db.get_bind().dialect.name == "postgresql"
            if not postgres or db.execute(text("select pg_try_advisory_lock(:k)"), {"k": _LOCK}).scalar():
                try:
                    res = run_nightly(db)
                    if res:
                        logger.info("storico del Diario ricostruito %s", res)
                    from app.services.analyst.advice import rebuild_if_due

                    if rebuild_if_due(db):  # 30/12/2026: probabilita' corretta, una volta alla settimana
                        logger.info("probabilita' corretta ricalcolata")
                finally:
                    if postgres:
                        db.execute(text("select pg_advisory_unlock(:k)"), {"k": _LOCK})
                        db.commit()
        except Exception:  # noqa: BLE001
            logger.exception("storico del Diario: giro fallito")
            db.rollback()
        finally:
            db.close()
        time.sleep(LOOP_SECONDS)


__all__ = [
    "Acc", "GROUPS", "QUOTA_BANDS", "SCARTO_BANDS", "attach_storico", "build_archive", "data_check", "interval", "market_group",
    "quota_band", "run_nightly", "scarto_band", "storico_cell", "storico_map", "storico_to_save", "summary", "table_a", "table_b",
]
