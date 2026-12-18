"""Forma alla data della gara per il Diario analisi (documento "Modifiche" di Giovanni, 09/11/2026).

- Solo gare della stagione in corso, dello stesso campionato, in ordine di data: mai la stagione passata
  (prima le ultime gare arrivavano dalla fotografia del calcolo Cecchino, che a inizio stagione completa
  apposta con la stagione precedente: 19 gare su 427 nel Diario).
- Numero +/- sotto ogni risultato: punti dell'avversaria meno quelli della squadra, alla data di quella gara
  e a parita' di partite: Diff = ARROTONDA(Pa - Ps x Ga / Gs; 0). Partite uguali: Pa - Ps. Gs = 0: Pa - Ps.
  Da +3 avversaria piu' forte (cornice e grassetto), da -3 piu' debole, in mezzo alla pari.
- La classifica alla data si rifa' con le sole gare del campionato giocate prima (3 punti vittoria, 1 pari).
  Due eccezioni, per non mescolare tornei diversi: Apertura e Clausura (stessa "stagione" del fornitore in
  Messico, Colombia, Paraguay...) hanno classifiche separate; le gare a eliminazione diretta (quarti,
  semifinali, finali, play-off) non danno punti in classifica ma restano nella forma.
- Forza media = media dei +/- delle gare mostrate, una cifra decimale.
- Segni: quante volte e' uscito X PT, Under 1,5 PT, X, Under 2,5, Under 3,5 nelle gare mostrate.
- "Forma da gol": gol del finale nelle gare in casa della squadra di casa e fuori dell'ospite (fino a 5 per
  parte); sopra 2,7 a partita compare un avviso arancione su Under 2,5 e Under 1,5 PT. Solo un avviso.

Dal 18/11/2026 (documento "Errori, modifiche, migliorie" di Giovanni):
- tutto (forma, classifica, forza) si calcola con le sole gare finite PRIMA del calcio d'inizio, anche aprendo
  un giorno passato: la classifica del riquadro e le posizioni accanto ai nomi sono quelle alla data;
- controllo dei dati della squadra: due gare a meno di 12 ore, oppure piu' gare di campionato della mediana + 4.
  Succede quando il fornitore da' lo stesso codice a due squadre diverse (Rosario, Costa Rica: due gare il
  1° novembre alle 19:00). Queste gare si tolgono da tutto il tool;
- gare che mancano alla fine del campionato: esatte se nel nostro archivio c'e' il calendario, altrimenti
  stima con la lunghezza della stagione precedente; "fase finale" nelle gare a eliminazione diretta;
- il numero +/- e la forza media sono in PUNTI A PARTITA (Pa/Ga - Ps/Gs): la differenza in punti cresceva con
  le giornate (estremi da +-24 a giugno a +-48 a novembre). Soglia +-0,3, confermata sullo storico (108.488
  gare: 36% piu' forti, 28% pari, 36% piu' deboli, come la vecchia regola +-3 punti a 35/30/35);
- riquadro primo tempo con la media delle due squadre; sopra 1,5 gol PT a gara avviso su Under 1,5 PT e X PT.
"""

from __future__ import annotations

import re

from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from statistics import median
from typing import Any

STRONG_DIFF = 3  # da +3 avversaria piu' forte di almeno una vittoria; da -3 piu' debole
SAME_DAY_GAP = timedelta(hours=12)  # due gare della stessa squadra piu' vicine di cosi': dati sbagliati
OVER_MEDIAN_GAMES = 4  # gare di campionato oltre la mediana del campionato + 4: dati sbagliati
CALENDAR_AHEAD = timedelta(days=3)  # calendario "noto" se nell'archivio ci sono gare da giocare oltre 3 giorni
GOAL_FORM_THRESHOLD = 2.7  # "sopra 2,7" gol a partita
GOAL_FORM_MARKETS = ("UNDER_2_5", "UNDER_PT_1_5")
_TOURNAMENTS = ("apertura", "clausura")
_KNOCKOUT_WORDS = ("final", "round of", "play-off", "playoff", "play off", "knockout", "1/8", "1/4", "1/2")
_EPOCH = datetime.min.replace(tzinfo=timezone.utc)


