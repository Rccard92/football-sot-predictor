"""Conteggio voce per voce del Diario di una giornata (correttivi di Giovanni del 04/12/2026, prompt 0).

Ogni modifica degli ultimi giorni aveva tolto qualcosa che funzionava. Prima di pubblicare si confronta questo
conteggio sulla stessa giornata vera, prima e dopo la modifica: ogni voce deve esserci nello stesso numero di gare
(o in piu'). Se una voce scende senza che sia voluto, la modifica non si pubblica.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.services.analyst.formats import format_of

_BLOCKS = ("forma_casa", "forma_fuori", "forma_totale_casa", "forma_totale_fuori")
_SIDES = (("home", "casa"), ("away", "fuori"))
# 17/12/2026 (Giovanni): i campi del blocco «giornate» che vengono dalla tabella dei formati, contati per lato
REMAINING_FIELDS = ("calendar_games", "first_phase", "after", "phase_name")


def remaining_expected(country: str | None, league: str | None, rem: dict[str, Any] | None) -> set[str]:
    """Campi del blocco «giornate» (remaining) che DEVONO esserci per questa squadra, dalla tabella dei formati.

    Stessa regola di SeasonData._with_format: vale solo nella prima fase (giornata <= giornate del formato), fuori
    dalle fasi finali e quando la stagione e' quella del formato (season_games uguale alle giornate: un calendario
    completo piu' lungo, Ecuador e K League, resta la fonte e non prende i campi). Allora:
    - first_phase se il formato ha «dopo», tagli o una fase con un nome; after se ha «dopo»; phase_name con il nome;
    - calendar_games se le giornate vengono dal formato perche' il calendario pubblicato e' piu' corto
      (source «calendario+formato»).
    Cosi' un campo che sparisce si vede sulla gara stessa, qualunque siano le gare del giorno."""
    fmt = format_of(country, league)
    if fmt is None or not fmt.giornate or not rem or rem.get("phase"):
        return set()
    rnd, season_games = rem.get("round"), rem.get("season_games")
    if rnd is None or season_games is None or int(rnd) > int(fmt.giornate) or int(season_games) != int(fmt.giornate):
        return set()
    named = getattr(fmt, "fase", None)
    out: set[str] = set()
    if fmt.dopo or fmt.tagli or named:
        out.add("first_phase")
    if fmt.dopo:
        out.add("after")
    if named:
        out.add("phase_name")
    if str(rem.get("source") or "") == "calendario+formato":
        out.add("calendar_games")
    return out


def is_filled(value: Any) -> bool:
    return value is not None and value != "" and value is not False


def _remaining_kind(rem: dict[str, Any] | None) -> str:
    if not rem:
        return "giornate_nd"
    if rem.get("phase") == "knockout":
        return "giornate_fase_finale"
    if rem.get("games") is None:
        return "giornate_nd"
    return "giornate_esatte" if rem.get("exact") else "giornate_circa"


