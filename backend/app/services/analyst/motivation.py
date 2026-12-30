"""Avvisi di calendario e motivazione nella testata del Diario (capitolato di Giovanni del 24/11/2026, modifica 17).

Solo informazione: non cambiano nessuno stato dei segni.

A · gara ravvicinata: una delle due squadre ha giocato da 2 giorni o meno, rigioca entro 2 giorni o ha gia'
    2 gare negli ultimi 7 giorni (calendario con le coppe).
B · fine campionato: quando a una delle due squadre restano 8 gare o meno. Per ogni squadra il primo stato vero:
    "posizione decisa" (la posizione migliore e la peggiore ancora possibili stanno nella stessa fascia: titolo,
    coppe/promozione/play-off, centro, zona pericolo; a pari punti la posizione resta aperta, salvo il Brasile
    dove lo spareggio e' per vittorie), "in lotta per ..." (puo' ancora raggiungere i punti della posizione
    dell'obiettivo), "in lotta per la salvezza" (ha 3 x gare che restano punti o meno sopra la prima posizione
    della zona pericolo), "senza obiettivi". Le fasce vengono dalla descrizione delle posizioni del fornitore;
    senza descrizione: "motivazione n.d.".
C · avvisi "pietra" con il testo esatto del capitolato (P27, casa motivata, ipotesi 2, gara senza motivazioni,
    possibile turnover).
"""

from __future__ import annotations

from typing import Any

LAST_ROUNDS = 8
MIDDLE_NONE_GAP = 6  # 26/11/2026: centro deciso a piu' di 6 punti da entrambe le zone = "senza obiettivi" (None = regola del 24/11)
CLOSE_DAYS = 2
CUP_TURNOVER_DAYS = 4

ZONE_TITLE = "titolo"
ZONE_GOAL = "obiettivo"
ZONE_MIDDLE = "centro"
ZONE_DANGER = "pericolo"

_DANGER_WORDS = ("relegat", "play-out", "playout", "play out", "abstieg", "descenso", "rebaixamento", "retroced")
_GOAL_WORDS = (
    "champions", "europa", "conference", "libertadores", "sudamericana", "promotion", "promoted", "play-off", "playoff",
    "play off", "qualification", "qualif", "final series", "championship round", "cup", "promozione", "ascenso",
)

STATUS_DECIDED = "decisa"
STATUS_GOAL = "lotta"
STATUS_SAFETY = "salvezza"
STATUS_NONE = "senza"


def zone_of(description: str | None) -> str:
    d = (description or "").lower()
    if any(w in d for w in _DANGER_WORDS):
        return ZONE_DANGER
    if any(w in d for w in _GOAL_WORDS):
        return ZONE_GOAL
    return ZONE_MIDDLE


_CUP_WORDS = ("champions", "europa", "conference", "libertadores", "sudamericana", "concacaf", "afc", "caf ")


def goal_words(description: str | None, *, top: bool = False, europe: bool = True) -> str:
    """Parole della zona alta. Dal 05/12/2026 sera (Giovanni, prompt C): «=...» sono parole gia' scritte dalla
    tabella dei formati; nelle massime serie mai «promozione» («Promotion - Champions League» del fornitore e'
    la zona coppe europee)."""
    raw = description or ""
    if raw.startswith("="):
        return raw[1:]
    d = raw.lower()
    cups = "la zona coppe europee" if europe else "la zona coppe"
    if any(w in d for w in _CUP_WORDS):
        return cups
    if "play" in d:
        return "i play-off"
    if "promot" in d or "promozione" in d or "ascenso" in d:
        return cups if top else "la promozione"
    return cups


def fasce(zones: dict[str, Any] | None, teams: int) -> list[str] | None:
    """Fascia di ogni posizione (indice 0 = 1ª). None se mancano le descrizioni."""
    if not zones or teams < 2:
        return None
    out = []
    for rank in range(1, teams + 1):
        if rank == 1:
            out.append(ZONE_TITLE)
            continue
        out.append(zone_of(zones.get(str(rank))))
    if ZONE_GOAL not in out and ZONE_DANGER not in out:
        return None  # nessuna descrizione utile: non si inventa
    return out