def excel_round(value: Fraction | float, digits: int = 0) -> Decimal:
    """ARROTONDA di Excel: la meta' si arrotonda lontano dallo zero (round() di Python va al pari)."""
    if isinstance(value, Fraction):
        exact = Decimal(value.numerator) / Decimal(value.denominator)
    else:
        exact = Decimal(str(value))
    return exact.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)


def points_diff(pa: int, ga: int, ps: int, gs: int) -> int:
    """Differenza punti avversaria - squadra a parita' di partite (formula di Giovanni)."""
    if gs == 0 or ga == gs:
        return int(pa - ps)
    return int(excel_round(Fraction(pa) - Fraction(ps * ga, gs)))


def diff_level(diff: int | None) -> str | None:
    if diff is None:
        return None
    return "strong" if diff >= STRONG_DIFF else "weak" if diff <= -STRONG_DIFF else "even"


def tournament_of(round_name: str | None) -> str:
    r = (round_name or "").strip().lower()
    return next((t for t in _TOURNAMENTS if r.startswith(t)), "")


def is_knockout(round_name: str | None) -> bool:
    r = (round_name or "").strip().lower()
    return any(w in r for w in _KNOCKOUT_WORDS)


_PHASE_GROUP_WORDS = ("group", "quadrangular", "cuadrangular", "hexagonal", "octagonal")
# 19/12/2026: gironi della stagione regolare che il fornitore chiama «Group»: 1ª RFEF «Group 1 - 17», Turchia 2. Lig
# «2. Lig Red Group - 17». Non sono gruppi di una seconda fase: la classifica e le zone sono quelle della tabella.
_REGULAR_GROUP = re.compile(r"(?:\bgroup\s+(?:\d+|[ivx]+|[a-h])|\b(?:red|white|black|blue|green|yellow)\s+group)$", re.IGNORECASE)


def phase_group_of(round_name: str | None) -> str | None:
    """Gruppo della seconda fase dal nome del turno (05/12/2026 sera, prompt A): «Championship Group - 38» ->
    «Championship Group», «Clausura - Quadrangular - 5» -> «Clausura - Quadrangular». None per la stagione regolare."""
    r = (round_name or "").strip()
    if not r or is_knockout(r):
        return None
    head = re.sub(r"\s*-\s*\d+\s*$", "", r)
    if _REGULAR_GROUP.search(head):
        return None
    return head if any(w in head.lower() for w in _PHASE_GROUP_WORDS) else None


def _key(g: dict[str, Any]) -> tuple[datetime, int]:
    return (g["kickoff"] or _EPOCH, int(g["id"]))


@dataclass
class _Timeline:
    keys: list[tuple[datetime, int]] = field(default_factory=list)
    points: list[int] = field(default_factory=list)  # cumulati DOPO ogni gara