def field_counts(rows: list[dict[str, Any]], evaluations: dict[int, dict[str, Any]] | None = None) -> dict[str, int]:
    """Numero di gare (o di casi) per voce. Le voci a zero si scrivono lo stesso: si vede subito cosa manca."""
    c: Counter[str] = Counter()
    keys = [
        "gare",
        "fine_campionato",
        "stato_squadre",
        "turnover",
        "pausa_invernale",
        "ravvicinata",
        "penalita",
        "titolari_nd",
        "titolari_noti",
        "meteo",
        "movimento_quote",
        "tipo_partita",
        "tipo_partita_vuoto",
        "forma_completa",
        "forza",
        "cornici",
        "gol_forma",
        "pt_forma",
    ]
    for k in keys:
        c[k] += 0
    for r in rows:
        c["gare"] += 1
        se = r.get("season_end")
        if se and se.get("code") == "fase_finale":
            c["fase_finale"] += 1  # 05/12/2026 sera (prompt I): fasi finali e playoff, contate a parte
        elif se:
            c["fine_campionato"] += 1
            for side in ("home", "away"):
                if se.get(side):
                    c["stato_squadre"] += 1
                    c[f"stato_{(se.get(side) or {}).get('status') or 'nd'}"] += 1
            for a in se.get("alerts") or []:
                c[f"avviso_{a.get('code')}"] += 1
        if r.get("turnover") or any((a or {}).get("code") == "turnover" for a in ((se or {}).get("alerts") or [])):
            c["turnover"] += 1
        rem = r.get("remaining") or {}
        c[_remaining_kind(rem.get("home"))] += 1
        # 17/12/2026: ogni campo del blocco giornate per lato, presente / atteso / mancante. Il confronto tra due giorni
        # diversi cambia con le gare del giorno (16/12 Saudi Division 1 = 5 gare su 13, 17/12 nessuna): «mancante»
        # invece e' un errore su quella gara, qualunque sia il giorno
        for side, label in _SIDES:
            v = rem.get(side) or {}
            expected = remaining_expected(r.get("country"), r.get("league"), v)
            for f in REMAINING_FIELDS:
                filled = is_filled(v.get(f))
                c[f"giornate_{f}_{label}"] += 1 if filled else 0
                c[f"giornate_{f}_{label}_attesi"] += 1 if f in expected else 0
                c[f"giornate_{f}_{label}_mancanti"] += 1 if f in expected and not filled else 0
        if any((rem.get(s) or {}).get("break_until") for s in ("home", "away")):
            c["pausa_invernale"] += 1
        if r.get("close_games"):
            c["ravvicinata"] += 1
        if r.get("penalties"):
            c["penalita"] += 1
        squads = r.get("squads") or {}
        for side in ("home", "away"):
            s = squads.get(side) or {}
            if s:
                c["titolari_nd" if s.get("missing_starters") is None else "titolari_noti"] += 1
        if r.get("weather"):
            c["meteo"] += 1
        if r.get("odds_move"):
            c["movimento_quote"] += 1
        c["tipo_partita" if r.get("match_type") else "tipo_partita_vuoto"] += 1
        blocks = r.get("blocks") or {}
        if all((blocks.get(b) or {}).get("enough") for b in _BLOCKS):
            c["forma_completa"] += 1
        for b in _BLOCKS:
            blk = blocks.get(b) or {}
            if blk.get("strength_level"):
                c["forza"] += 1
            for g in blk.get("results") or []:
                if g.get("ht_outcome") and g.get("ft_outcome") and g["ht_outcome"] != g["ft_outcome"]:
                    c["cornici"] += 1
        if r.get("goal_form"):
            c["gol_forma"] += 1
        if r.get("pt_form"):
            c["pt_forma"] += 1
        c[f"affidabilita_{(r.get('reliability') or {}).get('level') or 'nd'}"] += 1
        ev = (evaluations or {}).get(r.get("today_fixture_id")) or r.get("evaluation") or {}
        for s in ev.get("signs") or []:
            c[f"segno_{s.get('state')}"] += 1
            for reason in s.get("reasons") or []:
                c[f"motivo_{reason.get('code')}"] += 1
            for note in s.get("notes") or []:
                c[f"nota_{(note.get('code') if isinstance(note, dict) else None) or 'avviso'}"] += 1
    return dict(sorted(c.items()))


def compare(before: dict[str, int], after: dict[str, int]) -> dict[str, Any]:
    """Voci scese, salite e uguali tra due conteggi della stessa giornata.

    17/12/2026 (Giovanni: «il controllo non puo' passare con campi vuoti»): «superato» solo se nessuna voce e' scesa,
    nessuna voce di prima manca dopo e nessun campo atteso e' vuoto («mancanti» > 0)."""
    down = {k: (before[k], after.get(k, 0)) for k in before if after.get(k, 0) < before[k]}
    up = {k: (before.get(k, 0), after[k]) for k in after if after[k] > before.get(k, 0)}
    gone = sorted(k for k in before if k not in after)
    missing = {k: v for k, v in after.items() if k.endswith("_mancanti") and v}
    return {
        "scese": down,
        "salite": up,
        "uguali": sorted(k for k in before if after.get(k, 0) == before[k]),
        "sparite": gone,
        "mancanti": missing,
        "superato": not down and not gone and not missing,
    }


__all__ = ["REMAINING_FIELDS", "compare", "field_counts", "remaining_expected"]