def fasce_from_format(zone: tuple[tuple[Any, ...], ...] | None, teams: int, *, europe: bool) -> tuple[list[str], dict[str, str]] | None:
    """Fasce e parole dalla tabella dei formati (05/12/2026 sera, prompt A): None se la tabella non ha le zone."""
    from app.services.analyst.formats import DANGER_KINDS, zone_ranks, zone_words

    if not zone or teams < 2:
        return None
    ranks = zone_ranks(zone, teams)
    out, words = [], {}
    for rank in range(1, teams + 1):
        kind, custom = ranks.get(rank, (None, None))
        if kind == "titolo":
            out.append(ZONE_TITLE)
        elif kind in DANGER_KINDS:
            out.append(ZONE_DANGER)
        elif kind is not None:
            out.append(ZONE_GOAL)
        else:
            out.append(ZONE_MIDDLE)
        if kind is not None:
            words[str(rank)] = "=" + zone_words(kind, europe=europe, custom=custom)
    if ZONE_GOAL not in out and ZONE_DANGER not in out and ZONE_TITLE not in out:
        return None
    return out, words


RESERVE_TEXT = "squadra riserva: non può salire"


def reserve_slide(zones: list[str], descriptions: dict[str, Any], table: list[dict[str, Any]]) -> tuple[list[str], dict[str, Any], set[int]]:
    """Regola del CF del 19/12/2026: le squadre riserva non entrano mai nelle zone di promozione ne' di play-off; quei
    posti scorrono alla prima squadra non riserva (il posto passa alla successiva, come fanno le federazioni). Nelle
    zone di retrocessione le riserve restano. Le riserve si riconoscono dal nome (app.services.reserve_teams).

    Si fa sulla classifica alla data: la posizione della riserva e' quella di oggi. Restituisce le fasce, le parole
    spostate con le loro zone e gli id delle riserve."""
    from app.services.reserve_teams import is_reserve_team

    by_rank = {int(t["rank"]): t for t in table}
    reserve_ranks = {r for r, t in by_rank.items() if is_reserve_team(t.get("team"))}
    reserve_ids = {int(by_rank[r]["team_id"]) for r in reserve_ranks}
    if not reserve_ranks:
        return zones, descriptions, reserve_ids
    queue = [(z, descriptions.get(str(i + 1))) for i, z in enumerate(zones) if z in (ZONE_TITLE, ZONE_GOAL)]
    out: list[str] = []
    words: dict[str, Any] = {}
    for rank in range(1, len(zones) + 1):
        z, d = zones[rank - 1], descriptions.get(str(rank))
        if z == ZONE_DANGER:
            out.append(z)
        elif rank in reserve_ranks:
            out.append(ZONE_MIDDLE)
            continue
        elif queue:
            z, d = queue.pop(0)
            out.append(z)
        else:
            out.append(ZONE_MIDDLE)
            if zones[rank - 1] in (ZONE_TITLE, ZONE_GOAL):
                continue
        if d is not None:
            words[str(rank)] = d
    return out, words, reserve_ids


def _can_reach(points: int, left: int, target_points: int) -> bool:
    return points + 3 * left >= target_points


def _best_worst(team_id: int, table: list[dict[str, Any]], left: dict[int, int], wins_tiebreak: bool) -> tuple[int, int] | None:
    """Posizione migliore e peggiore ancora possibili con i punti e le gare che restano."""
    me = next((r for r in table if int(r["team_id"]) == int(team_id)), None)
    if me is None or int(team_id) not in left:
        return None
    p, w, r = int(me["points"]), int(me.get("won") or 0), int(left[int(team_id)])
    others = [t for t in table if int(t["team_id"]) != int(team_id)]
    ahead = 0
    for t in others:
        pt = int(t["points"])
        if pt > p + 3 * r or (wins_tiebreak and pt == p + 3 * r and int(t.get("won") or 0) > w + r):
            ahead += 1
    can_pass = 0
    for t in others:
        rt = int(left.get(int(t["team_id"]), 0))
        top = int(t["points"]) + 3 * rt
        if top > p or (top == p and (not wins_tiebreak or int(t.get("won") or 0) + rt >= w)):
            can_pass += 1
    n = len(table)
    return min(ahead + 1, n), min(can_pass + 1, n)


