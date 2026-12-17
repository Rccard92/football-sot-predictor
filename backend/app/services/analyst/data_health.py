"""Salute dei dati del Diario (risposta 5 di Giovanni del 05/12/2026 sera).

I controlli automatici della REGOLA «errori risolti per sempre»: ogni errore corretto il 5/12 sera ha qui il suo
controllo, che gira su tutte le gare del giorno. Si vede nel riquadro «Salute dei dati» del Report e da un indirizzo
in sola lettura che la guardia del mattino del CF legge ogni giorno. Solo letture: non cambia niente.

Stato di ogni controllo: "ok", "errore" (una regola del documento non e' rispettata) o "da verificare" (dato da
guardare a mano, per esempio le righe della tabella dei formati non ancora controllate dal CF).
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.services.analyst.field_counts import REMAINING_FIELDS, is_filled, remaining_expected
from app.services.analyst.formats import format_of
from app.services.reserve_teams import reserve_in

MAX_ITEMS = 25
OK, ERROR, TO_CHECK = "ok", "errore", "da verificare"


def _game(r: dict[str, Any]) -> str:
    return f"{r.get('home_team') or '?'} – {r.get('away_team') or '?'} ({r.get('country') or '?'} · {r.get('league') or '?'})"


def _check(key: str, label: str, items: list[str], *, bad: str = ERROR, total: int | None = None, rule: str = "") -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "rule": rule,
        "status": bad if items else OK,
        "count": len(items),
        "total": total,
        "items": items[:MAX_ITEMS],
    }


def _quote(r: dict[str, Any], key: str) -> float | None:
    for q in r.get("quotes") or []:
        if q.get("key") == key and q.get("quota"):
            try:
                return float(q["quota"])
            except (TypeError, ValueError):
                return None
    return None


def data_health(rows: list[dict[str, Any]], evaluations: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    """Tutti i controlli permanenti sulle gare del giorno (rows = day_rows, evaluations = evaluate_row per gara)."""
    season, nd, signs_old, second, reserves, scala, contradicted = [], [], [], [], [], [], []
    leagues_today: set[tuple[str, str]] = set()
    no_format: set[str] = set()
    fields_missing: list[str] = []
    fields_expected: Counter[str] = Counter({f: 0 for f in REMAINING_FIELDS})
    fields_present: Counter[str] = Counter({f: 0 for f in REMAINING_FIELDS})
    for r in rows:
        country, league = str(r.get("country") or ""), str(r.get("league") or "")
        leagues_today.add((country, league))
        fmt = format_of(country, league)
        rem = (r.get("remaining") or {}).get("home") or {}
        # B: giornate della stagione mai sotto il formato (prima fase): mai il solo calendario pubblicato. Un calendario
        # completo piu' lungo (seconda fase, Ecuador 40) resta giusto
        if fmt is None:
            no_format.add(f"{country} · {league}")
        elif fmt.giornate and rem.get("phase") != "knockout" and rem.get("season_games") is not None and int(rem["season_games"]) < int(fmt.giornate):
            season.append(f"{_game(r)}: {rem['season_games']} giornate, formato {fmt.giornate}")
        # 06/12/2026 (punto 2): calendario con piu' gare di quelle contate, badge di fine campionato tolto
        for side in ("home", "away"):
            v = (r.get("remaining") or {}).get(side) or {}
            if v.get("check"):
                contradicted.append(f"{_game(r)}: {v.get('check_text') or v['check']}")
                break
        # 17/12/2026 (Giovanni): «tutti superati» non puo' passare con campi vuoti. Ogni campo del blocco giornate che
        # la tabella dei formati rende obbligatorio (calendar_games, first_phase, after, phase_name) deve esserci, per
        # tutte e due le squadre. Conta per gara, non per confronto con il giorno prima
        for side, label in (("home", "casa"), ("away", "fuori")):
            v = (r.get("remaining") or {}).get(side) or {}
            expected = remaining_expected(country, league, v)
            for f in REMAINING_FIELDS:
                if f in expected:
                    fields_expected[f] += 1
                    if is_filled(v.get(f)):
                        fields_present[f] += 1
                    else:
                        fields_missing.append(f"{_game(r)}: remaining.{side}.{f} vuoto ({label})")
        # A: mai «motivazione n.d.» senza il motivo
        text = str((r.get("season_end") or {}).get("text") or "")
        if "n.d." in text and "n.d.:" not in text:
            nd.append(f"{_game(r)}: «{text}»")
        # F: dopo la 2ª lettura nessun segno resta sulla quota del mattino senza dirlo (06/12/2026, punto 1: ammessi il
        # secondo tentativo a T-30 e «quota 2ª lettura mancante»)
        ev = evaluations.get(r.get("today_fixture_id")) or {}
        if (ev.get("second_read") or {}).get("done"):
            old = [s.get("label") or s.get("key") for s in ev.get("signs") or [] if s.get("q") and s.get("q_source") == "morning"]
            if old:
                signs_old.append(f"{_game(r)}: {len(old)} segni sulla quota del mattino ({', '.join(map(str, old[:6]))})")
        # D: 2ª lettura mancante oltre 10 minuti dall'ora prevista
        for y in (r.get("reliability") or {}).get("yellow") or []:
            if str(y).startswith("2ª lettura mancante"):
                second.append(f"{_game(r)}: {y}")
        # L: nessuna squadra riserva nel Diario
        res = reserve_in(r.get("home_team"), r.get("away_team"))
        if res:
            reserves.append(f"{_game(r)}: {res}")
        # M: nessuna gara con rapporto < 1,5 e X > 3,60 etichettata Scala
        h, d, a = _quote(r, "HOME"), _quote(r, "DRAW"), _quote(r, "AWAY")
        if h and d and a and str(r.get("match_type") or "").startswith("Scala") and max(h, a) < 1.5 * min(h, a) and d > 3.60:
            scala.append(f"{_game(r)}: " + f"{h:.2f} · {d:.2f} · {a:.2f}".replace(".", ",") + f" etichettata {r.get('match_type')}")
    to_verify = sorted({f"{f.country} · {f.league}" for f in (format_of(c, lg) for c, lg in leagues_today) if f is not None and not f.verificato})
    return [
        _check("giornate_formato", "Giornate della stagione mai sotto la tabella dei formati", season, total=len(rows), rule="B"),
        {
            **_check("campi_giornate", "Campi delle giornate dalla tabella dei formati: nessuno vuoto dove serve", fields_missing, total=len(rows), rule="17/12"),
            # per campo: gare-lato in cui serve e in cui c'e'. Se un giorno ne servono 0 (17/12: nessuna gara di
            # Saudi Division 1, Svizzera, Albania...) lo 0% non e' una perdita
            "fields": {f: {"attesi": fields_expected[f], "presenti": fields_present[f]} for f in REMAINING_FIELDS},
        },
        _check("fine_campionato_calendario", "Fine campionato: il calendario non contraddice il conteggio delle giornate", contradicted, bad=TO_CHECK, total=len(rows), rule="2"),
        _check("motivazione_nd", "Nessuna «motivazione n.d.» senza il motivo", nd, total=len(rows), rule="A"),
        _check("segni_seconda_lettura", "Dopo la 2ª lettura nessun segno sulla quota del mattino (o segnato «mancante»)", signs_old, bad=TO_CHECK, total=len(rows), rule="F"),
        _check("seconda_lettura_mancante", "2ª lettura mancante oltre 10 minuti dall'ora prevista", second, total=len(rows), rule="D"),
        _check("squadre_riserva", "Nessuna squadra riserva nel Diario", reserves, total=len(rows), rule="L"),
        _check("equilibrio_aperto_scala", "Nessun «Equilibrio aperto» etichettato Scala", scala, total=len(rows), rule="M"),
        _check("formati_da_verificare", "Righe della tabella dei formati ancora da controllare (campionati di oggi)", to_verify, bad=TO_CHECK, rule="B/H"),
        _check("campionati_senza_formato", "Campionati di oggi senza riga nella tabella dei formati", sorted(no_format), bad=TO_CHECK, rule="B"),
    ]


__all__ = ["ERROR", "OK", "TO_CHECK", "data_health"]
