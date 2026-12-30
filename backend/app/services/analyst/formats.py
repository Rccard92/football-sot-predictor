"""Tabella dei formati dei campionati del Diario (risposta di Giovanni del 05/12/2026 sera, punti A, B, C, H, I).

Il calendario del fornitore ha solo le gare gia' pubblicate (Svizzera: 22 giornate su 33 + 5) e le descrizioni
delle posizioni mancano o sono sbagliate (Cile e Bolivia vuote, «Promotion - Champions League» nelle massime serie,
gruppi della seconda fase come «Relegation Play-offs»). Qui si scrive A MANO, campionato per campionato:

- livello: 1 = massima serie (mai «promozione»: la zona alta e' «zona coppe europee» o «titolo»);
- giornate: giornate per squadra della prima fase (stagione regolare). Il numero vale solo se il calendario del
  fornitore ne ha di meno (un calendario completo resta la fonte: Ecuador 40, Colombia 25 sono gia' giusti);
- dopo: cosa segue la prima fase («poi 5 nei gruppi»), scritto accanto a «giornata X di Y»;
- tagli: posizioni che dividono i gruppi della seconda fase (Svizzera 6; Galles 6 e 10): fino alla fine della prima
  fase lo stato della squadra si calcola sul taglio (prompt H);
- dimezzati: punti dimezzati alla divisione (Austria);
- zone: zone della classifica finale (da, a, tipo[, parole]); numeri negativi contano dal fondo (-1 = ultima).
  Tipi: titolo, coppe, promozione, playoff, finale, playout, retrocessione;
- gruppi: zone dentro i gruppi della seconda fase, con il nome del turno del fornitore («Championship Group»);
- punti_fase: come partono i punti nei gruppi della seconda fase: interi (si portano), da_zero;
- tabella_annuale: Apertura/Clausura con retrocessione o coppe sulla tabella annuale (si scrive il motivo, non si
  calcola);
- playoff: formato della fase finale («semifinali andata e ritorno, finale secca»);
- ricontrollo: quando la riga va ricontrollata (Bolivia e Brasile B a inizio 2027, MLS a luglio 2027);
- gironi: quante zone o conference separate (2 per Argentina e MLS): le squadre di un girone sono squadre / gironi;
- verificato: False finche' il CF non controlla la riga (Salute dei dati conta le righe da verificare);
- fase: nome della prima fase quando la stagione continua dopo (06/12/2026, Malta «fase di apertura»): il badge conta
  fino alla fine di quella fase («ultime 2 giornate della fase di apertura»), senza stato delle squadre e senza P27.

Quando un campionato non e' qui: si usano calendario e descrizioni del fornitore (con le parole corrette per le
massime serie) e, se mancano, la motivazione dice il motivo preciso.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Any

ZONE_KINDS = ("titolo", "coppe", "promozione", "playoff", "finale", "playout", "retrocessione")
GOAL_KINDS = ("coppe", "promozione", "playoff", "finale")
DANGER_KINDS = ("playout", "retrocessione")

EUROPE = {
    "albania", "andorra", "armenia", "austria", "azerbaijan", "belarus", "belgium", "bosnia", "bulgaria", "croatia",
    "cyprus", "czech-republic", "denmark", "england", "estonia", "faroe-islands", "finland", "france", "georgia",
    "germany", "gibraltar", "greece", "hungary", "iceland", "ireland", "israel", "italy", "kazakhstan", "kosovo",
    "latvia", "lithuania", "luxembourg", "macedonia", "malta", "moldova", "montenegro", "netherlands",
    "northern-ireland", "norway", "poland", "portugal", "romania", "russia", "san-marino", "scotland", "serbia",
    "slovakia", "slovenia", "spain", "sweden", "switzerland", "turkey", "ukraine", "wales",
}


@dataclass(frozen=True)
class LeagueFormat:
    country: str
    league: str
    livello: int
    squadre: int | None = None
    giornate: int | None = None
    dopo: str | None = None
    tagli: tuple[int, ...] = ()
    dimezzati: bool = False
    zone: tuple[tuple[Any, ...], ...] = ()
    gruppi: dict[str, tuple[tuple[Any, ...], ...]] = field(default_factory=dict)
    punti_fase: str | None = None
    tabella_annuale: str | None = None
    playoff: str | None = None
    note: str | None = None
    verificato: bool = False
    fase: str | None = None
    # 19/12/2026: zone o conference separate (Argentina LPF e Primera Nacional, MLS): ognuno gioca nel suo girone
    gironi: int = 1
    # 19/12/2026 (CF): quando la riga va ricontrollata (stagione finita o formato che cambia), testo libero
    ricontrollo: str | None = None

    @property
    def europe(self) -> bool:
        return _norm(self.country) in EUROPE


def _norm(text: str | None) -> str:
    value = unicodedata.normalize("NFC", str(text or "")).strip().casefold()
    return " ".join(value.split())


def _f(country: str, league: str, livello: int, **kw: Any) -> LeagueFormat:
    zone = tuple(tuple(z) for z in kw.pop("zone", ()))
    gruppi = {k: tuple(tuple(z) for z in v) for k, v in (kw.pop("gruppi", {}) or {}).items()}
    tagli = tuple(kw.pop("tagli", ()))
    return LeagueFormat(country, league, livello, zone=zone, gruppi=gruppi, tagli=tagli, **kw)


_TOP4 = ((1, 1, "titolo"), (2, 7, "coppe"))  # le zone coppe cambiano con le coppe nazionali: indicative

# fmt: off
FORMATS: tuple[LeagueFormat, ...] = (
    # --- Inghilterra, Scozia, Galles, Irlanda del Nord --------------------------------------------------------
    _f("England", "Premier League", 1, squadre=20, giornate=38, zone=(*_TOP4, (18, 20, "retrocessione"))),
    _f("England", "Championship", 2, squadre=24, giornate=46, zone=((1, 2, "promozione"), (3, 6, "playoff"), (22, 24, "retrocessione")),
       playoff="semifinali andata e ritorno, finale secca"),
    _f("England", "League One", 3, squadre=24, giornate=46, zone=((1, 2, "promozione"), (3, 6, "playoff"), (21, 24, "retrocessione")),
       playoff="semifinali andata e ritorno, finale secca"),
    _f("Scotland", "Premiership", 1, squadre=12, giornate=33, dopo="poi 5 nei gruppi (prime 6, ultime 6)", tagli=(6,),
       zone=((1, 1, "titolo"), (2, 3, "coppe"), (11, 11, "playout"), (12, 12, "retrocessione"))),
    _f("Scotland", "Championship", 2, squadre=10, giornate=36, zone=((1, 1, "promozione"), (2, 4, "playoff"), (9, 9, "playout"), (10, 10, "retrocessione"))),
    _f("Wales", "Premier League", 1, squadre=16, giornate=30, dopo="poi gironi finali (+5 o +3)", tagli=(6, 10),
       note="CF 05/12: prime 6 e ultime 6 +5 (fino a 35), 7ª-10ª +3 (fino a 33)"),
    _f("Northern-Ireland", "Premiership", 1, squadre=12, giornate=33, dopo="poi 5 nei gruppi (prime 6, ultime 6)", tagli=(6,),
       zone=((1, 1, "titolo"), (2, 3, "coppe"), (11, 11, "playout"), (12, 12, "retrocessione"))),
    # --- Germania, Italia, Spagna, Francia -----------------------------------------------------------------
    _f("Germany", "Bundesliga", 1, squadre=18, giornate=34, zone=(*_TOP4, (16, 16, "playout"), (17, 18, "retrocessione"))),
    _f("Germany", "2. Bundesliga", 2, squadre=18, giornate=34, zone=((1, 2, "promozione"), (3, 3, "playoff"), (16, 16, "playout"), (17, 18, "retrocessione"))),
    _f("Germany", "3. Liga", 3, squadre=20, giornate=38, zone=((1, 2, "promozione"), (3, 3, "playoff"), (17, 20, "retrocessione"))),
    _f("Italy", "Serie A", 1, squadre=20, giornate=38, zone=(*_TOP4, (18, 20, "retrocessione"))),
    _f("Italy", "Serie B", 2, squadre=20, giornate=38, zone=((1, 2, "promozione"), (3, 8, "playoff"), (16, 17, "playout"), (18, 20, "retrocessione")),
       playoff="turno preliminare gara secca, semifinali e finale andata e ritorno"),
    *(
        _f("Italy", f"Serie C - Girone {g}", 3, squadre=20, giornate=38, zone=((1, 1, "promozione"), (2, 10, "playoff"), (16, 19, "playout"), (20, 20, "retrocessione")),
           playoff="fase a gironi gara secca, poi andata e ritorno")
        for g in ("A", "B", "C")
    ),
    _f("Spain", "La Liga", 1, squadre=20, giornate=38, zone=(*_TOP4, (18, 20, "retrocessione"))),
    _f("Spain", "Segunda División", 2, squadre=22, giornate=42, zone=((1, 2, "promozione"), (3, 6, "playoff"), (19, 22, "retrocessione")),
       playoff="semifinali e finale andata e ritorno"),
    *(
        _f("Spain", f"Primera División RFEF - Group {g}", 3, squadre=20, giornate=38, zone=((1, 1, "promozione"), (2, 5, "playoff"), (16, 20, "retrocessione")),
           playoff="semifinali e finale andata e ritorno", note="le squadre riserva non possono salire")
        for g in ("1", "2")
    ),
    _f("France", "Ligue 1", 1, squadre=18, giornate=34, zone=((1, 1, "titolo"), (2, 6, "coppe"), (16, 16, "playout"), (17, 18, "retrocessione"))),
    _f("France", "Ligue 2", 2, squadre=18, giornate=34, zone=((1, 2, "promozione"), (3, 5, "playoff"), (16, 16, "playout"), (17, 18, "retrocessione"))),
    # CF 18/12 (FFF, 4/8/2026): play-off 3ª-6ª, retrocedono 16ª-18ª
    _f("France", "Ligue 3", 3, squadre=18, giornate=34, zone=((1, 2, "promozione"), (3, 6, "playoff"), (16, 18, "retrocessione")),
       playoff="play-off 3ª-6ª, poi spareggio con la 16ª di Ligue 2"),
    # --- resto d'Europa occidentale ------------------------------------------------------------------------
    _f("Netherlands", "Eredivisie", 1, squadre=18, giornate=34, zone=((1, 1, "titolo"), (2, 8, "coppe"), (16, 16, "playout"), (17, 18, "retrocessione"))),
    _f("Netherlands", "Eerste Divisie", 2, squadre=20, giornate=38, zone=((1, 2, "promozione"), (3, 8, "playoff")),
       note="play-off anche ai vincitori dei periodi; nessuna retrocessione"),
    # CF 18/12 (BX1 11/12/2025, Wikipedia 2026/27): 18 squadre, 34 giornate dal 7/8/2026 al 23/5/2027, niente play-off e
    # quindi niente tagli ne' punti dimezzati (servivano solo per i play-off); retrocedono le ultime 2
    _f("Belgium", "Jupiler Pro League", 1, squadre=18, giornate=34, zone=((1, 1, "titolo"), (17, 18, "retrocessione"))),
    _f("Portugal", "Primeira Liga", 1, squadre=18, giornate=34, zone=((1, 1, "titolo"), (2, 5, "coppe"), (16, 16, "playout"), (17, 18, "retrocessione"))),
    _f("Portugal", "Segunda Liga", 2, squadre=18, giornate=34, zone=((1, 2, "promozione"), (3, 3, "playoff"), (16, 16, "playout"), (17, 18, "retrocessione"))),
    _f("Austria", "Bundesliga", 1, squadre=12, giornate=22, dopo="poi 10 nei gruppi da 6 (punti dimezzati)", tagli=(6,), dimezzati=True),
    # CF 18/12 sera: retrocessione 14ª-16ª; la 1ª sale solo se non e' una squadra riserva (le zone saltano le riserve)
    _f("Austria", "2. Liga", 2, squadre=16, giornate=30, zone=((1, 1, "promozione"), (14, 16, "retrocessione")),
       note="4 squadre riserva; una retrocessa in meno se una licenza è negata"),
    _f("Switzerland", "Super League", 1, squadre=12, giornate=33, dopo="poi 5 nei gruppi (prime 6, ultime 6)", tagli=(6,),
       zone=((1, 1, "titolo"), (2, 4, "coppe"), (11, 11, "playout"), (12, 12, "retrocessione"))),
    _f("Switzerland", "Challenge League", 2, squadre=10, giornate=36, zone=((1, 1, "promozione"), (2, 2, "playoff"), (10, 10, "retrocessione"))),
    _f("Denmark", "Superliga", 1, squadre=12, giornate=22, dopo="poi 10 nei gruppi da 6", tagli=(6,)),
    _f("Denmark", "1. Division", 2, squadre=12, giornate=22, dopo="poi 10 nei gruppi da 6", tagli=(6,)),
    _f("Greece", "Super League 1", 1, squadre=14, giornate=26, dopo="poi gruppi finali (prime 4, 5ª-8ª, ultime 6)", tagli=(4, 8)),
    # CF 18/12 sera: fase unica, zone non pubblicate (come l'Argentina)
    _f("Greece", "Super League 2", 2, squadre=16, giornate=30,
       note="fase unica, niente play-off né play-out; zone non pubblicate, si decidono prima del via; le squadre B possono retrocedere ma non salire"),
    _f("Turkey", "Süper Lig", 1, squadre=18, giornate=34, zone=((1, 1, "titolo"), (2, 5, "coppe"), (16, 18, "retrocessione"))),
    _f("Turkey", "1. Lig", 2, squadre=20, giornate=38, zone=((1, 2, "promozione"), (3, 6, "playoff"), (17, 20, "retrocessione"))),
    # CF 18/12 sera e 19/12 (annuncio TFF del 13/7/2026): giornate dal calendario (Rosso 17 squadre e 32 giornate, Bianco 18
    # e 34); zone per girone. Retrocessione 16ª-18ª: le posizioni oltre le squadre del girone non contano, quindi nel Rosso
    # (17 squadre, Altınordu ritirato) e' 16ª-17ª, nel Bianco 16ª-18ª
    _f("Turkey", "2. Lig", 3, squadre=35, gironi=2, zone=((1, 1, "promozione"), (2, 5, "playoff"), (16, 18, "retrocessione")),
       playoff="2ª-5ª e 3ª-4ª in ciascun girone",
       note="due gironi: Rosso 17 squadre (32 giornate, Altınordu ritirato), Bianco 18 (34), giornate dal calendario; retrocedono Rosso 16ª-17ª, Bianco 16ª-18ª"),
    # --- Europa centrale e orientale -----------------------------------------------------------------------
    _f("Poland", "Ekstraklasa", 1, squadre=18, giornate=34, zone=((1, 1, "titolo"), (2, 4, "coppe"), (16, 18, "retrocessione"))),
    _f("Poland", "I Liga", 2, squadre=18, giornate=34, zone=((1, 2, "promozione"), (3, 6, "playoff"), (16, 18, "retrocessione"))),
    _f("Poland", "II Liga - East", 3, squadre=18, giornate=34, zone=((1, 2, "promozione"), (3, 6, "playoff"), (15, 18, "retrocessione"))),
    _f("Czech-Republic", "Czech Liga", 1, squadre=16, giornate=30, dopo="poi gruppi finali (prime 6 +5, 7ª-10ª spareggi, ultime 6 +5)", tagli=(6, 10)),
    _f("Czech-Republic", "FNL", 2, squadre=16, giornate=30, zone=((1, 1, "promozione"), (2, 3, "playoff"), (15, 16, "retrocessione"))),
    _f("Slovakia", "Super Liga", 1, squadre=12, giornate=22, dopo="poi 10 nei gruppi da 6", tagli=(6,)),
    _f("Slovakia", "2. liga", 2, squadre=16, giornate=30, zone=((1, 1, "promozione"), (2, 2, "playoff"), (15, 16, "retrocessione")),
       playoff="la 2ª allo spareggio con la penultima della 1ª lega"),
    _f("Hungary", "NB I", 1, squadre=12, giornate=33, zone=((1, 1, "titolo"), (2, 3, "coppe"), (11, 12, "retrocessione"))),
    _f("Hungary", "NB II", 2, squadre=16, giornate=30, zone=((1, 2, "promozione"), (15, 16, "retrocessione"))),
    _f("Romania", "Liga I", 1, squadre=16, giornate=30, dopo="poi play-off (prime 6, +10) o play-out (+9), punti dimezzati", tagli=(6,), dimezzati=True),
    _f("Romania", "Liga II", 2, squadre=22, giornate=21, dopo="poi play-off (prime 6) e play-out", tagli=(6,)),
    _f("Croatia", "HNL", 1, squadre=10, giornate=36, zone=((1, 1, "titolo"), (2, 3, "coppe"), (9, 9, "playout"), (10, 10, "retrocessione"))),
    _f("Croatia", "First NL", 2, squadre=16, giornate=30, zone=((1, 1, "promozione"),)),
    _f("Slovenia", "1. SNL", 1, squadre=10, giornate=36, zone=((1, 1, "titolo"), (2, 3, "coppe"), (9, 9, "playout"), (10, 10, "retrocessione"))),
    _f("Bosnia", "Premijer Liga", 1, squadre=10, giornate=36, zone=((1, 1, "titolo"), (2, 3, "coppe"), (9, 10, "retrocessione"))),
    _f("Montenegro", "First League", 1, squadre=10, giornate=36, zone=((1, 1, "titolo"), (2, 3, "coppe"), (8, 9, "playout"), (10, 10, "retrocessione"))),
    # 06/12/2026 (Giovanni, correzioni punto 2): Kosovo e Macedonia ogni squadra affronta le altre 4 volte; Malta 16
    # giornate nella fase di apertura (il CF ricontrolla il numero: righe da verificare)
    _f("Kosovo", "Superliga", 1, squadre=10, giornate=36, note="Giovanni 06/12: 36 giornate (4 volte contro ognuna)", verificato=True),
    _f("Macedonia", "First League", 1, squadre=10, giornate=36, note="Giovanni 06/12: 36 giornate", verificato=True),
    _f("Malta", "Premier League", 1, squadre=12, giornate=16, fase="fase di apertura", note="Giovanni 06/12: 16 giornate nella fase di apertura, senza P27"),
    _f("Albania", "Superliga", 1, squadre=10, giornate=36, dopo="poi final four (prime 4)", tagli=(4,),
       zone=((1, 4, "finale", "la final four"), (8, 8, "playout"), (9, 10, "retrocessione"))),
    # CF 18/12 (Wikipedia 2026/27, 021.rs): 14 squadre, 26 giornate, poi gruppo prime 6 e gruppo 7ª-14ª; 4 retrocessioni
    # (stagione di passaggio: dal 2027/28 12 squadre). La seconda fase si legge dal calendario.
    _f("Serbia", "Super Liga", 1, squadre=14, giornate=26, dopo="poi gruppi (prime 6, 7ª-14ª): giornate dal calendario", tagli=(6,),
       zone=((1, 1, "titolo"), (11, 14, "retrocessione")), note="stagione di passaggio: 4 retrocessioni, dal 2027/28 12 squadre"),
    # CF 19/12: 14 squadre, 11ª allo spareggio con la 2ª della Seconda lega, 12ª-14ª retrocesse; giornate dal calendario.
    # Le ultime 8 giornate della stagione regolare cominciano alla ripresa di febbraio: ricontrollo prima della ripresa
    _f("Bulgaria", "First League", 1, squadre=14, zone=((11, 11, "playout"), (12, 14, "retrocessione")),
       playoff="la 11ª allo spareggio con la 2ª della Seconda lega", note="seconda fase 2026/27 non confermata",
       ricontrollo="febbraio 2027, prima della ripresa"),
    _f("Ukraine", "Premier League", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (2, 4, "coppe"), (13, 14, "playout"), (15, 16, "retrocessione"))),
    _f("Georgia", "Erovnuli Liga", 1, squadre=10, giornate=36, zone=((1, 1, "titolo"), (2, 3, "coppe"), (8, 9, "playout"), (10, 10, "retrocessione"))),
    _f("Georgia", "Erovnuli Liga 2", 2, squadre=10, giornate=36, zone=((1, 1, "promozione"), (2, 3, "playoff"))),
    _f("Norway", "Eliteserien", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (2, 4, "coppe"), (14, 14, "playout"), (15, 16, "retrocessione"))),
    _f("Sweden", "Allsvenskan", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (2, 3, "coppe"), (14, 14, "playout"), (15, 16, "retrocessione"))),
    # --- Asia e Africa -------------------------------------------------------------------------------------
    _f("Israel", "Ligat Ha'al", 1, squadre=14, giornate=26, dopo="poi 10 (prime 6) o 7 (ultime 8)", tagli=(6,)),
    _f("Saudi-Arabia", "Pro League", 1, squadre=18, giornate=34, zone=((1, 1, "titolo"), (16, 18, "retrocessione"))),
    _f("Saudi-Arabia", "Division 1", 2, squadre=18, giornate=34, zone=((1, 2, "promozione"), (3, 6, "playoff"), (16, 18, "retrocessione"))),
    _f("Iraq", "Iraqi League", 1, squadre=20, giornate=38, zone=((1, 1, "titolo"), (18, 20, "retrocessione"))),
    _f("Japan", "J1 League", 1, squadre=20, giornate=38, zone=((1, 1, "titolo"), (2, 3, "coppe"), (18, 20, "retrocessione"))),
    _f("Japan", "J2 League", 2, squadre=20, giornate=38, zone=((1, 2, "promozione"), (3, 6, "playoff"), (18, 20, "retrocessione"))),
    _f("South-Korea", "K League 1", 1, squadre=12, giornate=33, dopo="poi 5 nei gruppi (prime 6, ultime 6)", tagli=(6,), punti_fase="interi",
       gruppi={"Championship Group": ((1, 1, "titolo"), (2, 3, "coppe")), "Relegation Group": ((-3, -2, "playout"), (-1, -1, "retrocessione"))}),
    _f("Australia", "A-League", 1, squadre=12, giornate=26, zone=((1, 1, "titolo", "il primo posto"), (2, 6, "playoff")),
       playoff="finals series: eliminazione gara secca, semifinali andata e ritorno", note="nessuna retrocessione"),
    _f("Nigeria", "NPFL", 1, squadre=20, giornate=38, zone=((1, 1, "titolo"), (2, 3, "coppe"), (17, 20, "retrocessione"))),
    # --- Americhe -------------------------------------------------------------------------------------------
    _f("Brazil", "Serie A", 1, squadre=20, giornate=38, zone=((1, 1, "titolo"), (2, 12, "coppe"), (17, 20, "retrocessione"))),
    # CF 18/12 sera (stagione 2026): 2 promosse, play-off 3ª-6ª (3ª-6ª e 4ª-5ª andata e ritorno)
    _f("Brazil", "Serie B", 2, squadre=20, giornate=38, zone=((1, 2, "promozione"), (3, 6, "playoff"), (17, 20, "retrocessione")),
       playoff="3ª-6ª e 4ª-5ª andata e ritorno", note="stagione 2026", ricontrollo="marzo 2027, per la stagione 2027"),
    _f("Chile", "Primera División", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (2, 7, "coppe"), (15, 16, "retrocessione"))),
    _f("Chile", "Primera B", 2, squadre=16, giornate=30, zone=((1, 1, "promozione"), (2, 7, "playoff"), (16, 16, "retrocessione"))),
    # CF 18/12 sera (stagione 2026, finita il 13/12): prime 3 Libertadores, poi 3 Sudamericana; 15ª allo spareggio
    _f("Bolivia", "Primera División", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (2, 6, "coppe"), (15, 15, "playout"), (16, 16, "retrocessione")),
       note="stagione 2026, niente play-off; la 15ª allo spareggio", ricontrollo="inizio 2027, per la stagione 2027"),
    _f("Paraguay", "Division Profesional - Clausura", 1, squadre=12, giornate=22, zone=((1, 1, "titolo"),),
       tabella_annuale="coppe e retrocessione sulla tabella annuale e sulla media punti di 3 stagioni: non calcolate"),
    _f("Paraguay", "Division Profesional - Apertura", 1, squadre=12, giornate=22, zone=((1, 1, "titolo"),),
       tabella_annuale="coppe e retrocessione sulla tabella annuale e sulla media punti di 3 stagioni: non calcolate"),
    _f("Colombia", "Primera A", 1, squadre=20, zone=((1, 8, "playoff", "i quadrangolari (prime 8)"),), punti_fase="da_zero",
       gruppi={"Quadrangular": ((1, 1, "finale"),)},
       tabella_annuale="retrocessione sulla media punti (promedio): non calcolata",
       note="2026-II: 19 giornate, prime 8 in 2 quadrangolari da 4 andata e ritorno (6 giornate, dal calendario), vincitrici in finale. "
            "A parità di punti nei quadrangolari passa la meglio piazzata della fase iniziale (regola 2025; 2026-II non confermato). "
            "Non cambia i punti (CF 18/12)"),
    _f("Ecuador", "Liga Pro", 1, squadre=16, giornate=30, dopo="poi 10 nei gruppi (o 6 nel gruppo 7ª-10ª)", tagli=(6, 10), punti_fase="interi",
       gruppi={"Championship Group": ((1, 1, "titolo"), (2, 4, "coppe")), "Placement Group": ((1, 2, "coppe"),), "Relegation Group": ((-2, -1, "retrocessione"),)}),
    # CF 18/12: 16 squadre; Apertura 15, Intermedio 7, Clausura 15 giornate. Le giornate restano dal calendario: la stessa
    # riga vale per Intermedio e Clausura, e 15 fisse farebbero sbagliare l'Intermedio (7)
    _f("Uruguay", "Primera División", 1, squadre=16, note="Apertura 15, Intermedio 7, Clausura 15 giornate (dal calendario)",
       tabella_annuale="titolo, coppe e retrocessione sulla tabella annuale e sulla media punti: non calcolati",
       playoff="semifinale e finale del campionato"),
    _f("Mexico", "Liga MX", 1, squadre=18, giornate=17, zone=((1, 6, "playoff", "la liguilla diretta (prime 6)"), (7, 10, "playoff", "il play-in (7ª-10ª)")),
       tabella_annuale="nessuna retrocessione", playoff="play-in gara secca, liguilla andata e ritorno"),
    # CF 18/12: 30 squadre in 2 zone da 15, 16 giornate per torneo, prime 8 di ogni zona agli ottavi
    _f("Argentina", "Liga Profesional Argentina", 1, squadre=30, giornate=16, gironi=2, playoff="ottavi, quarti e semifinali gara secca, finale secca",
       note="2 zone da 15: prime 8 di ogni zona agli ottavi (zone non calcolate)",
       tabella_annuale="retrocessione sulla tabella annuale e sulla media punti: non calcolata"),
    # CF 18/12: 36 squadre in 2 zone da 18, 34 giornate
    _f("Argentina", "Primera Nacional", 2, squadre=36, giornate=34, gironi=2, playoff="fase finale gara secca", note="2 zone da 18 (zone non calcolate)"),
    # CF 18/12 (Fox Sports e Goal, 19/3/2026): stagione «sprint» 2027, da febbraio ad aprile. Il 2027/28 estate-primavera,
    # da fine luglio 2027, sara' una riga nuova.
    _f("USA", "Major League Soccer", 1, squadre=30, giornate=14, gironi=2,
       playoff="prime 8 di ogni conference, eliminazione diretta, finale a fine maggio",
       note="stagione sprint 2027: 14 partite solo contro la propria conference; due conference: zone non calcolate",
       ricontrollo="luglio 2027, con la riga 2027/28"),
    # --- 30/12/2026: i 55 campionati senza riga (risposta 6 di Giovanni), con fonte e data di lettura -----------------
    # Formati campionati, gruppo 1: 18 righe, fonti lette il 30/12/2026.
    # "gruppi" (nomi dei turni del fornitore) non compilato: i nomi non sono stati controllati.
    # --- Finlandia -------------------------------------------------------------------------------------------------
    # https://de.wikipedia.org/wiki/Jalkapalloliiga_2027 (modus e date 2027)
    # https://en.wikipedia.org/wiki/2026_Veikkausliiga (formato 2026, identico)
    # https://www.insideworldfootball.com/2026/12/21/finnish-league-to-trade-under-jalkapalloliiga-name-as-sponsor-sought-to-replace-veikkaus/ (cambio di nome)
    _f("Finland", "Veikkausliiga", 1, squadre=12, giornate=22, dopo="poi 10 nel gruppo titolo (prime 6) o 5 nel gruppo salvezza (ultime 6)", tagli=(6,), punti_fase="interi",
       zone=((1, 1, "titolo"), (2, 3, "coppe"), (11, 11, "playout"), (12, 12, "retrocessione")),
       playoff="la 11ª allo spareggio andata e ritorno con la 2ª di Ykkösliiga",
       note="stagione 2027, dal 2/4/2027 (stesso formato del 2026); dal 1/1/2027 il campionato si chiama Jalkapalloliiga: controllare il nome del fornitore; "
            "fonte: Wikipedia Jalkapalloliiga 2027 e 2026 Veikkausliiga, lette il 30/12/2026",
       ricontrollo="aprile 2027, nome del campionato dal fornitore"),
    # --- Islanda ---------------------------------------------------------------------------------------------------
    # https://en.wikipedia.org/wiki/2026_Besta_deild_karla
    # https://de.wikipedia.org/wiki/Besta_deild_2026
    # https://www.ksi.is/api/download/media/yx1hkirx/sky-rsla-starfsho-ps-ksi-2026.pdf (gruppo di lavoro KSÍ, 24/2/2026: nessun cambio di fondo proposto)
    _f("Iceland", "Úrvalsdeild", 1, squadre=12, giornate=22, dopo="poi 5 nei gruppi (prime 6, ultime 6)", tagli=(6,), punti_fase="interi",
       zone=((1, 1, "titolo"), (2, 3, "coppe"), (11, 12, "retrocessione")),
       note="stagione 2026, finita il 24/10; nessuno spareggio; formato 2027 da verificare: non ancora pubblicato; "
            "fonte: Wikipedia 2026 Besta deild karla, letta il 30/12/2026",
       ricontrollo="aprile 2027, per la stagione 2027"),
    # --- Irlanda ---------------------------------------------------------------------------------------------------
    # https://en.wikipedia.org/wiki/2026_League_of_Ireland_Premier_Division
    # https://en.wikipedia.org/wiki/2027_League_of_Ireland_Premier_Division
    # https://www.leagueofireland.ie/news/2027-league-ireland-key-dates/ (18/11/2026)
    _f("Ireland", "Premier Division", 1, squadre=10, giornate=36, zone=((1, 1, "titolo"), (2, 3, "coppe"), (9, 9, "playout"), (10, 10, "retrocessione")),
       playoff="la 9ª allo spareggio con una squadra di First Division",
       note="stagione 2026 (4 volte contro ognuna), finita il 30/10; 2027 dal 4/2 al 29/10/2027: 10 squadre, 9ª e 10ª come nel 2026; "
            "da verificare: le 36 giornate del 2027 non sono scritte nelle fonti; "
            "fonte: Wikipedia 2026 e 2027 League of Ireland Premier Division e leagueofireland.ie, lette il 30/12/2026",
       ricontrollo="febbraio 2027, per la stagione 2027"),
    # --- Moldavia --------------------------------------------------------------------------------------------------
    # https://fmf.md/cdn/docs/Regulamentul%20Campionatului%20RM%20la%20fotbal%20(ComEx%2019.06.2026).pdf (regolamento ufficiale, Liga 7777, punti 1.1-1.6)
    # https://en.wikipedia.org/wiki/2026–27_Moldovan_Liga
    _f("Moldova", "Super Liga", 1, squadre=8, giornate=21, dopo="poi 10 nel gruppo delle prime 6 (punti dimezzati)", tagli=(6,), dimezzati=True,
       zone=((1, 1, "titolo"), (2, 3, "coppe"), (7, 8, "retrocessione")),
       note="si dimezzano, arrotondati per difetto, SOLO i punti fatti negli scontri tra le prime 6 (gli altri non contano): non è la metà della classifica; "
            "7ª e 8ª passano alla seconda fase di Liga 1 e lì si giocano il ritorno; seconda fase dal 6/3/2027; "
            "fonte: regolamento FMF 2026/27 (19/6/2026) e Wikipedia 2026-27 Moldovan Liga, letti il 30/12/2026"),
    # --- Russia ----------------------------------------------------------------------------------------------------
    # https://premierliga.ru/resources/53/52/Reglament_Al_fa_Bank_Rossiyskoy_Prem_er_Ligi_sezona_2026_2027.pdf (regolamento ufficiale, art. 4.5)
    # https://en.wikipedia.org/wiki/2026–27_Russian_Premier_League
    _f("Russia", "Premier League", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (13, 14, "playout"), (15, 16, "retrocessione")),
       playoff="la 13ª con la 4ª e la 14ª con la 3ª di First League, andata e ritorno",
       note="zona coppe non scritta: club russi esclusi dalle coppe UEFA 2026/27; da verificare: ammissione al 2027/28; "
            "fonte: regolamento RPL 2026/27 e Wikipedia 2026-27 Russian Premier League, letti il 30/12/2026"),
    # --- Armenia ---------------------------------------------------------------------------------------------------
    # https://rsssf.org/tablesa/arme2027.html (aggiornata il 29/12/2026: tre giri, 33 giornate)
    # https://www.ffa.am/en/news/armenian-premier-league (8/6/2026: 12 squadre)
    # https://en.wikipedia.org/wiki/2026–27_Armenian_Premier_League ; https://de.wikipedia.org/wiki/Bardsragujn_chumb_2026/27
    _f("Armenia", "Premier League", 1, squadre=12, giornate=33, zone=((1, 1, "titolo"), (2, 3, "coppe"), (12, 12, "retrocessione")),
       note="tre giri; da 10 a 12 squadre (FFA 8/6/2026); il BKMA (squadra dell'esercito) non può retrocedere; "
            "da verificare: chi retrocede se il BKMA è ultimo e lo spareggio con la seconda serie; "
            "fonte: RSSSF Armenia 2026/27 (29/12/2026) e Wikipedia 2026-27 Armenian Premier League, lette il 30/12/2026"),
    # --- Kazakistan, 1ª serie --------------------------------------------------------------------------------------
    # https://en.wikipedia.org/wiki/2026_Kazakhstan_Premier_League ; https://ru.wikipedia.org/wiki/Чемпионат_Казахстана_по_футболу_2026
    # https://rsssf.org/tablesk/kaz2026.html (21/11/2026)
    # https://www.zakon.kz/sport/6537019-zaklyuchitelnyy-tur-kpl2026-po-futbolu-prines-ryad-interesnykh-tsifr.html (1/11/2026: due retrocesse)
    _f("Kazakhstan", "Premier League", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (2, 3, "coppe"), (15, 16, "retrocessione")),
       note="stagione 2026, finita il 31/10; nessuno spareggio; nel 2026 anche la 4ª in coppa (la campione ha vinto la coppa nazionale); "
            "da verificare: formato 2027 non pubblicato; "
            "fonte: Wikipedia 2026 Kazakhstan Premier League, RSSSF (21/11/2026) e zakon.kz (1/11/2026), lette il 30/12/2026",
       ricontrollo="marzo 2027, per la stagione 2027"),
    # --- Uzbekistan, 1ª serie -------------------------------------------------------------------------------------
    # https://en.wikipedia.org/wiki/2026_Uzbekistan_Super_League ; https://rsssf.org/tableso/oez2026.html
    # https://zamin.uz/en/sport/229644-super-league-2027-all-clubs-participating-in-the-new-season-revealed.html (12/12/2026: 16 squadre nel 2027)
    # https://anhor.uz/uzl/sport/uzbekiston-superligasi-kuz-bahor-2027 (7/12: stagione 2027/28 dal 13/8/2027)
    _f("Uzbekistan", "Super League", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (2, 2, "coppe"), (12, 15, "playout"), (16, 16, "retrocessione")),
       playoff="12ª-15ª in gara secca (chi vince è salvo); l'ultima rimasta contro la vincente dei play-off di Pro League",
       note="stagione 2026, finita il 3/12; coppe asiatiche: 1ª, 2ª e vincitrice della coppa nazionale; prossimo campionato 2027/28 (autunno-primavera) dal 13/8/2027, "
            "16 squadre; da verificare: retrocessioni e spareggi 2027/28; "
            "fonte: Wikipedia 2026 Uzbekistan Super League, RSSSF e zamin.uz (12/12/2026), lette il 30/12/2026",
       ricontrollo="agosto 2027, per la stagione 2027/28"),
    # --- Kirghizistan ----------------------------------------------------------------------------------------------
    # https://www.rsssf.org/tablesk/kyrg2026.html (14/11/2026: classifica finale, 30 gare)
    # https://en.wikipedia.org/wiki/2026_Kyrgyz_Higher_League
    # https://24.kg/article/predvaritelnyj-sostav-uchastnikov-vysshej-ligi-v-sezone-2027-ozvuchil-kfs (26/12/2026)
    _f("Kyrgyzstan", "Premier League", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (16, 16, "retrocessione")),
       note="stagione 2026, finita a novembre; solo la campione in coppa asiatica (Challenge League); "
            "da verificare: la 15ª (RSSSF e Wikipedia la danno retrocessa, 24.kg cita solo l'ultima) e il 2027 (16 squadre «con grande probabilità»); "
            "fonte: RSSSF Kyrgyzstan 2026 (14/11/2026) e 24.kg (26/12/2026), lette il 30/12/2026",
       ricontrollo="marzo 2027, per la stagione 2027"),
    # --- Estonia ---------------------------------------------------------------------------------------------------
    # https://en.wikipedia.org/wiki/2026_Meistriliiga ; https://de.wikipedia.org/wiki/Meistriliiga_2026
    _f("Estonia", "Meistriliiga", 1, squadre=10, giornate=36, zone=((1, 1, "titolo"), (2, 3, "coppe"), (9, 9, "playout"), (10, 10, "retrocessione")),
       playoff="la 9ª allo spareggio andata e ritorno con la 2ª di Esiliiga",
       note="stagione 2026 (4 volte contro ognuna), finita a novembre; da verificare: formato 2027 non pubblicato; "
            "fonte: Wikipedia 2026 Meistriliiga, letta il 30/12/2026",
       ricontrollo="marzo 2027, per la stagione 2027"),
    # --- Lettonia --------------------------------------------------------------------------------------------------
    # https://lff.lv/files/documents/2310/Virsligas_reglaments_2026_.pdf (regolamento ufficiale, punti 4.1 e 8.5)
    # https://en.wikipedia.org/wiki/2026_Latvian_Higher_League
    _f("Latvia", "Virsliga", 1, squadre=10, giornate=36, zone=((1, 1, "titolo"), (2, 3, "coppe"), (9, 9, "playout"), (10, 10, "retrocessione")),
       playoff="la 9ª allo spareggio andata e ritorno con la 2ª della 1. liga (escluse le riserve)",
       note="stagione 2026 (quattro giri), finita a novembre; da verificare: numero di squadre 2027 (nel 2025 si parlava di 12); "
            "fonte: regolamento LFF Virslīga 2026 e Wikipedia 2026 Latvian Higher League, letti il 30/12/2026",
       ricontrollo="marzo 2027, per la stagione 2027"),
    # --- Lituania --------------------------------------------------------------------------------------------------
    # https://toplyga.lt/uploads/files/2026-sezono-TOPLYGA-cempionato-varzybu-nuostatai.pdf (regolamento ufficiale del 13/2/2026, punti 9.2, 9.12, 9.13, 10.1)
    # https://www.lrt.lt/naujienos/sportas/10/3011160/lff-patvirtino-2027-metu-toplygos-modeli-cempionate-10-komandu (4/8/2026: 10 squadre nel 2027)
    # https://en.wikipedia.org/wiki/2026_Toplyga ; https://www.rsssf.org/tablesl/lito2026.html
    _f("Lithuania", "A Lyga", 1, squadre=10, giornate=36, zone=((1, 1, "titolo"), (2, 3, "coppe"), (9, 9, "playout"), (10, 10, "retrocessione")),
       playoff="la 9ª allo spareggio andata e ritorno con la 2ª di I Lyga",
       note="nome ufficiale TOPLYGA; formato del regolamento 2026 (quattro giri); nel 2026 il Riteriai è stato escluso: 9 squadre e 32 gare; "
            "2027: 10 squadre confermate dalla LFF (4/8/2026); da verificare: giornate e retrocessioni del regolamento 2027; "
            "fonte: regolamento LFF TOPLYGA 2026 e lrt.lt, letti il 30/12/2026",
       ricontrollo="febbraio 2027, per la stagione 2027"),
    # --- Isole Faroe -----------------------------------------------------------------------------------------------
    # https://en.wikipedia.org/wiki/2026_Faroe_Islands_Premier_League ; https://rsssf.org/tablesf/far2026.html
    _f("Faroe-Islands", "Meistaradeildin", 1, squadre=10, giornate=27, zone=((1, 1, "titolo"), (2, 3, "coppe"), (9, 10, "retrocessione")),
       note="stagione 2026 (3 volte contro ognuna), finita il 31/10; nessuno spareggio; da verificare: formato 2027 non pubblicato; "
            "fonte: Wikipedia 2026 Faroe Islands Premier League e RSSSF, lette il 30/12/2026",
       ricontrollo="marzo 2027, per la stagione 2027"),
    # --- Lussemburgo ----------------------------------------------------------------------------------------------
    # https://en.wikipedia.org/wiki/2026–27_Luxembourg_National_Division
    # https://de.wikipedia.org/wiki/BGL_Ligue_2026/27 (16 squadre, 240 partite = 30 a squadra)
    # https://chronicle.lu/category/football/62167-flf-confirms-key-dates-for-2026-27-domestic-football-season (3/7/2026)
    _f("Luxembourg", "National Division", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (2, 2, "coppe"), (13, 14, "playout"), (15, 16, "retrocessione")),
       playoff="la 13ª con la 4ª e la 14ª con la 3ª di Division of Honour",
       note="da verificare: il posto in coppa della 3ª (nel 2025/26 c'era, la tabella 2026/27 segna solo la 2ª); "
            "fonte: Wikipedia 2026-27 Luxembourg National Division e BGL Ligue 2026/27, lette il 30/12/2026"),
    # --- Israele, 2ª serie ----------------------------------------------------------------------------------------
    # https://de.wikipedia.org/wiki/Liga_Leumit_2026/27 (296 partite = 30 + 7; fasi 1ª-8ª e 9ª-16ª)
    # https://en.wikipedia.org/wiki/2026–27_Liga_Leumit ; https://en.wikipedia.org/wiki/Liga_Leumit (scrive «punti dimezzati»)
    # https://rsssf.org/tablesi/isra2026.html (2025/26: punti portati interi)
    # https://www.ynet.co.il/sport/article/s1yhllnxll (piano di riforma, senza data: Leumit da 16 a 14, quattro retrocesse)
    _f("Israel", "Liga Leumit", 2, squadre=16, giornate=30, dopo="poi 7 nei gruppi (prime 8, ultime 8)", tagli=(8,),
       zone=((1, 2, "promozione"),),
       note="da verificare: retrocessioni 2026/27 (Wikipedia DE: ultime 2 dirette e 14ª allo spareggio; un piano di riforma citato da ynet ne prevedeva 4); "
            "da verificare: punti alla divisione (interi nel 2025/26 secondo RSSSF, «dimezzati» nella pagina generale Wikipedia); "
            "fonte: Wikipedia Liga Leumit 2026/27 (DE e EN), letta il 30/12/2026",
       ricontrollo="prima della divisione in gruppi (primavera 2027)"),
    # --- Azerbaigian ----------------------------------------------------------------------------------------------
    # https://www.azernews.az/sports/262374.html (14/8/2026: 12 squadre, tre giri, 33 gare, 11ª allo spareggio, ultima retrocessa)
    # https://rsssf.org/tablesa/azer2027.html (29/12/2026) ; https://en.wikipedia.org/wiki/2026–27_Azerbaijan_Premier_League
    _f("Azerbaijan", "Premyer Liqa", 1, squadre=12, giornate=33, zone=((1, 1, "titolo"), (2, 3, "coppe"), (11, 11, "playout"), (12, 12, "retrocessione")),
       playoff="la 11ª allo spareggio con la 2ª di First League",
       note="tre giri; fonte: Azernews (14/8/2026), RSSSF (29/12/2026) e Wikipedia 2026-27 Azerbaijan Premier League, lette il 30/12/2026"),
    # --- Kazakistan, 2ª serie ------------------------------------------------------------------------------------
    # https://rsssf.org/tablesk/kaz2026.html (21/11/2026: classifica finale, 14 squadre, 26 gare)
    # https://rsssf.org/tablesk/kaz2025.html (squadre giovanili dei club di Premier League non promuovibili)
    _f("Kazakhstan", "1. Division", 2, squadre=14, giornate=26, zone=((1, 2, "promozione"), (13, 14, "retrocessione")),
       note="stagione 2026, finita; le squadre riserva non possono salire (regola 2025; nel 2026 promosse 1ª e 3ª perché la 2ª era la riserva del Kairat); "
            "da verificare: regolamento ufficiale non trovato (promozioni e retrocessioni lette dalla classifica finale) e formato 2027; "
            "fonte: RSSSF Kazakhstan 2026 (21/11/2026), letta il 30/12/2026",
       ricontrollo="aprile 2027, per la stagione 2027"),
    # --- Uzbekistan, 2ª serie -----------------------------------------------------------------------------------
    # https://en.wikipedia.org/wiki/2026_Uzbekistan_Pro_League ; https://rsssf.org/tableso/oez2026.html
    # https://anhor.uz/uz/sport/superliga-proliga-2026-kr (24/2: 14 squadre, 26 gare)
    _f("Uzbekistan", "Pro League A", 2, squadre=14, giornate=26, zone=((1, 1, "promozione"), (2, 5, "playoff")),
       playoff="play-off 2ª-5ª, la vincente in gara secca contro una squadra di Super League",
       note="stagione 2026, finita a novembre; girone unico (la divisione A/B non esiste più: «Pro League A» è la seconda serie); "
            "da verificare: retrocessioni (RSSSF: 13ª retrocessa e 14ª esclusa; Wikipedia cita solo la 14ª) e formato 2027/28; "
            "fonte: Wikipedia 2026 Uzbekistan Pro League, RSSSF e anhor.uz, lette il 30/12/2026",
       ricontrollo="agosto 2027, per la stagione 2027/28"),
    # --- Africa ---------------------------------------------------------------------------------------------
    # https://www.yallakora.com/egyptian-league/3031/news/577867/ (comunicato della lega, dicembre 2026)
    # https://www.masrawy.com/sports/sports_news/details/2026/12/14/3093812/ (14/12/2026: 15 gare in tutto nel gruppo titolo, 91 nel gruppo salvezza)
    # https://www.youm7.com/story/2026/12/18/ (.../7660284: punti ne' azzerati ne' divisi) ; https://en.wikipedia.org/wiki/2026–27_Egyptian_Premier_League (coppe)
    # 15 gare fra 6 squadre = 5 giornate, 91 gare fra 14 squadre = 13 giornate (girone di sola andata): conto esatto sui numeri ufficiali
    _f("Egypt", "Premier League", 1, squadre=20, giornate=19, dopo="poi 5 nel gruppo titolo (prime 6) o 13 nel gruppo salvezza (7ª-20ª)", tagli=(6,), punti_fase="interi",
       gruppi={"Championship Group": ((1, 1, "titolo"), (2, 3, "coppe")), "Relegation Group": ((-4, -1, "retrocessione"),)},
       note="prima fase fino al 20/2/2027, seconda dall'8/3/2027, sola andata; 4 retrocesse, nel 2027/28 19 squadre; giornate della seconda fase ricavate dalle 15 e 91 gare "
            "annunciate dalla lega; fonte: comunicato della lega su Masrawy del 14/12/2026, Youm7 del 18/12/2026 (punti interi), Wikipedia 2026-27 (coppe), letti il 30/12/2026"),
    # https://fr.wikipedia.org/wiki/Championnat_du_Maroc_de_football_2026-2027
    # https://en.le360.ma/sports/botola-expansion-dropped-as-morocco-keeps-16-team-league-for-2026-27-season_2TLVQEMCZND5XD4B5DPWCMM2XA/ (16 squadre, 30 gare)
    _f("Morocco", "Botola Pro", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (2, 3, "coppe"), (13, 14, "playout"), (15, 16, "retrocessione")),
       note="tabella unica; 13ª e 14ª agli spareggi andata e ritorno con 3ª e 4ª di Botola 2; un posto in coppa anche alla vincitrice della Coppa del Trono; "
            "fonte: Wikipedia (fr) 2026-2027 e Le360 (agosto 2026), letti il 30/12/2026"),
    # https://panafricafootball.com/article/ethiopian-premier-league-schedule-26-27 (18/9/2026: 18 squadre, 4 retrocesse)
    # https://www.betexplorer.com/football/ethiopia/premier-league/fixtures/ (calendario fino alla giornata 34, 29/5/2027)
    _f("Ethiopia", "Premier League", 1, squadre=18, giornate=34, zone=((1, 1, "titolo"), (15, 18, "retrocessione")),
       note="andata e ritorno in sedi scelte dalla lega, non in casa e fuori; 4 retrocesse, dal 2027/28 16 squadre; "
            "fonte: Pan-Africa Football del 18/9/2026 (squadre, retrocesse) e calendario BetExplorer (34 giornate, fino al 29/5/2027), letti il 30/12/2026"),
    # https://chancoradio.mw/table/fdh-bank-premiership-2026-2027/ (13/12/2026: 16 squadre, 14ª-16ª retrocesse)
    # https://sulommw.com/second-round-of-the-2026-27-fdh-bank-premiership-to-kick-off-on-10-october/ ; https://en.wikipedia.org/wiki/Super_League_of_Malawi (30 gare)
    _f("Malawi", "Super League", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (14, 16, "retrocessione")),
       note="stagione 2026/27 dal 25/4/2026 a febbraio-marzo 2027 (240 gare); le prime 8 alla coppa Airtel Top 8; "
            "fonte: tabella Chanco Radio del 13/12/2026, lega SULOM e Wikipedia (Super League of Malawi), lette il 30/12/2026",
       ricontrollo="aprile 2027, con la stagione nuova (il calendario passa ad agosto-maggio)"),
    # https://www.soccer24.co.zw/2026/12/17/2027-castle-lager-psl-fixtures-zimbabwe/ (306 gare nel 2027; letta solo nei risultati di ricerca)
    # https://en.wikipedia.org/wiki/2026_Zimbabwe_Premier_Soccer_League ; https://en.wikipedia.org/wiki/Zimbabwe_Premier_Soccer_League (18 squadre, 34 gare)
    _f("Zimbabwe", "Premier Soccer League", 1, squadre=18, giornate=34, zone=((1, 1, "titolo"),),
       note="stagione 2027 dal 26-28/2/2027, 306 gare (18 squadre, 34 giornate); da verificare: retrocesse del 2027 (nel 2026 sono state 4, 15ª-18ª); "
            "fonte: Soccer24 del 17/12/2026 e Wikipedia 2026, lette il 30/12/2026",
       ricontrollo="febbraio 2027, prima del via, per le retrocesse"),
    # https://www.ghanafa.org/gfa-unveils-2026-27-premier-league-calendar-with-september-kick-off ; https://www.myjoyonline.com/ghana-premier-league-2026-27-what-to-expect-from-the-new-season/
    # https://en.wikipedia.org/wiki/2026–27_Ghana_Premier_League (zone 1 e 16-18)
    _f("Ghana", "Premier League", 1, squadre=18, giornate=34, zone=((1, 1, "titolo"), (16, 18, "retrocessione")),
       note="la 1ª in Champions africana, nessun altro posto in coppa dalla classifica; "
            "fonte: federazione GFA e MyJoyOnline del 20/8/2026 (squadre, giornate), Wikipedia 2026-27 (zone), lette il 30/12/2026"),
    # --- Asia -----------------------------------------------------------------------------------------------
    # https://kuwait-fa.org/wp-content/uploads/2026/08/competition26-27.pdf (regolamento ufficiale del 9/8/2026, articoli 12 e 20)
    # https://en.wikipedia.org/wiki/2026–27_Kuwaiti_Premier_League
    _f("Kuwait", "Premier League", 1, squadre=12, giornate=22, zone=((1, 1, "titolo"), (2, 4, "coppe"), (11, 12, "retrocessione")),
       note="andata e ritorno, niente terzo girone; 1ª-3ª alle coppe internazionali, 4ª (e in seconda battuta la 5ª) alla coppa del Golfo; "
            "fonte: regolamento della federazione del 9/8/2026, letto il 30/12/2026"),
    # https://en.wikipedia.org/wiki/2026–27_Lebanese_Premier_League ; https://www.annahar.com/sports/341441/ (31/8/2026: gruppi da 6, altre 10 gare, punti dimezzati)
    _f("Lebanon", "Premier League", 1, squadre=12, giornate=22, dopo="poi 10 nei gruppi da 6 (punti dimezzati)", tagli=(6,), dimezzati=True,
       zone=((1, 1, "titolo"), (11, 12, "retrocessione")),
       note="mezzo punto arrotondato per eccesso; 2 retrocesse (decisione della federazione del 26/8/2026); "
            "fonte: Wikipedia 2026-27 e An-Nahar del 31/8/2026, letti il 30/12/2026"),
    # https://www.qfa.qa/competition/league/qatar-stars-league (12 squadre, andata e ritorno, 11ª spareggio, 12ª retrocessa) ; https://en.wikipedia.org/wiki/2026–27_Qatar_Stars_League
    _f("Qatar", "Stars League", 1, squadre=12, giornate=22, zone=((1, 1, "titolo"), (2, 3, "coppe"), (11, 11, "playout"), (12, 12, "retrocessione")),
       note="11ª allo spareggio con la 2ª della seconda serie; 5ª e 6ª alla coppa del Golfo, un posto alla vincitrice della coppa nazionale; "
            "fonte: federazione QFA (formato, 22 giornate = andata e ritorno fra 12) e Wikipedia 2026-27 (coppe), lette il 30/12/2026"),
    # https://www.nesabishii.com/news/zuqiu/3255.html (calendario 2027 della federazione: 30 giornate, 26/2-23/10)
    # https://www.thepaper.cn/newsDetail_forward_34448527 (10/11/2026: 16 squadre, 2 promosse e 2 retrocesse) ; https://en.wikipedia.org/wiki/2027_Chinese_Super_League
    _f("China", "Super League", 1, squadre=16, giornate=30, zone=((1, 1, "titolo"), (15, 16, "retrocessione")),
       note="stagione 2027 dal 26/2 al 23/10/2027; da verificare: posti nelle coppe asiatiche oltre la 1ª ed eventuali penalizzazioni; "
            "fonte: calendario della federazione (novembre 2026), The Paper sulla riunione della lega del 10/11/2026, Wikipedia 2027, letti il 30/12/2026",
       ricontrollo="febbraio 2027, prima del via, per i posti nelle coppe e le penalizzazioni"),
    # https://c.m.163.com/news/a/LBDCI9AR0556BPN5.html (2027: 16 squadre, 30 giornate, 6/3-6/11, 1,5 retrocesse) ; https://www.nesabishii.com/news/zuqiu/3255.html
    # https://en.wikipedia.org/wiki/2026_China_League_One
    _f("China", "League One", 2, squadre=16, giornate=30, zone=((1, 2, "promozione"), (15, 15, "playout"), (16, 16, "retrocessione")),
       note="stagione 2027 dal 6/3 al 6/11/2027; 15ª allo spareggio con la 4ª di League Two; nel 2026 lo spareggio era della 14ª e scendevano 15ª e 16ª; dal 2028 18 squadre; "
            "fonte: NetEase sulla riunione della lega del 10/11/2026 e calendario della federazione, letti il 30/12/2026",
       ricontrollo="febbraio 2027, prima del via"),
    # https://www.mongolianfootball.com/single-post/2026-interim-league-matchday-1-concludes ; https://www.mongolianfootball.com/single-post/season-recap-mff-interim-league-2026
    # Stagione finita a meta' novembre 2026. Il 2027 parte ad aprile con 10 squadre: formato non pubblicato
    _f("Mongolia", "Premier League", 1, squadre=9, giornate=8, dopo="poi gruppi 1ª-5ª e 6ª-9ª, andata e ritorno", tagli=(5,), zone=((1, 1, "titolo"),),
       note="stagione di passaggio 2026 (settembre-novembre), finita, nessuna retrocessione; il 2027 parte ad aprile con 10 squadre; "
            "da verificare: formato 2027, punti alla divisione 2026 e gare totali (una fonte dice 14 per squadra, il gruppo 1ª-5ª ne darebbe 16); "
            "fonte: Mongolian Football Central (settembre e novembre 2026), letta il 30/12/2026",
       ricontrollo="fine marzo 2027, per la stagione 2027"),
    # https://en.wikipedia.org/wiki/2026_K_League_2 ; https://www.newspim.com/news/view/20261027001017 (play-off, 27/10/2026)
    # 2027: https://www.news1.kr/sports/soccer/6403498 (30/12/2026, Paju escluso) ; https://en.wikipedia.org/wiki/2027_K_League_2 (14 squadre e 39 giornate, senza fonte citata)
    _f("South-Korea", "K League 2", 2, squadre=17, giornate=32, zone=((1, 2, "promozione"), (3, 6, "playoff")),
       playoff="3ª-6ª e 4ª-5ª, poi finale, gara secca in casa della meglio piazzata",
       note="stagione 2026, finita, nessuna retrocessa (lo spareggio con la terza serie non si è giocato); da verificare per il 2027 (via il 27/2): squadre "
            "(14 dopo l'esclusione di Paju del 30/12/2026), giornate (39 secondo Wikipedia, senza conferma della lega), promozioni; il Sangmu non può salire; "
            "fonte: Wikipedia 2026, Newspim del 27/10/2026, News1 del 30/12/2026, lette il 30/12/2026",
       ricontrollo="febbraio 2027, prima del via, per la stagione 2027"),
    # https://www.fathailand.org/news-detail/KxpY8 (3/12/2026: 18 squadre, 1ª-2ª promosse, 3ª-6ª play-off) ; https://soccerthai.com/league/thai-league-2/ (34 giornate, 3 retrocesse)
    # https://en.wikipedia.org/wiki/2026–27_Thai_League_2 (zone 16-18)
    _f("Thailand", "Thai League 2", 2, squadre=18, giornate=34, zone=((1, 2, "promozione"), (3, 6, "playoff"), (16, 18, "retrocessione")),
       playoff="3ª-6ª e 4ª-5ª, poi finale, andata e ritorno",
       note="fonte: federazione FAT del 3/12/2026 (promozioni, play-off), SoccerThai e Wikipedia 2026-27 (34 giornate, 3 retrocesse), lette il 30/12/2026"),
    # --- Europa ---------------------------------------------------------------------------------------------
    # https://www.mynewsdesk.com/se/sef/pressreleases/spelordningen-klar-foer-superettan-2027-3491251 (23/12/2026: 2027, 16 squadre, 30 giornate, 3/4-6/11)
    # https://en.wikipedia.org/wiki/2026_Superettan (zone)
    _f("Sweden", "Superettan", 2, squadre=16, giornate=30, zone=((1, 2, "promozione"), (3, 4, "playoff"), (13, 14, "playout"), (15, 16, "retrocessione")),
       playoff="3ª contro 4ª, la vincente allo spareggio con una squadra di Allsvenskan",
       note="squadre e giornate della stagione 2027 (dal 3-4/4 al 6/11/2027); zone della stagione 2026, da verificare: nessun cambio per il 2027; "
            "13ª e 14ª allo spareggio andata e ritorno con le seconde di Ettan; fonte: lega SEF del 23/12/2026 e Wikipedia 2026, lette il 30/12/2026",
       ricontrollo="marzo 2027, prima del via, per le zone"),
    # https://www.fotball.no/turneringer/obosligaen/2026/slik-spilles-obos-ligaen-2027 (23/12/2026: 16 squadre, 30 giornate) ; https://no.wikipedia.org/wiki/OBOS-ligaen_2027 (zone 2027)
    # https://en.wikipedia.org/wiki/2026_Norwegian_First_Division (formato dei play-off)
    _f("Norway", "1. Division", 2, squadre=16, giornate=30, zone=((1, 2, "promozione"), (3, 6, "playoff"), (14, 14, "playout"), (15, 16, "retrocessione")),
       playoff="5ª-6ª, poi contro la 4ª, poi contro la 3ª, gara secca; la vincente allo spareggio andata e ritorno con la 14ª di Eliteserien",
       note="stagione 2027 dal 3-5/4 al 7/11/2027; formato dei play-off della stagione 2026; "
            "fonte: federazione NFF del 23/12/2026 e Wikipedia (no) 2027, lette il 30/12/2026",
       ricontrollo="marzo 2027, prima del via, per il formato dei play-off"),
    # https://sportske.net/vest/domaci-fudbal/nikad-jaca-prva-liga-srbije-raspored-i-propozicije-za-sezonu-2026-27-577293 (19/6/2026) ; https://fkjagodina.org.rs/prva-liga-srbije/ (punti)
    # https://en.wikipedia.org/wiki/2026–27_Serbian_First_League
    _f("Serbia", "Prva Liga", 2, squadre=16, giornate=30, dopo="poi 5 (prime 6) o 9 (7ª-16ª)", tagli=(6,), punti_fase="interi",
       zone=((1, 2, "promozione"), (11, 16, "retrocessione")),
       note="sola andata nella seconda fase; 6 retrocesse; promozione con licenza, niente spareggi; "
            "fonte: Sportske.net del 19/6/2026 (formato), sito FK Jagodina (punti interi), Wikipedia 2026-27, letti il 30/12/2026"),
    # https://sport-vt.com/okontchatelno-vtora-liga-ot-18-otbora-5-1-izpadat.html (29/6/2026, dal regolamento della federazione) ; https://vtoraliga.bg/programa/ (34 giornate, 29/5/2027)
    # https://www.gol.bg/a/295-b-grupa/453420-iztegliha-zhrebiya-za-vtora-liga (29/6/2026) ; https://en.wikipedia.org/wiki/2026–27_Second_Professional_Football_League_(Bulgaria) (zone)
    # Un altro articolo dello stesso giorno (gol.bg 453396) dice 4 retrocesse e 14ª allo spareggio: smentito dalle tre fonti qui sopra
    _f("Bulgaria", "Second League", 2, squadre=18, giornate=34, zone=((1, 1, "promozione"), (2, 3, "playoff"), (13, 13, "playout"), (14, 18, "retrocessione")),
       playoff="2ª e 3ª allo spareggio con 13ª e 12ª della Prima lega",
       note="CSKA Sofia II e Ludogorets II non possono salire; 13ª allo spareggio con una squadra di Terza lega; dal 2027/28 16 squadre; "
            "fonte: Sport-VT del 29/6/2026 (regolamento della federazione), sito vtoraliga.bg, Wikipedia 2026-27, letti il 30/12/2026"),
    # https://uk.wikipedia.org/wiki/Чемпіонат_України_з_футболу_2026—2027:_перша_ліга ; https://pfl.ua/news/1699 (lega: 16 squadre, andata e ritorno)
    _f("Ukraine", "Persha Liga", 2, squadre=16, giornate=30, zone=((1, 2, "promozione"), (3, 4, "playoff"), (13, 14, "playout"), (15, 16, "retrocessione")),
       playoff="3ª e 4ª allo spareggio andata e ritorno con 14ª e 13ª di Premier League",
       note="13ª e 14ª allo spareggio con 3ª e 4ª di Seconda lega; "
            "fonte: lega PFL (giugno 2026) e Wikipedia (uk) 2026-2027, lette il 30/12/2026"),
    # https://lt.wikipedia.org/wiki/2026_m._LFF_I_lyga (formato 2026)
    # https://www.lff.lt/lff-vykdomasis-komitetas-patvirtino-2027-m-lietuvos-futbolo-lygu-modeli-toplygoje-10-komandu-i-lygoje-ir-ii-lygos-a-divizione-po-16/ (4/8/2026: 16 squadre anche nel 2027)
    _f("Lithuania", "1 Lyga", 2, squadre=16, giornate=30, zone=((1, 1, "promozione"), (2, 2, "playoff"), (14, 14, "playout"), (15, 16, "retrocessione")),
       playoff="la 2ª allo spareggio andata e ritorno con la 9ª della massima serie",
       note="stagione 2026, finita; nel 2027 ancora 16 squadre; da verificare per il 2027: giornate e zone; 14ª allo spareggio con una squadra di Seconda lega; ci sono squadre riserva; "
            "fonte: Wikipedia (lt) 2026 e federazione LFF del 4/8/2026, lette il 30/12/2026",
       ricontrollo="fine febbraio 2027, dopo le licenze del 17/2/2027"),
    # --- Nord e Centro America, Caraibi -------------------------------------------------------------------
    # https://en.wikipedia.org/wiki/2026_Canadian_Premier_League_season
    _f("Canada", "Canadian Premier League", 1, squadre=8, giornate=28, zone=((1, 4, "playoff"),),
       playoff="semifinali andata e ritorno, finale secca in casa della meglio piazzata",
       note="stagione 2026, finita il 21/11 (4 volte contro ognuna); la 1ª della stagione regolare va in Concacaf Champions Cup. "
            "Fonte: Wikipedia 2026 CPL season, controllato 30/12/2026. da verificare: formato 2027 non ancora pubblicato",
       ricontrollo="marzo 2027, per la stagione 2027"),
    # https://en.wikipedia.org/wiki/2026_USL_Championship_season
    # https://www.oursportscentral.com/services/releases/usl-championship-confirms-2026-season-structure/n-6307745
    _f("USA", "USL Championship", 2, squadre=25, giornate=30, gironi=2, zone=((1, 8, "playoff"),),
       playoff="prime 8 di ogni conference, quarti, semifinali e finale di conference e finale, tutto gara secca",
       note="stagione 2026, finita il 21/11: due conference (Est 13 squadre, Ovest 12), zone per conference; nessuna retrocessione indicata "
            "dalla fonte. Fonte: Wikipedia 2026 USL Championship season, controllato 30/12/2026. "
            "da verificare: squadre e formato 2027 non ancora pubblicati",
       ricontrollo="febbraio 2027, per la stagione 2027"),
    # https://emisorasunidas.com/deportes/2026/11/28/antigua-y-municipal-son-los-semifinalistas-del-apertura-2026/
    # https://www.clarosports.com/centroamerica/futbol-cenam/la-liga-nacional-de-guatemala-cambia-su-formato-para-el-torneo-apertura-2026/
    # https://agn.gt/liga-nacional-de-guatemala-calendario-de-la-fase-final-del-apertura-2026
    # https://en.wikipedia.org/wiki/Liga_Guate  https://agn.gt/como-funciona-el-descenso-en-la-liga-nacional-de-guatemala/ (regola 2025/26)
    _f("Guatemala", "Liga Nacional", 1, squadre=12, giornate=22,
       zone=((1, 2, "playoff", "le semifinali dirette (prime 2)"), (3, 6, "playoff", "il turno preliminare (3ª-6ª)")),
       tabella_annuale="retrocessione sulla tabella accumulata Apertura + Clausura: non calcolata",
       playoff="3ª-6ª e 4ª-5ª andata e ritorno, poi semifinali e finale andata e ritorno; a parità passa la meglio piazzata, finale esclusa",
       note="22 giornate per torneo; dal 2026/27 passano in 6 e non più in 8. Fonte: Emisoras Unidas 28/11/2026, Claro Sports 20/6/2026, "
            "AGN 1/12/2026, controllato 30/12/2026. da verificare: numero di retrocesse 2026/27 (AGN per il 2025/26: ultime 2; "
            "Wikipedia: 12ª retrocessa e 10ª-11ª allo spareggio) e posti in Copa Centroamericana",
       ricontrollo="aprile 2027, per la retrocessione"),
    # https://www.elsalvador.com/?p=1284553
    # https://en.wikipedia.org/wiki/2026%E2%80%9327_Primera_Divisi%C3%B3n_de_El_Salvador
    # https://diario.elmundo.sv/deportes/fesfut-anuncia-que-primera-division-tendra-10-equipos-y-lanza-una-nueva-liga-de-ascenso
    _f("El-Salvador", "Primera Division", 1, squadre=12, giornate=22,
       zone=((1, 2, "playoff", "le semifinali dirette (prime 2)"), (3, 6, "playoff", "i quarti (3ª-6ª)")),
       tabella_annuale="coppe (terzo posto) e retrocessione sulla tabella accumulata Apertura + Clausura: non calcolate",
       playoff="quarti (3ª-6ª e 4ª-5ª) e semifinali andata e ritorno, finale secca; a parità passa la meglio piazzata",
       note="22 giornate per torneo; campioni di Apertura e Clausura in Copa Centroamericana. Fonte: elsalvador.com 21/7/2026 e "
            "Wikipedia 2026/27, controllato 30/12/2026. da verificare: se e quante squadre retrocedono nel 2026/27 (promozioni bloccate "
            "nel 2026/27 e 2027/28, massima serie da ridurre a 10: El Mundo 7/5/2026)",
       ricontrollo="aprile 2027, per la retrocessione"),
    # https://www.laprensa.hn/deportes/torneo-apertura-nuevo-formato-grupos-liguilla-repechaje-liga-nacional-EA31575537
    # https://www.laprensa.hn/deportes/formato-liga-nacional-descenso-torneo-apertura-2026-DE31178209
    # https://en.wikipedia.org/wiki/2026%E2%80%9327_Honduran_Liga_Nacional
    _f("Honduras", "Liga Nacional", 1, squadre=12, giornate=16,
       zone=((1, 2, "playoff", "le semifinali dirette (prime 2)"), (3, 6, "playoff", "il repechaje (3ª-6ª)"), (12, 12, "playout")),
       tabella_annuale="solo per le coppe (campioni dei due tornei e le 2 migliori della tabella aggregata): non calcolate",
       playoff="repechaje (3ª-6ª e 4ª-5ª), semifinali e finale andata e ritorno; niente più triangolari",
       note="due gruppi da 6 ma classifica unica: 10 partite nel gruppo e 6 con l'altro. L'ultima dell'Apertura e l'ultima del Clausura allo "
            "spareggio, chi perde retrocede; ultima in entrambi: retrocessa diretta; l'ultima dell'Apertura si salva se arriva alle "
            "semifinali del Clausura e il posto passa alla penultima. Fonte: La Prensa 22/6 e 31/7/2026, Wikipedia 2026/27 "
            "(stesso formato nel Clausura), controllato 30/12/2026"),
    # https://rsssf.org/tablesn/nica2027.html  https://en.wikipedia.org/wiki/2026%E2%80%9327_Liga_Primera
    _f("Nicaragua", "Primera Division", 1, squadre=10, giornate=18,
       zone=((1, 2, "playoff", "le semifinali dirette (prime 2)"), (3, 6, "playoff", "il repechaje (3ª-6ª)")),
       tabella_annuale="retrocessione sulla tabella generale Apertura + Clausura: non calcolata",
       playoff="repechaje gara secca (3ª-6ª e 4ª-5ª), semifinali e finale andata e ritorno",
       note="18 giornate per torneo. Fonte: RSSSF 21/12/2026, controllato 30/12/2026. da verificare: retrocessione 2026/27 (nel 2025/26 ultima "
            "retrocessa e penultima allo spareggio con la 2ª della Liga Ascenso) e posti in Copa Centroamericana",
       ricontrollo="aprile 2027, per la retrocessione"),
    # https://www.teletica.com/nacional/primera-division-volvera-a-tener-12-equipos-hasta-dentro-de-un-ano_409653
    # https://www.nacion.com/puro-deporte/estas-son-todas-las-fechas-de-diciembre-para-el/DMDEHQROP5FMPMW36IYOIN675U/story/
    # https://www.nacion.com/puro-deporte/los-clubes-grandes-que-han-luchado-por-no/LTGPDBQ2ZRAUPARLV6SL7XZJN4/story/ (tabella accumulata)
    _f("Costa-Rica", "Primera División", 1, squadre=10, giornate=18, zone=((1, 4, "playoff", "le semifinali (prime 4)"),),
       tabella_annuale="retrocessione sulla tabella accumulata Apertura + Clausura: non calcolata",
       playoff="semifinali e finale di seconda fase andata e ritorno; se non la vince la 1ª della stagione regolare, gran finale andata e ritorno contro di lei",
       note="18 giornate per torneo; il 1° posto vale la gran finale. Fonte: Teletica 28/5/2026, La Nación dicembre 2026, controllato 30/12/2026. "
            "da verificare: numero di retrocesse 2026/27 (ritorno a 12 squadre nel 2027/28 allo studio) e posti in Copa Centroamericana",
       ricontrollo="aprile 2027, per la retrocessione"),
    # https://www.panamaamerica.com.pa/deportes/veraguas-ante-arabe-tauro-contra-cai-en-playoffs-1282109
    # https://www.panamaamerica.com.pa/deportes/tauro-ante-plaza-amador-y-san-francisco-frente-arabe-unido-asi-se-jugaran-las-semifinales-de-la-lpf-1282299
    # https://www.panamaamerica.com.pa/arabe-unido-y-plaza-amador-van-por-el-titulo-de-apertura-2026-1282737
    # https://en.wikipedia.org/wiki/Liga_LPF
    _f("Panama", "Liga Panameña de Fútbol", 1, squadre=12, giornate=16, gironi=2,
       zone=((1, 1, "playoff", "la semifinale diretta (prima della conference)"), (2, 3, "playoff", "il repechaje (2ª-3ª della conference)")),
       playoff="repechaje gara secca (2ª di una conference contro 3ª dell'altra), semifinali andata e ritorno, finale secca",
       note="due conference da 6 (Este, Oeste), zone per conference; 16 giornate per torneo: 10 nella conference e 6 con l'altra. Stagione "
            "2026/27: Apertura luglio-dicembre 2026, Clausura 2027 (il fornitore ha i nomi invertiti). Fonte: Panamá América 15, 19/11 e "
            "dicembre 2026, Wikipedia Liga LPF, controllato 30/12/2026. da verificare: retrocessione (Wikipedia si contraddice: sospesa dal "
            "2021, oppure ultima della tabella aggregata) e posti in Copa Centroamericana",
       ricontrollo="gennaio 2027, per la retrocessione"),
    # https://zolfm.com/noticia/liga-dominicana-de-futbol-2026-2027-inicia-el-22-de-agosto
    # https://rsssf.org/tablesd/domrep2027.html
    _f("Dominican-Republic", "Liga Mayor", 1, squadre=8, giornate=14, zone=((1, 4, "playoff", "le semifinali (prime 4)"),),
       playoff="semifinali e finale andata e ritorno",
       note="Apertura (22/8-13/12/2026) e Clausura (9/1-17/4/2027), 14 giornate per torneo. Fonte: ZolFM 1/7/2026 e RSSSF 16/12/2026, "
            "controllato 30/12/2026. da verificare: retrocessione, posti in Caribbean Cup ed eventuale finale tra i campioni dei due tornei",
       ricontrollo="aprile 2027, per coppe e retrocessione"),
    # https://en.wikipedia.org/wiki/2026%E2%80%9327_Liga_de_Expansi%C3%B3n_MX_season
    _f("Mexico", "Liga de Expansión MX", 2, squadre=16, giornate=15, zone=((1, 8, "playoff", "la liguilla (prime 8)"),),
       tabella_annuale="nessuna promozione né retrocessione (sospese); tabella dei quozienti solo per le multe",
       playoff="quarti, semifinali e finale andata e ritorno; a parità nei quarti e in semifinale passa la meglio piazzata; niente play-in",
       note="15 giornate per torneo, Clausura con lo stesso formato; l'ultima della tabella dei quozienti non può giocare la liguilla del "
            "Clausura 2027. Fonte: Wikipedia 2026/27, controllato 30/12/2026"),
    # --- Sud America ----------------------------------------------------------------------------------------
    # https://en.wikipedia.org/wiki/2027_Liga_AUF_Uruguaya
    # https://www.espn.com.ar/futbol/uruguay/nota/_/id/17673942/fixture-torneo-inicial-penarol-nacional-copa-liga-auf-2027-fecha-hora-resultados-partidos
    # https://en.wikipedia.org/wiki/2026_Liga_AUF_Uruguaya
    _f("Uruguay", "Primera División - Apertura", 1, squadre=16, giornate=15, zone=((1, 1, "titolo", "il primo posto dell'Apertura"),),
       tabella_annuale="titolo e coppe sulla tabella annuale (Copa de la Liga + Apertura + Clausura), retrocessione delle ultime 3 sulla media "
                       "punti 2026 e 2027: non calcolati",
       playoff="vincitrice Apertura contro vincitrice Clausura in semifinale secca, poi finale andata e ritorno con la 1ª della tabella annuale",
       note="stagione 2027: Copa de la Liga AUF (ex Intermedio, 2 gruppi da 8, 7 giornate) dal 22/1 al 14/3, Apertura 20/3-4/7 (girone unico di "
            "sola andata), Clausura agosto-novembre. Fonte: ESPN 24/12/2026 e Wikipedia 2027, controllato 30/12/2026. da verificare: fase "
            "finale 2027 (scritta quella giocata nel 2026)",
       ricontrollo="marzo 2027, prima dell'Apertura"),
    # https://en.wikipedia.org/wiki/2026_Uruguayan_Segunda_Divisi%C3%B3n_season
    # https://www.elobservador.com.uy/futbol/el-fixture-la-segunda-division-2026-mira-como-se-jugara-la-temporada-del-ascenso-los-cruces-del-torneo-competencia-y-la-fase-regular-n6035773
    _f("Uruguay", "Segunda División", 2, squadre=14, giornate=26, zone=((1, 2, "promozione"), (3, 6, "playoff")),
       tabella_annuale="posizioni sulla tabella annuale (Torneo Competencia + fase regolare); retrocessione delle ultime 2 sulla media punti di 2 "
                       "stagioni: non calcolata",
       playoff="semifinali e finale andata e ritorno per la terza promozione",
       note="stagione 2026, finita il 5/12: prima il Torneo Competencia (2 gruppi da 7, 6 giornate, i punti si portano), poi 26 giornate. "
            "Il campione del Competencia va ai play-off: se non è tra le prime 6 prende il posto della 6ª. Fonte: El Observador 27/2/2026 e "
            "Wikipedia 2026, controllato 30/12/2026. da verificare: formato 2027 (proposta di passare a 16 squadre, non confermata)",
       ricontrollo="febbraio 2027, per la stagione 2027"),
    # https://en.wikipedia.org/wiki/2026_Liga_1_(Peru)
    # https://libero.pe/futbol-peruano/liga-1/2026/12/25/liga-1-2027-formato-como-se-jugara-torneo-cuando-empieza-futbol-peruano-1953644
    _f("Peru", "Primera División", 1, squadre=18, giornate=17, zone=((1, 1, "titolo", "il primo posto del torneo"),),
       tabella_annuale="play-off, coppe e retrocessione (ultime 2) sulla tabella accumulata Apertura + Clausura: non calcolati",
       playoff="vincitrici di Apertura e Clausura (se tra le prime 8 dell'accumulata) e le 2 migliori dell'accumulata: semifinali e finale "
               "andata e ritorno; chi vince un torneo ed è 1ª nell'accumulata va in finale",
       note="stagione 2026, finita il 13/12: 17 giornate per torneo. Fonte: Wikipedia 2026 Liga 1, controllato 30/12/2026. da verificare: formato "
            "2027 non deciso (due gruppi zonali e 3 retrocessioni solo proposti: Líbero 25/12/2026; via previsto il 22-23/1)",
       ricontrollo="gennaio 2027, prima del via della stagione 2027"),
    # https://en.wikipedia.org/wiki/2026_Liga_FUTVE
    _f("Venezuela", "Primera División", 1, squadre=14, giornate=13, dopo="poi 6 nei quadrangolari (prime 8)",
       zone=((1, 8, "playoff", "i quadrangolari (prime 8)"),), punti_fase="da_zero", gruppi={"Quadrangular": ((1, 1, "finale"),)},
       tabella_annuale="coppe e retrocessione (ultima) sulla tabella aggregata delle due fasi regolari: non calcolate",
       playoff="2 quadrangolari da 4 andata e ritorno, vincitrici in finale secca; gran finale andata e ritorno tra i campioni di Apertura e Clausura",
       note="stagione 2026, finita il 12/12: 13 giornate per torneo. Fonte: Wikipedia 2026 Liga FUTVE, controllato 30/12/2026. da verificare: "
            "formato 2027 non ancora pubblicato",
       ricontrollo="gennaio 2027, per la stagione 2027"),
    # https://www.noticiascaracol.com/golcaracol/futbol-colombiano/arranca-el-torneo-de-ascenso-en-colombia-y-asi-se-jugara-guia-para-entenderlo-so35
    # https://www.winsports.co/futbol-colombiano/noticias/ojo-con-la-reclasificacion-asi-se-definiran-los-ascensos-en-el-fpc-453455
    # https://www.publimetro.co/deportes/2026/11/28/con-el-ascenso-del-quindio-quienes-disputaran-el-segundo-ascenso-en-el-futbol-colombiano/
    # https://www.winsports.co/futbol-colombiano/noticias/calendario-completo-de-cuadrangulares-del-torneo-betplay-2026-2-473429
    _f("Colombia", "Primera B", 2, squadre=16, giornate=15, dopo="poi 6 nei quadrangolari (prime 8)",
       zone=((1, 8, "playoff", "i quadrangolari (prime 8)"),), gruppi={"Quadrangular": ((1, 1, "finale"),)},
       tabella_annuale="promozioni (2) decise a fine anno con i campioni dei due tornei e la tabella di riclassificazione: non calcolate; "
                       "nessuna retrocessione indicata dalle fonti",
       playoff="2 quadrangolari da 4 andata e ritorno, vincitrici in finale andata e ritorno; a fine anno gran finale tra i due campioni e "
               "spareggio andata e ritorno per la seconda promozione",
       note="stagione 2026, finita l'8/12: 15 giornate per torneo. Il campione di un torneo che è 1° o 2° nella riclassificazione sale diretto "
            "(Quindío), senza gran finale. Fonte: Gol Caracol 22/1/2026, Win Sports e Publimetro novembre 2026, controllato 30/12/2026. "
            "da verificare: partenza da zero punti nei quadrangolari (prime 2 con il «punto invisibile») e formato 2027 della B",
       ricontrollo="gennaio 2027, per la stagione 2027"),
    # https://www.primicias.ec/deportes/ligapro/asi-quedaron-definidos-hexagonales-ascenso-descenso-serie-b-ligapro-130276/
    # https://www.elcomercio.com/deportes/futbol/serie-b-ecuador-ascenso-tres-filiales/
    _f("Ecuador", "Liga Pro Serie B", 2, squadre=12, giornate=22, dopo="poi 10 negli esagonali (prime 6, ultime 6)", tagli=(6,), punti_fase="interi",
       gruppi={"Promotion Group": ((1, 2, "promozione"),), "Relegation Group": ((-2, -1, "retrocessione"),)},
       note="stagione 2026, finita a fine ottobre; le squadre filiali (Independiente Juniors, San Antonio) non possono salire: il posto passa alla "
            "successiva. Fonte: Primicias 14/8/2026, controllato 30/12/2026. da verificare: formato 2027 della Serie B (la riforma approvata il "
            "29/9/2026 riguarda la Serie A)",
       ricontrollo="febbraio 2027, per la stagione 2027"),
    # https://www.lanacion.com.py/futboledicion-impresa/2026/12/15/el-fixture-ya-fue-elaborado/
    # https://en.wikipedia.org/wiki/2026_APF_Divisi%C3%B3n_Intermedia
    _f("Paraguay", "Division Intermedia", 2, squadre=16, giornate=30, zone=((1, 2, "promozione"),),
       tabella_annuale="retrocessione delle ultime 3 sulla media punti di 3 stagioni: non calcolata",
       note="stagione 2027, dal 26/3 al 30/10, stesso formato del 2026: girone unico andata e ritorno, niente play-off. "
            "Fonte: La Nación (Paraguay) 15/12/2026 e Wikipedia 2026, controllato 30/12/2026"),
)
# fmt: on

# Controllo del CF del 18/12/2026: le righe qui restano «da verificare». Il 18/12 sera ne restavano 9; il 19/12 il CF ne
# ha chiuse 7 e poi le ultime 2 (Turchia 2. Lig e Bulgaria): dal 19/12 la tabella e' tutta verificata. Una riga nuova
# ancora da controllare va scritta qui.
# 30/12/2026: 55 righe nuove (tutti i 143 campionati ammessi). Restano da controllare le tre con le fonti in disaccordo o
# con un formato 2027 che cambia di sicuro: finche' sono qui non danno il «fine campionato».
DA_CONTROLLARE: frozenset[tuple[str, str]] = frozenset({
    ("Israel", "Liga Leumit"),
    ("Mongolia", "Premier League"),
    ("South-Korea", "K League 2"),
})
FORMATS = tuple(f if (f.country, f.league) in DA_CONTROLLARE else replace(f, verificato=True) for f in FORMATS)


@lru_cache(maxsize=1)
def _index() -> dict[tuple[str, str], LeagueFormat]:
    return {(_norm(f.country), _norm(f.league)): f for f in FORMATS}


# campionati che cambiano nome: il nome nuovo porta alla stessa riga (Finlandia, dal 1/1/2027)
_RENAMED = {("finland", "jalkapalloliiga"): ("finland", "veikkausliiga")}


def format_of(country: str | None, league: str | None) -> LeagueFormat | None:
    key = (_norm(country), _norm(league))
    return _index().get(_RENAMED.get(key, key))


# massime serie dei campionati ammessi senza riga completa: bastano per le parole (mai «promozione»)
_TOP_WORDS = ("premier league", "premiership", "superliga", "super liga", "super league", "first league", "liga i", "nb i", "hnl",
              "1. snl", "ekstraklasa", "eliteserien", "allsvenskan", "veikkausliiga", "úrvalsdeild", "meistriliiga", "virsliga",
              "a lyga", "meistaradeildin", "national division", "premier division", "ligat ha'al", "pro league", "botola pro",
              "erovnuli liga", "czech liga", "premijer liga", "premyer liqa", "stars league", "iraqi league", "liga nacional",
              "primera division", "primera división", "liga mx", "j1 league", "k league 1", "a-league", "npfl", "serie a",
              "bundesliga", "la liga", "ligue 1", "eredivisie", "jupiler pro league", "primeira liga", "süper lig",
              "super league 1", "major league soccer", "canadian premier league", "liga profesional argentina", "liga pro",
              "primera a", "liga panameña de fútbol", "liga mayor", "premier soccer league", "first league")


def is_top_division(country: str | None, league: str | None) -> bool:
    """Massima serie: dalla tabella; senza riga, dal nome del campionato (Premier League inglese si', Championship no)."""
    fmt = format_of(country, league)
    if fmt is not None:
        return fmt.livello == 1
    name = _norm(league)
    if _norm(country) == "germany" and name != "bundesliga":
        return False
    return name in _TOP_WORDS


def zone_words(kind: str, *, europe: bool, custom: str | None = None) -> str:
    if custom:
        return custom
    return {
        "titolo": "il titolo",
        "coppe": "la zona coppe europee" if europe else "la zona coppe",
        "promozione": "la promozione",
        "playoff": "i play-off",
        "finale": "la finale",
        "playout": "la salvezza",
        "retrocessione": "la salvezza",
    }[kind]


def _resolve(rank: int, teams: int) -> int:
    return teams + 1 + rank if rank < 0 else rank


def zone_ranks(zone: tuple[tuple[Any, ...], ...], teams: int) -> dict[int, tuple[str, str | None]]:
    """{posizione: (tipo, parole)} con le posizioni dal fondo risolte sul numero di squadre."""
    out: dict[int, tuple[str, str | None]] = {}
    for z in zone:
        da, a, kind = _resolve(int(z[0]), teams), _resolve(int(z[1]), teams), str(z[2])
        words = str(z[3]) if len(z) > 3 and z[3] else None
        for r in range(max(1, da), min(teams, a) + 1):
            out[r] = (kind, words)
    return out


def phase_group_zones(fmt: LeagueFormat | None, phase: str | None) -> tuple[tuple[Any, ...], ...] | None:
    """Zone del gruppo della seconda fase (nome del turno del fornitore senza «Clausura - »)."""
    if fmt is None or not phase or not fmt.gruppi:
        return None
    p = _norm(phase)
    for name, zone in fmt.gruppi.items():
        if _norm(name) in p:
            return zone
    return None


def all_formats() -> list[dict[str, Any]]:
    """La tabella com'e', per il controllo del CF (Salute dei dati e messaggio di consegna)."""
    return [
        {
            "country": f.country,
            "league": f.league,
            "livello": f.livello,
            "squadre": f.squadre,
            "giornate": f.giornate,
            "dopo": f.dopo,
            "tagli": list(f.tagli),
            "dimezzati": f.dimezzati,
            "zone": [list(z) for z in f.zone],
            "gruppi": {k: [list(z) for z in v] for k, v in f.gruppi.items()},
            "punti_fase": f.punti_fase,
            "tabella_annuale": f.tabella_annuale,
            "playoff": f.playoff,
            "note": f.note,
            "verificato": f.verificato,
            "gironi": f.gironi,
            "ricontrollo": f.ricontrollo,
            "fase": f.fase,
        }
        for f in FORMATS
    ]


__all__ = [
    "DA_CONTROLLARE", "DANGER_KINDS", "FORMATS", "GOAL_KINDS", "LeagueFormat", "all_formats", "format_of", "is_top_division",
    "phase_group_zones", "zone_ranks", "zone_words",
]
