"""Seconda lettura Bet365 a 75 minuti dal via e movimento delle quote (Miglioria 1 di Giovanni, 17/11/2026).

- Fissa dal 26/11/2026 (prima per 8 settimane, decisione di Giovanni), per le gare del Diario (eleggibili, nei campionati
  ammessi; dal 05/12/2026 sera tutte, non piu' solo quelle con un segno nella fascia del sito):
  75 minuti prima del calcio d'inizio una chiamata "odds?fixture=" e si salvano le quote Bet365.
- Con le due letture (mattino 6:00 della fotografia di Today e T-75) la scheda della partita mostra il movimento
  della probabilita' senza margine e se il mercato si e' mosso verso il numero del Cecchino (= chi ha comprato al
  mattino nella direzione del Cecchino avrebbe avuto CLV positivo).
- Riepilogo su tutte le letture: quante volte il mercato va verso il Cecchino, per mercato.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_extra import AnalystOddsRead
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.models.fixture import Fixture
from app.services.analyst.closing import book_quotes
from app.services.analyst.leagues import league_admitted
from app.services.analyst.novig import novig_prob
from app.services.reserve_teams import reserve_in

logger = logging.getLogger(__name__)

READ_BEFORE = timedelta(minutes=75)
READ_UNTIL: date | None = None  # fissa dal 26/11/2026 (prima fino al 13/01/2027)
KIND = "t75"
# 06/12/2026 (Giovanni, correzioni punto 1): se alla seconda lettura Bet365 non da' la quota di un segno (linee 1,5 e
# 3,5, Under/Over PT: circa una gara su tre), secondo tentativo a 30 minuti dal via solo per quei segni. Se manca
# ancora, il segno e' «quota 2ª lettura mancante»: n.d., si compra solo come eccezione con il motivo.
RETRY_KIND = "t30"
RETRY_BEFORE = timedelta(minutes=30)
# la regola della quota mancante vale per le letture dal 07/12/2026: i giorni prima restano identici
MISSING_FROM = date(2026, 12, 7)
BET365 = (8, "Bet365", "bet365")
# mercati mostrati nel movimento (le doppie chance si leggono dall'1-X-2)
MOVE_MARKETS = ("HOME", "DRAW", "AWAY", "OVER_2_5", "UNDER_2_5", "OVER_1_5", "UNDER_3_5", "DRAW_PT", "UNDER_PT_1_5")


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def due_reads(db: Session, now: datetime, *, kind: str = KIND, before: timedelta = READ_BEFORE) -> list[tuple[CecchinoTodayFixture, datetime]]:
    """Gare ammesse che partono entro 75 minuti (before) e non hanno ancora la lettura di quel tipo (kind)."""
    rows = db.execute(
        select(CecchinoTodayFixture, Fixture.kickoff_at)
        .join(Fixture, Fixture.id == CecchinoTodayFixture.local_fixture_id)
        .where(
            CecchinoTodayFixture.eligibility_status == "eligible",
            Fixture.kickoff_at > now,
            Fixture.kickoff_at <= now + before,
        )
    ).all()
    if not rows:
        return []
    done = {
        int(i)
        for (i,) in db.execute(
            select(AnalystOddsRead.today_fixture_id).where(
                AnalystOddsRead.today_fixture_id.in_([int(f.id) for f, _ in rows]), AnalystOddsRead.kind == kind
            )
        ).all()
    }
    # 05/12/2026 sera (Giovanni, prompt D e risposta 2): seconda lettura su TUTTE le gare del Diario. La regola del
    # 26/11 (solo gare con un segno in fascia al mattino) saltava gare come Villarreal-Real Sociedad, che restavano
    # con la quota delle 6 e la scheda prometteva una lettura mai fatta. Fuori le squadre riserva (prompt L).
    return [
        (f, _aware(ko))
        for f, ko in rows
        if int(f.id) not in done and league_admitted(f.country_name, f.league_name) and not reserve_in(f.home_team_name, f.away_team_name)
    ]


_OUT_OF_RANGE = {"sotto_minimo", "sopra_massimo", "segno_da_evitare"}


def has_sign_in_range(rules: dict[str, Any], fx: CecchinoTodayFixture) -> bool:
    """Almeno un segno con una regola del sito e la quota del mattino nella sua fascia (26/11/2026, Giovanni):
    le gare senza nessun segno giocabile non hanno bisogno della seconda lettura."""
    from app.services.analyst.rules import match_type, quota_warnings

    by_key = {str(r["market_key"]): r for r in ((fx.kpi_panel_json or {}).get("rows") or []) if isinstance(r, dict) and r.get("market_key")}
    kind = match_type(*((by_key.get(k) or {}).get("quota_book") for k in ("HOME", "DRAW", "AWAY")))
    for key, row in by_key.items():
        if key not in (rules.get("markets") or {}) or not row.get("quota_book"):
            continue
        codes = {w["code"] for w in quota_warnings(rules, key, row.get("quota_book"), row.get("quota_cecchino"), kind)}
        if not codes & _OUT_OF_RANGE:
            return True
    return False


def run_second_read(db: Session, client: Any, now: datetime | None = None, *, max_calls: int = 80) -> dict[str, int]:
    now = now or datetime.now(timezone.utc)
    out = {"due": 0, "ok": 0, "nd": 0, "errors": 0}
    if READ_UNTIL is not None and now.date() > READ_UNTIL:
        return out
    due = due_reads(db, now)
    out["due"] = len(due)
    for fx, kickoff in due[:max_calls]:
        try:
            items = client.get_fixture_odds_by_fixture(int(fx.provider_fixture_id))
        except Exception:  # noqa: BLE001 - si riprova al giro dopo, finche' la gara non parte
            logger.warning("seconda lettura: quote non lette per %s", fx.provider_fixture_id, exc_info=True)
            out["errors"] += 1
            continue
        quotes = book_quotes(items or [], *BET365)
        db.add(
            AnalystOddsRead(
                today_fixture_id=int(fx.id), provider_fixture_id=int(fx.provider_fixture_id), kind=KIND,
                status="ok" if quotes else "nd", read_at=now, kickoff=kickoff, bookmaker_id=BET365[0], markets_json=quotes or None,
            )
        )
        out["ok" if quotes else "nd"] += 1
    db.commit()
    return out


# Ritocchi del 17/12/2026 (versione 2 del 18/12, risposta di Giovanni): da ora la chiusura si legge per TUTTE le gare
# del Diario, 60 minuti prima del via come quella delle giocate (closing.BEFORE_KICKOFF), solo Bet365. Serve alla
# Tabella B del Report (CLV e vinte attese del mercato). Una chiamata per gara, circa 75 al giorno (160 il sabato),
# dentro il piano API attuale (7.500 al giorno). Le giocate tengono la loro chiusura (closing.py), non cambia nulla.
CLOSE_KIND = "close"
CLOSE_BEFORE = timedelta(minutes=60)


def run_close_read(db: Session, client: Any, now: datetime | None = None, *, max_calls: int = 80) -> dict[str, int]:
    now = now or datetime.now(timezone.utc)
    out = {"due": 0, "ok": 0, "nd": 0, "errors": 0}
    due = due_reads(db, now, kind=CLOSE_KIND, before=CLOSE_BEFORE)
    out["due"] = len(due)
    for fx, kickoff in due[:max_calls]:
        try:
            items = client.get_fixture_odds_by_fixture(int(fx.provider_fixture_id))
        except Exception:  # noqa: BLE001 - si riprova al giro dopo, finche' la gara non parte
            logger.warning("chiusura di tutte le gare: quote non lette per %s", fx.provider_fixture_id, exc_info=True)
            out["errors"] += 1
            continue
        quotes = book_quotes(items or [], *BET365)
        db.add(
            AnalystOddsRead(
                today_fixture_id=int(fx.id), provider_fixture_id=int(fx.provider_fixture_id), kind=CLOSE_KIND,
                status="ok" if quotes else "nd", read_at=now, kickoff=kickoff, bookmaker_id=BET365[0], markets_json=quotes or None,
            )
        )
        out["ok" if quotes else "nd"] += 1
    db.commit()
    return out


def missing_keys(fx: CecchinoTodayFixture, later: dict[str, Any] | None) -> list[str]:
    """Segni del Diario con la quota del mattino ma senza quota nella seconda lettura."""
    from app.services.analyst.signs import SIGN_GROUPS

    morning, _ = kpi_quotes(fx)
    return [k for k in SIGN_GROUPS if k in morning and not (later or {}).get(k)]


def due_retries(db: Session, now: datetime) -> list[tuple[CecchinoTodayFixture, datetime]]:
    """Gare che partono entro 30 minuti, con la seconda lettura fatta ma senza la quota di qualche segno, e senza
    ancora il secondo tentativo."""
    rows = db.execute(
        select(CecchinoTodayFixture, Fixture.kickoff_at)
        .join(Fixture, Fixture.id == CecchinoTodayFixture.local_fixture_id)
        .where(
            CecchinoTodayFixture.eligibility_status == "eligible",
            Fixture.kickoff_at > now,
            Fixture.kickoff_at <= now + RETRY_BEFORE,
        )
    ).all()
    if not rows:
        return []
    ids = [int(f.id) for f, _ in rows]
    first = reads_for(db, ids)
    done = set(reads_for(db, ids, RETRY_KIND))
    out = []
    for f, ko in rows:
        r = first.get(int(f.id))
        if r is None or int(f.id) in done or not league_admitted(f.country_name, f.league_name) or reserve_in(f.home_team_name, f.away_team_name):
            continue
        if missing_keys(f, r.markets_json if r.status == "ok" else None):
            out.append((f, _aware(ko)))
    return out


def run_retry_read(db: Session, client: Any, now: datetime | None = None, *, max_calls: int = 60) -> dict[str, int]:
    """Secondo tentativo a T-30 (una chiamata "odds?fixture=" per gara, solo dove mancano quote)."""
    now = now or datetime.now(timezone.utc)
    out = {"due": 0, "ok": 0, "nd": 0, "errors": 0}
    due = due_retries(db, now)
    out["due"] = len(due)
    for fx, kickoff in due[:max_calls]:
        try:
            items = client.get_fixture_odds_by_fixture(int(fx.provider_fixture_id))
        except Exception:  # noqa: BLE001 - si riprova al giro dopo, finche' la gara non parte
            logger.warning("secondo tentativo: quote non lette per %s", fx.provider_fixture_id, exc_info=True)
            out["errors"] += 1
            continue
        quotes = book_quotes(items or [], *BET365)
        db.add(
            AnalystOddsRead(
                today_fixture_id=int(fx.id), provider_fixture_id=int(fx.provider_fixture_id), kind=RETRY_KIND,
                status="ok" if quotes else "nd", read_at=now, kickoff=kickoff, bookmaker_id=BET365[0], markets_json=quotes or None,
            )
        )
        out["ok" if quotes else "nd"] += 1
    db.commit()
    return out


def _cecchino_prob(quota: float | None) -> float | None:
    try:
        q = float(quota) if quota else None
    except (TypeError, ValueError):
        return None
    return 1.0 / q if q and q > 1.0 else None


def movement(morning: dict[str, Any], later: dict[str, Any], cecchino: dict[str, Any]) -> list[dict[str, Any]]:
    """Per mercato: probabilita' senza margine al mattino e a T-75, movimento in punti e confronto con il Cecchino.

    toward_cecchino = il mercato si e' mosso dalla parte del Cecchino (Cecchino sopra il mattino e la probabilita' e'
    salita, o sotto e scesa): chi ha comprato al mattino in quella direzione ha CLV positivo."""
    out = []
    for key in MOVE_MARKETS:
        p0, p1 = novig_prob(morning, key), novig_prob(later, key)
        if p0 is None or p1 is None:
            continue
        move = round(100 * (p1 - p0), 1)
        pc = _cecchino_prob(cecchino.get(key))
        toward = None
        if pc is not None and move != 0 and abs(pc - p0) >= 0.005:
            toward = (pc > p0) == (move > 0)
        out.append(
            {
                "key": key,
                "morning_quota": morning.get(key),
                "later_quota": later.get(key),
                "morning_prob": round(p0, 4),
                "later_prob": round(p1, 4),
                "move_points": move,
                "cecchino_prob": round(pc, 4) if pc is not None else None,
                "toward_cecchino": toward,
                # CLV di chi comprava il segno al mattino: quota del mattino x probabilita' a T-75 - 1
                "clv_morning": round(float(morning[key]) * p1 - 1, 4) if morning.get(key) else None,
            }
        )
    return out


def reads_for(db: Session, today_fixture_ids: list[int], kind: str = KIND) -> dict[int, AnalystOddsRead]:
    if not today_fixture_ids:
        return {}
    return {
        int(r.today_fixture_id): r
        for r in db.execute(
            select(AnalystOddsRead).where(AnalystOddsRead.today_fixture_id.in_(today_fixture_ids), AnalystOddsRead.kind == kind)
        ).scalars()
    }


def summary(db: Session) -> dict[str, Any]:
    """Tutte le seconde letture: per mercato quante volte il mercato va verso il Cecchino e il CLV del mattino."""
    reads = db.execute(select(AnalystOddsRead).where(AnalystOddsRead.kind == KIND, AnalystOddsRead.status == "ok")).scalars().all()
    if not reads:
        return {"reads": 0, "markets": [], "until": READ_UNTIL.isoformat() if READ_UNTIL else None}
    fixtures = {
        int(f.id): f
        for f in db.execute(
            select(CecchinoTodayFixture).where(CecchinoTodayFixture.id.in_([int(r.today_fixture_id) for r in reads]))
        ).scalars()
    }
    acc: dict[str, dict[str, float]] = defaultdict(lambda: {"n": 0, "toward": 0, "judged": 0, "move": 0.0, "clv": 0.0, "clv_pos": 0})
    for r in reads:
        fx = fixtures.get(int(r.today_fixture_id))
        if fx is None:
            continue
        morning, cecchino = kpi_quotes(fx)
        for m in movement(morning, r.markets_json or {}, cecchino):
            a = acc[m["key"]]
            a["n"] += 1
            a["move"] += abs(m["move_points"])
            if m["toward_cecchino"] is not None:
                a["judged"] += 1
                a["toward"] += 1 if m["toward_cecchino"] else 0
            if m["clv_morning"] is not None:
                a["clv"] += m["clv_morning"]
                a["clv_pos"] += 1 if m["clv_morning"] > 0 else 0
    markets = [
        {
            "key": k,
            "n": int(a["n"]),
            "avg_abs_move_points": round(a["move"] / a["n"], 2) if a["n"] else None,
            "toward_cecchino_pct": round(100 * a["toward"] / a["judged"], 1) if a["judged"] else None,
            "judged": int(a["judged"]),
            "clv_morning_avg_pct": round(100 * a["clv"] / a["n"], 2) if a["n"] else None,
            "clv_morning_pos_pct": round(100 * a["clv_pos"] / a["n"], 1) if a["n"] else None,
        }
        for k, a in sorted(acc.items(), key=lambda kv: MOVE_MARKETS.index(kv[0]) if kv[0] in MOVE_MARKETS else 99)
    ]
    return {"reads": len(reads), "markets": markets, "until": READ_UNTIL.isoformat() if READ_UNTIL else None}


def kpi_quotes(fx: CecchinoTodayFixture) -> tuple[dict[str, float], dict[str, float]]:
    """Quote del mattino (book) e quote Cecchino dal pannello KPI della fotografia di Today."""
    book: dict[str, float] = {}
    cec: dict[str, float] = {}
    for row in ((fx.kpi_panel_json or {}).get("rows") or []):
        if not isinstance(row, dict) or not row.get("market_key"):
            continue
        key = str(row["market_key"])
        for target, field in ((book, "quota_book"), (cec, "quota_cecchino")):
            try:
                v = float(row.get(field)) if row.get(field) is not None else None
            except (TypeError, ValueError):
                v = None
            if v and v > 1.0:
                target[key] = v
    return book, cec


SECOND_READ_LOOP_SECONDS = 120
_SECOND_READ_LOCK = 20261205  # un solo giro alla volta, anche con due copie del backend durante un riavvio


def second_read_loop() -> None:
    """Thread del backend per la seconda lettura (correttivi del 04/12/2026, prompt 3): ogni 2 minuti, fuori dal giro
    lungo della chiusura (che dura anche 20-25 minuti e faceva arrivare la lettura in ritardo o saltare)."""
    import time

    from sqlalchemy import text

    from app.core.database import SessionLocal
    from app.services.api_football_client import ApiFootballClient

    time.sleep(60)
    client = ApiFootballClient()
    while True:
        db = SessionLocal()
        try:
            from app.core.config import get_settings

            enabled = getattr(get_settings(), "analyst_extras_enabled", True)
            postgres = db.get_bind().dialect.name == "postgresql"
            if enabled and (not postgres or db.execute(text("select pg_try_advisory_lock(:k)"), {"k": _SECOND_READ_LOCK}).scalar()):
                try:
                    res = run_second_read(db, client)
                    if res.get("due"):
                        logger.info("seconda lettura %s", res)
                    retry = run_retry_read(db, client)
                    if retry.get("due"):
                        logger.info("secondo tentativo T-30 %s", retry)
                    close = run_close_read(db, client)
                    if close.get("due"):
                        logger.info("chiusura di tutte le gare %s", close)
                finally:
                    if postgres:
                        db.execute(text("select pg_advisory_unlock(:k)"), {"k": _SECOND_READ_LOCK})
                        db.commit()
        except Exception:  # noqa: BLE001
            logger.exception("seconda lettura: giro fallito")
            db.rollback()
        finally:
            db.close()
        time.sleep(SECOND_READ_LOOP_SECONDS)