def cut_status(team_id: int, table: list[dict[str, Any]], left: dict[int, int], cuts: tuple[int, ...], *, wins_tiebreak: bool = False) -> dict[str, Any] | None:
    """Prompt H (05/12/2026 sera): nei campionati che si dividono in gruppi, fino alla fine della prima fase lo stato
    si calcola sul taglio: «in lotta per le prime 6 (2 punti sopra la 7ª)», «già nelle prime 6», «fuori dalle prime 6».
    Con piu' tagli (Galles 6 e 10, Grecia 4 e 8) conta il primo dove la squadra e' ancora in lotta."""
    bw = _best_worst(team_id, table, left, wins_tiebreak)
    if bw is None or not cuts:
        return None
    best, worst = bw
    me = next(r for r in table if int(r["team_id"]) == int(team_id))
    p, rank = int(me["points"]), int(me["rank"])
    by_rank = {int(t["rank"]): t for t in table}
    base = {"best": best, "worst": worst, "rank": rank}
    for cut in sorted(cuts):
        if best <= cut < worst:
            if rank <= cut:
                nxt = by_rank.get(cut + 1)
                dist = f"{p - int(nxt['points'])} punti sopra la {cut + 1}ª" if nxt is not None else "dentro"
            else:
                last = by_rank.get(cut)
                dist = f"{int(last['points']) - p} punti sotto la {cut}ª" if last is not None else "fuori"
            return {**base, "status": STATUS_GOAL, "text": f"in lotta per le prime {cut} ({dist})"}
    inside = [c for c in sorted(cuts) if worst <= c]
    outside = [c for c in sorted(cuts) if best > c]
    if outside and inside:
        text = f"fuori dalle prime {outside[-1]}, già nelle prime {inside[0]}"
    elif inside:
        text = f"già nelle prime {inside[0]}"
    else:
        text = f"fuori dalle prime {outside[-1]}"
    return {**base, "status": STATUS_DECIDED, "text": text}


