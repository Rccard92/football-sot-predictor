"""Conti del report mensile chiesti il 16/12/2026 e il 17/12/2026 (docs/regole/REGOLE_16DIC_2026.md).

- Capitolo 2: per ogni mese e analista, «Giocate sotto 1,45» e «Giocate da 1,45 in su», con numero, vinte e resa in
  unita' e in euro (euro = puntata della progressione se la giocata e' in progressione, come il resto del report);
- risposta 4 del 17/12: confronto tra la quota presa e la quota Bet365 letta dal tool (quota_tool), per book.
Tutto in lettura: le giocate salvate non cambiano.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.models.analyst_journal import AnalystEntry
from app.services.analyst.journal import _add, _bucket, _finish, is_low_quota

BAND_LOW = "sotto"
BAND_OK = "sopra"
BAND_LABELS = {BAND_LOW: "Giocate sotto 1,45", BAND_OK: "Giocate da 1,45 in su"}


def quota_145(entries: list[AnalystEntry], money: dict[int, tuple[float, float]], names: dict[int, str]) -> list[dict[str, Any]]:
    """Due righe per mese e analista (anche vuote, cosi' il confronto si vede sempre). 1,44 vinta con 10 € -> +4,40 €."""
    buckets: dict[tuple[str, int, str], dict[str, Any]] = defaultdict(_bucket)
    keys: set[tuple[str, int]] = set()
    for e in entries:
        month = e.match_date.strftime("%Y-%m")
        band = BAND_LOW if is_low_quota(e.quota) else BAND_OK
        keys.add((month, e.user_id))
        _add(buckets[(month, e.user_id, band)], e, money.get(e.id))
    out: list[dict[str, Any]] = []
    # mese piu' recente prima (come il resto del report), poi analista, poi «sotto» prima di «sopra»
    for month, uid in sorted(sorted(keys, key=lambda k: names.get(k[1]) or ""), key=lambda k: k[0], reverse=True):
        for band in (BAND_LOW, BAND_OK):
            b = buckets.get((month, uid, band)) or _bucket()
            out.append({"month": month, "user_id": uid, "user_name": names.get(uid), "band": band, "label": BAND_LABELS[band], **_finish(b)})
    return out


def book_compare(entries: list[AnalystEntry], names: dict[int, str]) -> list[dict[str, Any]]:
    """Per mese, analista e book: giocate, quante con la quota Bet365 del tool, differenza media quota presa / quota
    del tool - 1 (in %). Una differenza vicina a zero col book Bet365 vuol dire che si e' giocato a quella quota."""
    acc: dict[tuple[str, int, str], dict[str, Any]] = {}
    for e in entries:
        month = e.match_date.strftime("%Y-%m")
        book = (e.bookmaker or "").strip() or "non scritto"
        a = acc.setdefault((month, e.user_id, book), {"entries": 0, "with_tool": 0, "diff_sum": 0.0, "better": 0})
        a["entries"] += 1
        try:
            q, t = float(e.quota), float(e.quota_tool or 0)
        except (TypeError, ValueError):
            continue
        if q > 1 and t > 1:
            d = q / t - 1.0
            a["with_tool"] += 1
            a["diff_sum"] += d
            a["better"] += 1 if d > 0 else 0
    out = []
    for (month, uid, book), a in acc.items():
        n = a["with_tool"]
        out.append(
            {
                "month": month,
                "user_id": uid,
                "user_name": names.get(uid),
                "bookmaker": book,
                "entries": a["entries"],
                "with_tool": n,
                "avg_diff_pct": round(100.0 * a["diff_sum"] / n, 2) if n else None,
                "better_pct": round(100.0 * a["better"] / n, 1) if n else None,
            }
        )
    out.sort(key=lambda r: (r["user_name"] or "", -r["entries"]))
    out.sort(key=lambda r: r["month"], reverse=True)
    return out
