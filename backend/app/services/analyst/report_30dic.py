"""Righe del Report chieste con il Word unico del 30/12/2026: doppie (punto 9), Segni in prova (punto 8) e gare in comune
(punto 13). Tutto in lettura, per mese (giorno della gara) e per analista."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystEntry
from app.models.analyst_progression import AnalystProgression, AnalystProgressionEntry
from app.models.analyst_segni import AnalystSegniEntry, AnalystSegniProgression
from app.services.analyst import cassa_unica as cu
from app.services.analyst import progression as calc
from app.services.analyst import progression_combo as combo


def _names(db: Session, ids: set[int]) -> dict[int, str]:
    from app.services.analyst.progression_db import names

    return names(db, ids)


def _in(q: Any, col: Any, date_from: date | None, date_to: date | None) -> Any:
    if date_from:
        q = q.where(col >= date_from)
    return q.where(col <= date_to) if date_to else q


def _sorted(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows.sort(key=lambda r: r.get("user_name") or "")
    rows.sort(key=lambda r: r["month"], reverse=True)
    return rows


def combo_rows(db: Session, user_id: int | None, date_from: date | None = None, date_to: date | None = None) -> list[dict[str, Any]]:
    """Doppie a soldi veri: giocate, vinte contro attese dalla chiusura, euro, CLV medio; quante sulla carta a parte."""
    q = (
        select(AnalystProgressionEntry, AnalystProgression.user_id)
        .join(AnalystProgression, AnalystProgression.id == AnalystProgressionEntry.progression_id)
        .where(AnalystProgressionEntry.removed_at.is_(None), AnalystProgressionEntry.legs_json.is_not(None))
    )
    if user_id is not None:
        q = q.where(AnalystProgression.user_id == int(user_id))
    acc: dict[tuple[str, int], dict[str, Any]] = {}
    for pe, uid in db.execute(_in(q, AnalystProgressionEntry.day, date_from, date_to)).all():
        a = acc.setdefault((pe.day.strftime("%Y-%m"), int(uid)), {"played": 0, "closed": 0, "won": 0, "exp": 0.0, "exp_n": 0, "exp_won": 0, "profit": Decimal(0), "staked": Decimal(0), "clv": [], "paper": 0})
        if pe.mode == "carta":
            a["paper"] += 1
            continue
        a["played"] += 1
        clv, exp = combo.clv(db, pe)
        if clv is not None and pe.outcome != "void":
            a["clv"].append(clv)
        if pe.outcome in ("won", "lost"):
            a["closed"] += 1
            a["won"] += 1 if pe.outcome == "won" else 0
            a["staked"] += calc.D(pe.stake)
            a["profit"] += calc.D(pe.profit)
            if exp is not None:
                a["exp"] += exp
                a["exp_n"] += 1
                a["exp_won"] += 1 if pe.outcome == "won" else 0
    nm = _names(db, {uid for _, uid in acc})
    return _sorted([
        {
            "month": m, "user_id": uid, "user_name": nm.get(uid), "played": a["played"], "closed": a["closed"], "won": a["won"],
            "expected_wins": round(a["exp"], 2) if a["exp_n"] else None, "expected_n": a["exp_n"], "won_with_closing": a["exp_won"],
            "staked": float(calc.q2(a["staked"])), "profit": float(calc.q2(a["profit"])),
            "clv_avg_pct": round(100 * sum(a["clv"]) / len(a["clv"]), 1) if a["clv"] else None, "clv_n": len(a["clv"]), "paper": a["paper"],
        }
        for (m, uid), a in acc.items()
    ])


def paper_segni_rows(db: Session, user_id: int | None, date_from: date | None = None, date_to: date | None = None) -> list[dict[str, Any]]:
    """Segni in PROVA: vinte ed euro della cassa di prova, mai dentro i conti veri."""
    if not cu.enabled(db):
        return []
    q = (
        select(AnalystSegniEntry, AnalystSegniProgression.user_id, AnalystSegniProgression.kind)
        .join(AnalystSegniProgression, AnalystSegniProgression.id == AnalystSegniEntry.progression_id)
        .where(AnalystSegniEntry.removed_at.is_(None), AnalystSegniEntry.mode == "carta")
    )
    if user_id is not None:
        q = q.where(AnalystSegniProgression.user_id == int(user_id))
    acc: dict[tuple[str, int, str], dict[str, Any]] = {}
    for pe, uid, kind in db.execute(_in(q, AnalystSegniEntry.day, date_from, date_to)).all():
        a = acc.setdefault((pe.day.strftime("%Y-%m"), int(uid), str(kind)), {"played": 0, "closed": 0, "won": 0, "profit": Decimal(0), "staked": Decimal(0)})
        a["played"] += 1
        if pe.outcome in ("won", "lost"):
            a["closed"] += 1
            a["won"] += 1 if pe.outcome == "won" else 0
            a["staked"] += calc.D(pe.stake)
            a["profit"] += calc.D(pe.profit)
    nm = _names(db, {uid for _, uid, _ in acc})
    return _sorted([
        {
            "month": m, "user_id": uid, "user_name": nm.get(uid), "kind": kind, "label": f"{cu.SEGNI_LABELS.get(kind, kind)} · PROVA",
            "played": a["played"], "closed": a["closed"], "won": a["won"],
            "win_pct": round(100 * a["won"] / a["closed"], 1) if a["closed"] else None,
            "staked": float(calc.q2(a["staked"])), "profit": float(calc.q2(a["profit"])),
        }
        for (m, uid, kind), a in acc.items()
    ])


def _real_plays(db: Session, date_from: date | None, date_to: date | None) -> dict[int, dict[int, Decimal]]:
    """{giocata del Diario: {analista: utile in euro}} delle giocate vere non tolte; le gambe delle doppie contano per la
    partita ma i loro euro restano sulla doppia (zero qui)."""
    out: dict[int, dict[int, Decimal]] = defaultdict(dict)
    q = (
        select(AnalystProgressionEntry, AnalystProgression.user_id)
        .join(AnalystProgression, AnalystProgression.id == AnalystProgressionEntry.progression_id)
        .where(AnalystProgressionEntry.removed_at.is_(None))
    )
    for pe, uid in db.execute(_in(q, AnalystProgressionEntry.day, date_from, date_to)).all():
        if pe.mode == "carta":
            continue
        for eid in combo.leg_ids(pe) if combo.is_combo(pe) else [int(pe.entry_id)]:
            money = Decimal(0) if combo.is_combo(pe) else calc.D(pe.profit)
            out[eid][int(uid)] = out[eid].get(int(uid), Decimal(0)) + money
    if cu.enabled(db):
        q2 = (
            select(AnalystSegniEntry, AnalystSegniProgression.user_id)
            .join(AnalystSegniProgression, AnalystSegniProgression.id == AnalystSegniEntry.progression_id)
            .where(AnalystSegniEntry.removed_at.is_(None), AnalystSegniEntry.mode == cu.MODE_REAL)
        )
        for se, uid in db.execute(_in(q2, AnalystSegniEntry.day, date_from, date_to)).all():
            out[int(se.entry_id)][int(uid)] = calc.D(se.profit)
    return out


def shared_rows(db: Session, user_id: int | None, date_from: date | None = None, date_to: date | None = None) -> list[dict[str, Any]]:
    """Per mese: partite giocate da piu' di un analista, quante perse da tutti, quante vinte da tutti, euro in totale.
    Un analista ha «perso» la partita quando nessuna delle sue giocate chiuse su quella gara e' vinta. L'analista vede
    solo le gare che ha giocato anche lui."""
    plays = _real_plays(db, date_from, date_to)
    if not plays:
        return []
    entries = {e.id: e for e in db.execute(select(AnalystEntry).where(AnalystEntry.id.in_(list(plays)))).scalars()}
    games: dict[Any, dict[int, list[tuple[AnalystEntry, Decimal]]]] = defaultdict(lambda: defaultdict(list))
    for eid, by_user in plays.items():
        e = entries.get(eid)
        if e is None:
            continue
        key = ("p", e.provider_fixture_id) if e.provider_fixture_id is not None else ("t", e.today_fixture_id or e.id)
        for uid, money in by_user.items():
            games[key][uid].append((e, money))
    acc: dict[str, dict[str, Any]] = {}
    for by_user in games.values():
        if len(by_user) < 2 or (user_id is not None and int(user_id) not in by_user):
            continue
        first = next(iter(by_user.values()))[0][0]
        a = acc.setdefault(first.match_date.strftime("%Y-%m"), {"games": 0, "open": 0, "all_lost": 0, "all_won": 0, "profit": Decimal(0)})
        a["games"] += 1
        a["profit"] += sum((money for items in by_user.values() for _, money in items), Decimal(0))
        closed = {uid: [e.outcome for e, _ in items if e.outcome in ("won", "lost")] for uid, items in by_user.items()}
        if any(not v for v in closed.values()):
            a["open"] += 1
        elif all("won" not in v for v in closed.values()):
            a["all_lost"] += 1
        elif all("lost" not in v for v in closed.values()):
            a["all_won"] += 1
    return [
        {"month": m, "games": a["games"], "open": a["open"], "all_lost": a["all_lost"], "all_won": a["all_won"], "profit": float(calc.q2(a["profit"]))}
        for m, a in sorted(acc.items(), reverse=True)
    ]