def team_status(
    team_id: int,
    table: list[dict[str, Any]],
    left: dict[int, int],
    zones: list[str],
    *,
    descriptions: dict[str, Any],
    wins_tiebreak: bool = False,
    middle_none_gap: int | None = MIDDLE_NONE_GAP,
    top: bool = False,
    europe: bool = True,
) -> dict[str, Any] | None:
    """Stato di motivazione di una squadra con la classifica alla data (rank, points, won) e le gare che restano."""
    # posizione migliore (davanti solo chi non si puo' piu' prendere) e peggiore (dietro solo chi non ci arriva piu')
    bw = _best_worst(team_id, table, left, wins_tiebreak)
    if bw is None:
        return None
    me = next(r for r in table if int(r["team_id"]) == int(team_id))
    p, r = int(me["points"]), int(left[int(team_id)])
    n = len(zones)
    best, worst = min(bw[0], n), min(bw[1], n)
    by_rank = {int(t["rank"]): t for t in table}
    rank = int(me["rank"])
    goal_ranks = [i + 1 for i, z in enumerate(zones) if z == ZONE_GOAL] or [1]
    danger_ranks = [i + 1 for i, z in enumerate(zones) if z == ZONE_DANGER]
    goal_holder = by_rank.get(max(goal_ranks))
    danger_holder = by_rank.get(min(danger_ranks)) if danger_ranks else None
    gap_goal = int(goal_holder["points"]) - p if goal_holder is not None else None
    gap_danger = p - int(danger_holder["points"]) if danger_holder is not None else None
    if zones[best - 1] == zones[worst - 1]:
        zone = zones[best - 1]
        # 26/11/2026 (Giovanni): il centro classifica deciso conta come "senza obiettivi" se la squadra e' a piu'
        # di 6 punti sia dalla zona Europa/promozione sia dalla zona retrocessione/playout
        if (
            middle_none_gap is not None
            and zone == ZONE_MIDDLE
            and gap_goal is not None
            and gap_danger is not None
            and gap_goal > middle_none_gap
            and gap_danger > middle_none_gap
        ):
            words = goal_words(descriptions.get(str(max(goal_ranks))), top=top, europe=europe)
            return {
                "status": STATUS_NONE,
                "text": f"senza obiettivi (centro classifica deciso: {gap_goal} punti sotto {words}, {gap_danger} sopra la zona retrocessione)",
                "best": best,
                "worst": worst,
                "rank": rank,
            }
        if zone == ZONE_DANGER:
            what = "retrocessa"
        elif best == worst:
            what = "campione" if best == 1 else f"{best}ª"
        elif zone == ZONE_GOAL:
            what = "obiettivo raggiunto"
        else:
            what = "centro classifica"
        return {"status": STATUS_DECIDED, "text": f"posizione decisa ({what})", "best": best, "worst": worst, "rank": rank}
    # in lotta per un obiettivo: la miglior posizione d'obiettivo ancora raggiungibile
    goal_ranks = [i + 1 for i, z in enumerate(zones) if z in (ZONE_TITLE, ZONE_GOAL)]
    for gr in goal_ranks:
        holder = by_rank.get(gr)
        if holder is None or not _can_reach(p, r, int(holder["points"])):
            continue
        if gr == 1 and zones[0] == ZONE_TITLE:
            words = "il titolo"
            dist = "in vetta" if rank == 1 else f"{int(holder['points']) - p} punti sotto la vetta"
        else:
            words = goal_words(descriptions.get(str(gr)), top=top, europe=europe)
            dist = "dentro la zona" if rank <= gr else f"{int(holder['points']) - p} punti sotto {words}"
        return {"status": STATUS_GOAL, "text": f"in lotta per {words} ({dist})", "best": best, "worst": worst, "rank": rank}
    danger_ranks = [i + 1 for i, z in enumerate(zones) if z == ZONE_DANGER]
    if danger_ranks:
        first = by_rank.get(min(danger_ranks))
        if first is not None:
            margin = p - int(first["points"])
            if margin <= 3 * r:
                dist = f"{margin} punti sopra la zona" if rank < min(danger_ranks) else "dentro la zona"
                return {"status": STATUS_SAFETY, "text": f"in lotta per la salvezza ({dist})", "best": best, "worst": worst, "rank": rank}
    bits = []
    goal_last = by_rank.get(max(goal_ranks)) if goal_ranks else None
    if goal_last is not None and len(goal_ranks) > 1:
        bits.append(f"{int(goal_last['points']) - p} punti sotto {goal_words(descriptions.get(str(max(goal_ranks))), top=top, europe=europe)}")
    if danger_ranks:
        first = by_rank.get(min(danger_ranks))
        if first is not None:
            bits.append(f"{p - int(first['points'])} sopra la zona retrocessione")
    return {"status": STATUS_NONE, "text": "senza obiettivi" + (f" ({', '.join(bits)})" if bits else ""), "best": best, "worst": worst, "rank": rank}


def _competition(g: dict[str, Any]) -> str:
    return "campionato" if g.get("league_match") else (g.get("competition") or "altra competizione")


