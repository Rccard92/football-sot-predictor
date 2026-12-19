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
)
# fmt: on

# Controllo del CF del 18/12/2026: le righe qui restano «da verificare». Il 18/12 sera ne restavano 9; il 19/12 il CF ne
# ha chiuse 7 e poi le ultime 2 (Turchia 2. Lig e Bulgaria): dal 19/12 la tabella e' tutta verificata. Una riga nuova
# ancora da controllare va scritta qui.
DA_CONTROLLARE: frozenset[tuple[str, str]] = frozenset()
FORMATS = tuple(f if (f.country, f.league) in DA_CONTROLLARE else replace(f, verificato=True) for f in FORMATS)


@lru_cache(maxsize=1)
def _index() -> dict[tuple[str, str], LeagueFormat]:
    return {(_norm(f.country), _norm(f.league)): f for f in FORMATS}


def format_of(country: str | None, league: str | None) -> LeagueFormat | None:
    return _index().get((_norm(country), _norm(league)))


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