class LeagueSeason:
    """Le gare di un campionato in una stagione, per la classifica a una data qualsiasi.

    games: dizionari con id, kickoff, home, away, gh, ga (gol finali, None se non finita) e round."""

    def __init__(self, games: list[dict[str, Any]], season_length: dict[str, int] | None = None):
        self.games = sorted(games, key=_key)
        # gare di campionato per squadra nella stagione precedente, per torneo ("" / apertura / clausura)
        self.season_length: dict[str, int] = dict(season_length or {})
        # dal 05/12/2026: calendario ufficiale della stagione (SeasonCalendar) e id del fornitore delle squadre
        self.calendar: Any = None
        self.api_of: dict[int, int] = {}
        # dal 05/12/2026 sera: formato del campionato dalla tabella dei formati (formats.LeagueFormat)
        self.format: Any = None
        self._round_of: dict[int, str | None] = {int(g["id"]): g.get("round") for g in self.games}
        self.finished = [g for g in self.games if g["gh"] is not None and g["ga"] is not None]
        # gare di ogni squadra (in ordine di data): il sabato le partite del giorno sono centinaia
        self._by_team: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for g in self.games:
            self._by_team[int(g["home"])].append(g)
            self._by_team[int(g["away"])].append(g)
        # torneo della classifica di ogni gara: le gare a eliminazione prendono quello in corso
        self.table_of: dict[int, str] = {}
        self._lines: dict[tuple[str, int], _Timeline] = defaultdict(_Timeline)
        current = ""
        for g in self.finished:
            if is_knockout(g.get("round")):
                self.table_of[int(g["id"])] = current
                continue
            current = tournament_of(g.get("round"))
            self.table_of[int(g["id"])] = current
            for team, gf, gs in ((g["home"], g["gh"], g["ga"]), (g["away"], g["ga"], g["gh"])):
                line = self._lines[(current, int(team))]
                line.keys.append(_key(g))
                line.points.append((line.points[-1] if line.points else 0) + (3 if gf > gs else 1 if gf == gs else 0))

    def record_before(self, team: int, game: dict[str, Any]) -> tuple[int, int]:
        """Punti e partite della squadra prima di quella gara, nel torneo di quella gara."""
        line = self._lines.get((self.table_of.get(int(game["id"]), ""), int(team)))
        if line is None:
            return 0, 0
        n = bisect_left(line.keys, _key(game))
        return (line.points[n - 1] if n else 0), n

    def rank_at(self, team: int, game: dict[str, Any]) -> int | None:
        """Posizione della squadra alla data della gara, per punti nel torneo di quella gara (06/12/2026, punto 9c):
        1 + squadre con piu' punti prima della gara. None se la squadra non e' nella classifica."""
        table = self.table_of.get(int(game["id"]), "")
        teams = {t for (tb, t) in self._lines if tb == table}
        if int(team) not in teams:
            return None
        mine = self.record_before(team, game)[0]
        return 1 + sum(1 for t in teams if t != int(team) and self.record_before(t, game)[0] > mine)

    def diff(self, team: int, game: dict[str, Any]) -> int:
        opponent = game["away"] if game["home"] == team else game["home"]
        ps, gs = self.record_before(team, game)
        pa, ga = self.record_before(opponent, game)
        return points_diff(pa, ga, ps, gs)

    def diff_ppg(self, team: int, game: dict[str, Any]) -> float | None:
        """Come diff() ma in punti a partita (18/11/2026): confrontabile tra inizio e fine stagione."""
        opponent = game["away"] if game["home"] == team else game["home"]
        ps, gs = self.record_before(team, game)
        pa, ga = self.record_before(opponent, game)
        return ppg_diff(pa, ga, ps, gs)

    def recent(self, team: int, before: dict[str, Any], *, side: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
        """Ultime gare finite della squadra prima di "before" (side: "home", "away" o None = tutte), dalla piu' vecchia."""
        cutoff = _key(before)
        out = [
            g
            for g in self._by_team.get(int(team), [])
            if g["gh"] is not None
            and g["ga"] is not None
            and _key(g) < cutoff
            and int(g["id"]) != int(before["id"])
            and (side is None or (side == "home" and g["home"] == team) or (side == "away" and g["away"] == team))
        ]
        return out[-limit:]

    def missing_before(self, team: int, before: dict[str, Any], *, now: datetime, side: str | None = None) -> list[dict[str, Any]]:
        """Gare gia' passate (da piu' di 3 ore) ma senza risultato nel nostro archivio: le "ultime" potrebbero non essere davvero le ultime."""
        cutoff = _key(before)
        out = []
        for g in self._by_team.get(int(team), []):
            if g["gh"] is not None or g.get("void") or g["kickoff"] is None:
                continue
            if _key(g) >= cutoff or (now - g["kickoff"]).total_seconds() < 3 * 3600:
                continue
            if side is None or (side == "home" and g["home"] == team) or (side == "away" and g["away"] == team):
                out.append(g)
        return out

    def tournament_at(self, before: dict[str, Any]) -> str:
        """Torneo in corso alla data (Apertura, Clausura o ""): quello dell'ultima gara di classifica finita prima."""
        cutoff = _key(before)
        current = ""
        for g in self.finished:
            if _key(g) >= cutoff:
                break
            if not is_knockout(g.get("round")):
                current = tournament_of(g.get("round"))
        return current

    def table_games_before(self, before: dict[str, Any]) -> list[dict[str, Any]]:
        """Gare finite prima di "before" che contano per la classifica alla data: stesso torneo, niente eliminazione diretta."""
        cutoff = _key(before)
        tour = self.tournament_at(before)
        return [
            g
            for g in self.finished
            if _key(g) < cutoff
            and int(g["id"]) != int(before["id"])
            and not is_knockout(g.get("round"))
            and self.table_of.get(int(g["id"])) == tour
        ]

    def data_problems(self, team: int, before: dict[str, Any]) -> list[str]:
        """Segnali che i dati della squadra sono sbagliati (due squadre con lo stesso codice del fornitore)."""
        cutoff = _key(before)
        out: list[str] = []
        times = sorted(
            [g["kickoff"] for g in self._by_team.get(int(team), []) if g["gh"] is not None and g["kickoff"] and _key(g) < cutoff and int(g["id"]) != int(before["id"])]
            + ([before["kickoff"]] if before.get("kickoff") else [])
        )
        for a, b in zip(times, times[1:]):
            if b - a < SAME_DAY_GAP:
                out.append(f"due gare quasi nello stesso momento ({_day(a)} e {_day(b)})")
                break
        played: dict[int, int] = defaultdict(int)
        for g in self.table_games_before(before):
            played[int(g["home"])] += 1
            played[int(g["away"])] += 1
        if int(team) in played and len(played) >= 4:
            mid = median(played.values())
            if played[int(team)] > mid + OVER_MEDIAN_GAMES:
                out.append(f"{played[int(team)]} gare di campionato, le altre squadre una mediana di {mid:g}")
        return out

    def calendar_known(self, now: datetime) -> bool:
        return any(g["gh"] is None and not g.get("void") and g["kickoff"] and g["kickoff"] > now + CALENDAR_AHEAD for g in self.games)

    def remaining(self, team: int, before: dict[str, Any], *, now: datetime) -> dict[str, Any] | None:
        """Gare di campionato che mancano alla squadra, compresa questa.

        - gara a eliminazione diretta (quarti, semifinali, play-off): "fase finale", nessun numero;
        - dal 05/12/2026 (correttivi di Giovanni, prompt 10 e 2): con il calendario ufficiale della stagione
          (analyst_season_calendars) giornate totali per girone, giocate e rimaste; "esatto" solo se il calendario
          copre tutto il girone; pausa invernale se la prossima gara di campionato e' oltre 21 giorni;
        - senza calendario ufficiale: stima con la lunghezza della stagione precedente (o (squadre - 1) x 2), mai
          minore della giornata in corso: se la giornata in corso la supera, "giornate n.d." (games None).
          Mai piu' "stagione finita" da una stima (Giappone J1 "giornata 18 di 14")."""
        if is_knockout(self._round_of.get(int(before["id"]))):
            return self.knockout_view(before)
        api = self.api_of.get(int(team))
        if self.calendar and api is not None:
            view = self.calendar.team_view(int(api), before.get("kickoff"), self._round_of.get(int(before["id"])))
            if view:
                return self._checked(team, before, self._with_format(view))
        tour = self.tournament_at(before)
        total = self.expected_games(tour)
        played = sum(1 for g in self.table_games_before(before) if int(team) in (int(g["home"]), int(g["away"])))
        if not total or played + 1 > total:
            return self._with_format({"games": None, "exact": False, "season_games": None, "round": played + 1, "source": "stima"})
        return self._checked(team, before, self._with_format({"games": total - played, "exact": False, "season_games": total, "round": played + 1, "source": "stima"}))

    def _checked(self, team: int, before: dict[str, Any], view: dict[str, Any]) -> dict[str, Any]:
        """Correzioni del 06/12/2026, punto 2 (Kosovo, Macedonia, Malta con «ultime 2-3 giornate» a dicembre).

        - season_games non si ricava dalle squadre: senza calendario ufficiale e senza riga nella tabella dei formati
          le giornate restano n.d. (games None) e non c'e' nessun badge di fine campionato. Con la riga del formato la
          stima resta, con l'etichetta «circa»;
        - controllo automatico: se il calendario del fornitore ha per la squadra piu' gare ancora da giocare di quelle
          che il conteggio dice, il conteggio e' sbagliato: «da verificare» e nessun badge. Non vale per le fasi con
          un nome nella tabella (Malta, fase di apertura): li' il calendario ha anche le gare della fase dopo."""
        games = view.get("games")
        if view.get("phase") or games is None:
            return view
        fmt = self.format
        if view.get("source") == "stima" and (fmt is None or not fmt.giornate):
            return {**view, "games": None, "season_games": None, "exact": False, "nd": "calendario della stagione non noto"}
        if fmt is not None and getattr(fmt, "fase", None):
            return view
        tour = self.tournament_at(before)
        ko = before.get("kickoff")
        future = sum(
            1
            for g in self.games
            if int(team) in (int(g["home"]), int(g["away"]))
            and g["gh"] is None
            and not g.get("void")
            and g["kickoff"]
            and ko
            and g["kickoff"] > ko
            and not is_knockout(g.get("round"))
            and phase_group_of(g.get("round")) is None
            and tournament_of(g.get("round")) == tour
        )
        if future + 1 > int(games):
            return {
                **view,
                "games": None,
                "exact": False,
                "check": "da verificare",
                "check_text": f"il calendario ha ancora {future} gare dopo questa, il conteggio ne prevedeva {int(games) - 1}",
            }
        return view

    def knockout_view(self, before: dict[str, Any]) -> dict[str, Any]:
        """Prompt I (05/12/2026 sera): fase finale con andata, ritorno o gara secca (gare tra le stesse due squadre
        nello stesso turno a eliminazione). Il formato della tabella, se ce, va nel testo."""
        rnd = self._round_of.get(int(before["id"]))
        me = next((g for g in self.games if int(g["id"]) == int(before["id"])), None)
        leg = None
        if me is not None:
            pair = {int(me["home"]), int(me["away"])}
            legs = sorted((g for g in self.games if g.get("round") == rnd and {int(g["home"]), int(g["away"])} == pair and not g.get("void")), key=_key)
            if len(legs) >= 2:
                leg = "andata" if int(legs[0]["id"]) == int(before["id"]) else "ritorno"
            elif len(legs) == 1:
                leg = "gara secca"
        fmt_text = getattr(self.format, "playoff", None)
        text = "fase finale (playoff): " + (leg or "andata/ritorno o gara secca")
        out: dict[str, Any] = {"games": 0, "exact": True, "phase": "knockout", "round_name": rnd, "leg": leg, "text": text}
        if fmt_text:
            out["format"] = fmt_text
        return out

    def _with_format(self, view: dict[str, Any]) -> dict[str, Any]:
        """Prompt B (05/12/2026 sera): giornate della prima fase dalla tabella dei formati quando il calendario del
        fornitore ne ha di meno (Svizzera 22 pubblicate su 33 + 5; Challenge League, Albania, Montenegro 18-19 su 36).
        Un calendario completo resta la fonte (Ecuador 40, Colombia 25). Nella prima fase dei campionati a gruppi:
        «poi 5 nei gruppi» (after) e first_phase per «fine prima fase»."""
        fmt = self.format
        rnd = view.get("round")
        if fmt is None or not fmt.giornate or view.get("phase") or not rnd or int(rnd) > int(fmt.giornate):
            return view
        cal_total = int(view.get("season_games") or 0)
        named = getattr(fmt, "fase", None)  # 06/12/2026 (punto 2): fase con un nome (Malta, «fase di apertura»)
        split = bool(fmt.dopo or fmt.tagli or named)
        if cal_total > int(fmt.giornate) and not named:
            return view  # calendario con la seconda fase: resta il calendario
        out = dict(view)
        if named:
            out["phase_name"] = named
        if cal_total != int(fmt.giornate) and (cal_total < int(fmt.giornate) or named):
            out.update(
                {
                    "games": int(fmt.giornate) - (int(rnd) - 1),
                    "season_games": int(fmt.giornate),
                    "exact": view.get("source") == "calendario",
                    "source": f"{view.get('source') or 'stima'}+formato",
                    "calendar_games": cal_total or None,
                }
            )
        if split:
            out["first_phase"] = True
            if fmt.dopo:
                out["after"] = fmt.dopo
        return out

    def phase_members(self, team: int, phase: str) -> set[int]:
        """Squadre del gruppo della seconda fase della squadra (chi gioca contro chi nei turni di quel gruppo)."""
        parent: dict[int, int] = {}

        def find(x: int) -> int:
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for g in self.games:
            if phase_group_of(g.get("round")) == phase:
                ra, rb = find(int(g["home"])), find(int(g["away"]))
                if ra != rb:
                    parent[ra] = rb
        if int(team) not in parent:
            return set()
        root = find(int(team))
        return {t for t in list(parent) if find(t) == root}

    def phase_games_before(self, phase: str, before: dict[str, Any]) -> list[dict[str, Any]]:
        """Gare finite del gruppo della seconda fase prima di "before" (punti che ripartono da zero)."""
        cutoff = _key(before)
        return [g for g in self.finished if phase_group_of(g.get("round")) == phase and _key(g) < cutoff and int(g["id"]) != int(before["id"])]

    def phase_left(self, team: int, phase: str, before: dict[str, Any]) -> int:
        """Gare del gruppo della seconda fase che restano alla squadra, compresa questa."""
        cutoff = _key(before)
        return sum(
            1
            for g in self._by_team.get(int(team), [])
            if phase_group_of(g.get("round")) == phase and (int(g["id"]) == int(before["id"]) or (g["gh"] is None and not g.get("void") and _key(g) >= cutoff))
        )

    def group_teams(self, team: int, before: dict[str, Any]) -> set[int] | None:
        """Squadre (id nostri) del girone della squadra, se il campionato ha piu' gironi separati (Turchia 2. Lig,
        05/12/2026): la classifica, le zone e la motivazione si fanno sul girone. None con un girone solo."""
        api = self.api_of.get(int(team))
        if not self.calendar or api is None:
            return None
        groups = self.calendar.groups(self.tournament_at(before))
        members = groups.get(int(api))
        if not members or len(set(groups.values())) <= 1:
            return None
        local_of = {int(a): int(loc) for loc, a in self.api_of.items()}
        return {local_of[a] for a in members if a in local_of}

    def expected_games(self, tour: str) -> int | None:
        """Giornate della stagione regolare per squadra: quelle della stagione precedente; senza, (squadre - 1) x 2 per
        il girone all'italiana (squadre - 1 per Apertura o Clausura)."""
        total = self.season_length.get(tour)
        if not total and len(set(self.season_length.values())) == 1:
            # nomi dei turni cambiati tra le stagioni (Costa Rica: "Apertura" l'anno scorso, "Regular Season" oggi)
            total = next(iter(self.season_length.values()))
        if total:
            return int(total)
        teams = {int(t) for g in self.games if not is_knockout(g.get("round")) and tournament_of(g.get("round")) == tour for t in (g["home"], g["away"])}
        if len(teams) < 4:
            return None
        return len(teams) - 1 if tour in _TOURNAMENTS else (len(teams) - 1) * 2


def season_lengths(games: list[tuple[int, int, str | None]]) -> dict[str, int]:
    """Lunghezza di una stagione finita: mediana delle gare di campionato per squadra, per torneo.

    games: (casa, ospite, giornata) delle gare finite. Eliminazione diretta esclusa."""
    per: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for home, away, rnd in games:
        if is_knockout(rnd):
            continue
        tour = tournament_of(rnd)
        per[tour][int(home)] += 1
        per[tour][int(away)] += 1
    return {tour: int(round(median(counts.values()))) for tour, counts in per.items() if len(counts) >= 4}


def _day(dt: datetime) -> str:
    try:
        from zoneinfo import ZoneInfo

        dt = dt.astimezone(ZoneInfo("Europe/Rome"))
    except Exception:  # pragma: no cover - tzdata assente
        pass
    return dt.strftime("%d/%m %H:%M")


STRONG_PPG = 0.3  # dal 18/11/2026: soglia in punti a partita (storico: 36% piu' forti, 28% pari, 36% piu' deboli)
PT_FORM_THRESHOLD = 1.5  # "sopra 1,5 gol PT a gara" (storico 15/08-15/11: U1,5 PT ROI -9,6% contro -5,3%)
PT_FORM_MARKETS = ("UNDER_PT_1_5", "DRAW_PT")


def ppg_diff(pa: int, ga: int, ps: int, gs: int) -> float | None:
    """Punti a partita dell'avversaria meno quelli della squadra, alla data (18/11/2026).

    Chi non ha ancora giocato conta 0 punti a partita, come nella formula in punti (Gs = 0: Pa - Ps)."""
    opp = Fraction(pa, ga) if ga else Fraction(0)
    own = Fraction(ps, gs) if gs else Fraction(0)
    return float(excel_round(opp - own, 2))


def ppg_level(value: float | None) -> str | None:
    if value is None:
        return None
    return "strong" if value >= STRONG_PPG else "weak" if value <= -STRONG_PPG else "even"


def strength_ppg(values: list[float]) -> float | None:
    if not values:
        return None
    return float(excel_round(sum(Fraction(str(v)) for v in values) / len(values), 2))


def pt_form(home_block: dict[str, Any], away_block: dict[str, Any]) -> dict[str, Any] | None:
    """Primo tempo della squadra di casa (in casa) e dell'ospite (fuori) insieme, sulle stesse gare della forma.

    Gol PT a gara = (fatti + subiti della casa + fatti + subiti dell'ospite) / (gare della casa + gare dell'ospite);
    X PT e Under 1,5 PT in percentuale sulle gare insieme. Sopra 1,5 gol PT a gara: avviso su Under 1,5 PT e X PT."""
    if not home_block.get("enough") or not away_block.get("enough"):
        return None
    halves = [tuple(int(x) for x in r["ht"].split("-")) for b in (home_block, away_block) for r in b["results"] if r.get("ht")]
    if not halves:
        return None
    games = len(halves)
    goals = sum(a + b for a, b in halves)
    draws = sum(1 for a, b in halves if a == b)
    under = sum(1 for a, b in halves if a + b < 2)
    avg = goals / games
    return {
        "goals": goals,
        "games": games,
        "avg": float(excel_round(Fraction(goals, games), 1)),
        "x_pt": draws,
        "u15_pt": under,
        "x_pct": round(100 * draws / games),
        "u15_pct": round(100 * under / games),
        "alert": avg > PT_FORM_THRESHOLD,
        "threshold": PT_FORM_THRESHOLD,
        "markets": list(PT_FORM_MARKETS),
    }


def alert_markets(row: dict[str, Any]) -> set[str]:
    """Mercati con l'avviso arancione nella riga della Tabella: forma da gol e primo tempo (18/11/2026)."""
    out: set[str] = set()
    for key in ("goal_form", "pt_form"):
        form = row.get(key) or {}
        if form.get("alert"):
            out |= set(form.get("markets") or [])
    return out


def strength(diffs: list[int]) -> float | None:
    if not diffs:
        return None
    return float(excel_round(Fraction(sum(diffs), len(diffs)), 1))


def signs(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Quante volte e' uscito il segno nelle gare mostrate (risultati dal punto di vista della squadra)."""
    ht = [tuple(int(x) for x in r["ht"].split("-")) for r in rows if r.get("ht")]
    ft = [tuple(int(x) for x in r["ft"].split("-")) for r in rows if r.get("ft")]
    return {
        "ht_games": len(ht),
        "x_pt": sum(1 for a, b in ht if a == b),
        "u15_pt": sum(1 for a, b in ht if a + b < 1.5),
        "ft_games": len(ft),
        "x": sum(1 for a, b in ft if a == b),
        "u25": sum(1 for a, b in ft if a + b < 2.5),
        "u35": sum(1 for a, b in ft if a + b < 3.5),
    }


def goal_form(home_block: dict[str, Any], away_block: dict[str, Any]) -> dict[str, Any] | None:
    """Media gol del finale nelle gare in casa della squadra di casa piu' quelle fuori dell'ospite."""
    if not home_block.get("enough") or not away_block.get("enough"):
        return None
    goals = games = 0
    for block in (home_block, away_block):
        for r in block["results"]:
            if r.get("ft"):
                a, b = (int(x) for x in r["ft"].split("-"))
                goals += a + b
                games += 1
    if not games:
        return None
    avg = goals / games
    return {
        "goals": goals,
        "games": games,
        "avg": float(excel_round(Fraction(goals, games), 1)),
        "alert": avg > GOAL_FORM_THRESHOLD,
        "threshold": GOAL_FORM_THRESHOLD,
        "markets": list(GOAL_FORM_MARKETS),
    }