def close_games(home: str, away: str, schedule: dict[str, Any] | None) -> dict[str, Any] | None:
    """A · gara ravvicinata (None se non scatta o se il calendario manca)."""
    if not schedule:
        return None
    lines = []
    for name, s in ((home, schedule.get("home")), (away, schedule.get("away"))):
        if not s:
            continue
        bits = []
        last, nxt = s.get("last"), s.get("next")
        if last and last.get("days") is not None and last["days"] <= CLOSE_DAYS:
            bits.append(f"ha giocato {last['days']} giorni fa ({_competition(last)})")
        if int(s.get("games_7") or 0) >= 2:
            bits.append(f"ha {s['games_7']} gare in 7 giorni")
        if nxt and nxt.get("days") is not None and nxt["days"] <= CLOSE_DAYS:
            bits.append(f"gioca di nuovo tra {nxt['days']} giorni ({_competition(nxt)})")
        if bits:
            lines.append(f"{name} " + " e ".join(bits))
    if not lines:
        return None
    return {"code": "ravvicinata", "label": "⚠ gara ravvicinata", "text": " · ".join(lines)}


def motivation_alerts(
    *,
    home: str,
    away: str,
    home_status: dict[str, Any] | None,
    away_status: dict[str, Any] | None,
    remaining: dict[str, Any] | None,
    favorite: str | None,
    schedule: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """C · avvisi pietra (solo con il badge B acceso e le due motivazioni note)."""
    if not home_status or not away_status:
        return []
    out: list[dict[str, Any]] = []
    fighting = (STATUS_GOAL, STATUS_SAFETY)
    hs, as_ = home_status["status"], away_status["status"]
    fav_s = hs if favorite == "home" else as_ if favorite == "away" else None
    other_s = as_ if favorite == "home" else hs if favorite == "away" else None
    if fav_s == STATUS_DECIDED and other_s in fighting:
        out.append(
            {
                "code": "p27",
                "text": "⚠ P27 · favorita senza nulla da giocarsi contro una squadra in lotta: non giocare la favorita, né secca né in doppia chance (storico −9,4% secca, −7,1% doppia chance)",
            }
        )
    elif fav_s == STATUS_NONE and other_s in fighting:
        # 26/11/2026 (Giovanni): conta anche la favorita "senza obiettivi", tenuta distinta nel resoconto
        out.append(
            {
                "code": "p27_senza",
                "text": "⚠ P27 · favorita senza obiettivi contro una squadra in lotta: non giocare la favorita, né secca né in doppia chance",
            }
        )
    if hs in fighting and as_ == STATUS_NONE:
        out.append({"code": "casa_motivata", "text": "⚠ casa motivata, ma il book lo sa già: l'1 non rende (storico −5,2%)"})
    if hs == STATUS_NONE and as_ in fighting:
        out.append({"code": "ipotesi_2", "text": "⚠ non giocare 1 né 1X · ipotesi in prova: 2 (storico +8,9%, non provata)"})
    if hs in (STATUS_NONE, STATUS_DECIDED) and as_ in (STATUS_NONE, STATUS_DECIDED):
        out.append({"code": "senza_motivazioni", "text": "⚠ gara senza motivazioni: risultato poco prevedibile, la X rende meno della quota (storico −9,0%)"})
    # dal 05/12/2026 il turnover non e' piu' qui: vale in ogni giornata (turnover_alert)
    return out


def turnover_alert(home: str, away: str, schedule: dict[str, Any] | None) -> dict[str, Any] | None:
    """Possibile turnover: la squadra gioca una coppa entro 4 giorni (correttivi del 04/12/2026, prompt 1: in OGNI
    giornata, non solo nella fase finale del campionato). None se non scatta o se il calendario manca."""
    names, lines = [], []
    for name, side in ((home, "home"), (away, "away")):
        nxt = ((schedule or {}).get(side) or {}).get("next") or {}
        if nxt and not nxt.get("league_match") and nxt.get("days") is not None and nxt["days"] <= CUP_TURNOVER_DAYS:
            names.append(name)
            lines.append(f"{name} gioca {nxt.get('competition') or 'una coppa'} tra {nxt['days']} giorni")
    if not names:
        return None
    return {"code": "turnover", "label": f"⚠ turnover: {' e '.join(names)}", "text": "⚠ possibile turnover: " + " · ".join(lines)}


def _team_text(name: str, st: dict[str, Any]) -> str:
    """«Huachipato: senza obiettivi (12ª, può finire tra 10ª e 13ª)» (05/12/2026 sera, prompt A)."""
    rank, best, worst = st.get("rank"), st.get("best"), st.get("worst")
    if rank is None or (best == worst and f"({rank}ª)" in st["text"]):
        return f"{name}: {st['text']}"
    where = f"{rank}ª" if best == worst or best is None else f"{rank}ª, può finire tra {best}ª e {worst}ª"
    return f"{name}: {st['text']} ({where})"


def two_phases(fmt: Any) -> bool:
    """La stagione continua dopo la prima fase: li' il badge dice «della prima fase»."""
    return fmt is not None and bool(getattr(fmt, "tagli", None) or getattr(fmt, "dopo", None) or getattr(fmt, "fase", None))


def below_half(remaining: dict[str, Any] | None, fmt: Any) -> bool:
    """Giocata meno di meta' della stagione (30/12/2026, punto 2): mai «fine campionato». Solo campionati a una fase."""
    if two_phases(fmt):
        return False
    for side in ("home", "away"):
        x = (remaining or {}).get(side) or {}
        total, left = x.get("season_games"), x.get("games")
        if total and left is not None and not x.get("phase") and (int(total) - int(left)) * 2 < int(total):
            return True
    return False


def end_of_season(
    *,
    home_id: int,
    away_id: int,
    home: str,
    away: str,
    remaining: dict[str, Any] | None,
    table: list[dict[str, Any]],
    left: dict[int, int] | None,
    zones_row: dict[str, Any] | None,
    country: str | None,
    favorite: str | None,
    schedule: dict[str, Any] | None,
    fmt: Any = None,
    top: bool = False,
    phase: str | None = None,
    phase_zone: tuple[tuple[Any, ...], ...] | None = None,
) -> dict[str, Any] | None:
    """B + C. None se a nessuna delle due squadre restano 8 gare o meno.

    Dal 05/12/2026 (risposte di Giovanni ai correttivi): con il conteggio "circa" escono solo l'etichetta e lo stato
    delle squadre, nessun avviso; P27, ipotesi 2, "gara senza motivazioni" e "casa motivata" solo con il conteggio
    esatto dal calendario ufficiale. Il turnover e' fuori da qui (turnover_alert, in ogni giornata).

    Dal 05/12/2026 sera (prompt A, C, H): zone dalla tabella dei formati (poi dal fornitore); nei campionati a gruppi
    fino alla fine della prima fase lo stato e' sul taglio (nessun avviso pietra: valgono per la fine della stagione);
    nei gruppi della seconda fase la classifica e' quella del gruppo; mai «motivazione n.d.» senza il motivo."""
    from app.services.analyst.formats import EUROPE, _norm

    rh, ra = (remaining or {}).get("home"), (remaining or {}).get("away")
    games = [x["games"] for x in (rh, ra) if x and not x.get("phase") and x.get("games") is not None]
    if not games or min(games) > LAST_ROUNDS:
        return None
    if fmt is not None and not getattr(fmt, "verificato", True):
        return None  # 30/12/2026: riga dei formati ancora da verificare, nessun «fine campionato»
    if below_half(remaining, fmt):
        return None
    n = (rh or {}).get("games") if rh and rh.get("games") is not None else min(games)
    exact = all(x.get("exact") for x in (rh, ra) if x)
    first_phase = bool(fmt is not None and fmt.tagli and any((x or {}).get("first_phase") for x in (rh, ra)))
    # 06/12/2026 (punto 2): fase con un nome nella tabella dei formati (Malta «fase di apertura»)
    named = getattr(fmt, "fase", None) if fmt is not None and any((x or {}).get("phase_name") for x in (rh, ra)) else None
    of_phase = f" della {named}" if named else " della prima fase" if first_phase else ""
    if exact and n == 1 and (rh or {}).get("season_games"):
        label = f"⚑ ultima giornata{of_phase} · {rh['season_games']} di {rh['season_games']}"
    elif exact:
        label = f"⚑ ultima giornata{of_phase}" if n == 1 else f"⚑ ultime {n} giornate{of_phase}"
    else:
        label = f"⚑ ultime circa {n} giornate{of_phase}"
    base: dict[str, Any] = {"code": "fine", "label": label, "home": None, "away": None, "exact": exact, "alerts": []}
    if first_phase:
        base["first_phase"] = True
    if named:
        # la stagione continua dopo questa fase: niente stato delle squadre sulle zone finali e niente pietre (P27)
        base["phase_name"] = named
        return {**base, "text": f"fine della {named}: la stagione continua, stato delle squadre e P27 non si calcolano"}
    if not left:
        return {**base, "text": "motivazione n.d.: gare che restano non note per tutte le squadre del campionato (calendario incompleto)"}
    brazil = (country or "").strip().lower() == "brazil"
    europe = fmt.europe if fmt is not None else _norm(country) in EUROPE
    if first_phase:
        hs = cut_status(home_id, table, left, fmt.tagli, wins_tiebreak=brazil)
        as_ = cut_status(away_id, table, left, fmt.tagli, wins_tiebreak=brazil)
        text = " · ".join(_team_text(name, st) for name, st in ((home, hs), (away, as_)) if st) or "motivazione n.d.: squadre non trovate nella classifica"
        if fmt.dimezzati:
            text += " · punti dimezzati alla divisione"
        return {**base, "text": text, "home": hs, "away": as_}
    built = None
    if phase_zone:
        built = fasce_from_format(phase_zone, len(table), europe=europe)
    elif fmt is not None and fmt.zone and not phase:
        built = fasce_from_format(fmt.zone, len(table), europe=europe)
    if built is None and (zones_row or {}).get("status") == "ok" and (zones_row or {}).get("teams") == len(table):
        provider = fasce((zones_row or {}).get("zones"), len(table))
        if provider is not None:
            built = (provider, (zones_row or {}).get("zones") or {})
    if built is None:
        if fmt is not None and fmt.tabella_annuale:
            reason = fmt.tabella_annuale
        elif phase:
            reason = f"zone del gruppo «{phase}» non note (tabella dei formati da completare)"
        elif fmt is not None:
            reason = "zone della classifica non note: il fornitore non le dà e la tabella dei formati non le ha ancora"
        else:
            reason = "zone della classifica non note: il fornitore non le dà e il campionato non è nella tabella dei formati"
        return {**base, "text": f"motivazione n.d.: {reason}"}
    zones, desc = built
    # 19/12/2026 (CF): le zone di promozione e play-off saltano le squadre riserva
    zones, desc, reserves = reserve_slide(zones, desc, table)

    def _status(team_id: int) -> dict[str, Any] | None:
        if team_id not in reserves:
            return team_status(team_id, table, left, zones, descriptions=desc, wins_tiebreak=brazil, top=top, europe=europe)
        # la riserva non puo' salire: per lei contano solo le zone di retrocessione
        only_danger = [ZONE_DANGER if z == ZONE_DANGER else ZONE_MIDDLE for z in zones]
        st = team_status(team_id, table, left, only_danger, descriptions=desc, wins_tiebreak=brazil, middle_none_gap=None, top=top, europe=europe)
        return {**st, "text": f"{RESERVE_TEXT} · {st['text']}", "reserve": True} if st else st

    hs = _status(int(home_id))
    as_ = _status(int(away_id))
    text = " · ".join(_team_text(name, st) for name, st in ((home, hs), (away, as_)) if st) or "motivazione n.d.: squadre non trovate nella classifica"
    if fmt is not None and fmt.tabella_annuale:
        text += f" · {fmt.tabella_annuale}"
    return {
        **base,
        "text": text,
        "home": hs,
        "away": as_,
        "alerts": motivation_alerts(home=home, away=away, home_status=hs, away_status=as_, remaining=remaining, favorite=favorite, schedule=schedule) if exact else [],
    }
