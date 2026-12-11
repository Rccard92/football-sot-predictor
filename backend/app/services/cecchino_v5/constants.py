"""Costanti della V5 dal vivo (docs/v5/LIVE_REGOLE.md). I numeri vengono dagli esami in docs/v5/esami/."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

VERSION = "v5_live_v5_20261208"  # 08/12/2026: taratura continua delle linee di squadra (TARATURA_CONTINUA_RISULTATO.md)

STATUS_ADVISED = "consigliata"
STATUS_OBSERVATION = "osservazione"
STATUS_PLAYABLE = "giocabile"  # linea che vince spesso, a prescindere dal margine sulla quota (fase 2)

BOOKMAKER_BET365_ID = 8
BOOKMAKER_BETFAIR_ID = 3
BOOKMAKERS = (BOOKMAKER_BET365_ID, BOOKMAKER_BETFAIR_ID)


@dataclass(frozen=True)
class StatSpecialist:
    key: str
    label: str
    stat: str  # chiave della statistica nelle quote V4 (STAT:<stat>:...) e nello storico
    status: str
    k: float  # restringimento della forza delle squadre verso 1 (partite)
    gamma: float  # peso dei gol attesi V3
    delta: float  # peso del fattore arbitro (solo cartellini)
    r_team: float  # dispersione binomiale negativa per squadra
    r_total: float  # dispersione per il totale
    # solo la linea principale di ogni mercato (quote over/under piu' vicine), regola R1 di STATISTICI_V2
    main_line_only: bool = False


# Parametri scelti sulle stagioni di sviluppo (docs/v5/esami/STATISTICI_V1_RISULTATO.md).
# Dal 05/12/2026 (docs/v5/esami/STATISTICI_V2_RISULTATO.md): nessuno specialista passa l'esame v2, quindi tutti in
# osservazione (Tiri in porta compreso); nuovi Tiri totali con le dispersioni stimate sul Lab 2024/25; Cartellini solo
# sulla linea principale (scelta sullo sviluppo).
STAT_SPECIALISTS: tuple[StatSpecialist, ...] = (
    StatSpecialist("tiri", "Tiri totali", "shots", STATUS_OBSERVATION, 20.0, 0.25, 0.0, 17.5, 76.54),
    StatSpecialist("tiri_porta", "Tiri in porta", "sot", STATUS_OBSERVATION, 20.0, 0.25, 0.0, 32.31, 87.64),
    StatSpecialist("angoli", "Angoli", "corners", STATUS_OBSERVATION, 20.0, 0.15, 0.0, 12.51, 67.27),
    StatSpecialist("cartellini", "Cartellini", "cards", STATUS_OBSERVATION, 20.0, 0.0, 0.5, 22.76, 16.13, main_line_only=True),
)
STAT_SPECIALIST_BY_KEY = {s.key: s for s in STAT_SPECIALISTS}

# Storico con le partite V4 finite oltre al Lab (docs/v5/esami/STATISTICI_V2_PREREGISTRAZIONE.md, punto 4).
HISTORY_WITH_V4 = True

VALORE_KEY = "valore"
VALORE_LABEL = "Valore"

# Finestra della forza delle squadre e minimi dell'esame.
TEAM_WINDOW = 30
LEAGUE_MIN_MATCHES = 20  # partite precedenti nel campionato-stagione per valutare
LEAGUE_FALLBACK_BELOW = 30  # sotto, la media del campionato usa tutto lo storico della divisione
REFEREE_SHRINK = 10.0

# Regola di decisione degli specialisti statistici.
STAT_PRUDENCE = 0.8  # probabilita' prudente = 0.5 + 0.8 * (p - 0.5)
STAT_MIN_QUOTA = 1.50
STAT_MAX_QUOTA = 3.00
MIN_EDGE = 1.03
STAT_MAX_PER_DAY = 5

# Linee ammesse per statistica e lato (fuori da qui le quote V4 non sono affidabili: Multicorners, Range, ...).
VALID_LINES: dict[tuple[str, str], tuple[float, float]] = {
    ("sot", "total"): (4.5, 14.5),
    ("sot", "home"): (1.5, 8.5),
    ("sot", "away"): (1.5, 8.5),
    ("corners", "total"): (6.5, 13.5),
    ("corners", "home"): (1.5, 9.5),
    ("corners", "away"): (1.5, 9.5),
    ("cards", "total"): (1.5, 8.5),
    ("cards", "home"): (0.5, 4.5),
    ("cards", "away"): (0.5, 4.5),
    ("shots", "total"): (18.5, 36.5),
    ("shots", "home"): (6.5, 20.5),
    ("shots", "away"): (6.5, 20.5),
}

# Valore v1 (osservazione): fascia di quota, massimo giornaliero.
VALORE_MIN_QUOTA = 1.80
VALORE_MAX_QUOTA = 2.20
VALORE_MAX_PER_DAY = 15
VALORE_SMOOTH = 50.0  # peso della lisciatura verso il centro della fascia
VALORE_MARKETS = (
    "HOME", "DRAW", "AWAY", "ONE_X", "ONE_TWO", "X_TWO",
    "OVER_1_5", "UNDER_1_5", "OVER_2_5", "UNDER_2_5", "OVER_3_5", "UNDER_3_5",
    "HOME_PT", "DRAW_PT", "AWAY_PT",
)

# Taratura Valore: per mercato, fascia (larga 5 punti, indice 0-19) -> (partite, vinte), V3 run 11 su 2021/22-2024/25.
_VALORE_RAW = {
    "AWAY": "0:68:2,1:362:21,2:964:82,3:2074:304,4:3486:699,5:4379:1157,6:3736:1146,7:2671:1068,8:1683:764,9:989:495,10:568:326,11:340:231,12:176:124,13:119:88,14:53:37,15:18:13,16:7:6",
    "AWAY_PT": "1:193:16,2:1087:135,3:3924:651,4:6714:1434,5:5129:1408,6:2596:891,7:1199:494,8:507:245,9:222:113,10:80:46,11:33:22,12:8:2,13:1:1",
    "DRAW": "1:51:3,2:272:29,3:1156:197,4:6249:1507,5:11301:3126,6:2575:781,7:89:29",
    "DRAW_PT": "3:5:0,4:41:12,5:207:53,6:1140:372,7:5745:2164,8:9617:4070,9:4379:2012,10:529:263,11:30:18",
    "HOME": "0:1:0,1:38:2,2:167:20,3:380:50,4:818:160,5:1474:361,6:2486:748,7:3392:1222,8:3723:1628,9:3284:1575,10:2351:1239,11:1513:918,12:867:605,13:541:388,14:307:241,15:210:176,16:87:73,17:43:41,18:11:11",
    "HOME_PT": "1:6:0,2:159:17,3:734:107,4:2355:502,5:4894:1330,6:5549:1800,7:3984:1487,8:2116:949,9:1002:501,10:469:268,11:260:160,12:95:59,13:49:36,14:18:13,15:3:3",
    "ONE_TWO": "12:89:60,13:2575:1794,14:11301:8175,15:6249:4742,16:1156:959,17:272:243,18:51:48",
    "ONE_X": "3:7:1,4:18:5,5:53:16,6:119:31,7:176:52,8:340:109,9:568:242,10:989:494,11:1683:919,12:2671:1603,13:3736:2590,14:4379:3222,15:3486:2787,16:2074:1770,17:964:882,18:362:341,19:68:66",
    "OVER_1_5": "9:24:13,10:102:57,11:444:289,12:1669:1130,13:3732:2616,14:5279:3801,15:5265:4048,16:3535:2890,17:1420:1198,18:214:199,19:9:9",
    "OVER_2_5": "4:44:15,5:247:79,6:917:370,7:2357:979,8:3714:1618,9:4168:1986,10:3850:2018,11:3006:1727,12:1860:1120,13:990:636,14:376:260,15:119:95,16:37:28,17:8:6",
    "OVER_3_5": "1:51:8,2:724:100,3:2979:608,4:4751:1149,5:4716:1287,6:3634:1092,7:2421:859,8:1337:531,9:643:282,10:270:138,11:104:54,12:43:27,13:14:10,14:5:4,15:1:0",
    "UNDER_1_5": "0:9:0,1:214:15,2:1420:222,3:3535:645,4:5265:1217,5:5279:1478,6:3732:1116,7:1669:539,8:444:155,9:102:45,10:24:11",
    "UNDER_2_5": "2:8:2,3:37:9,4:119:24,5:376:116,6:990:354,7:1860:740,8:3006:1279,9:3850:1832,10:4168:2182,11:3714:2096,12:2357:1378,13:917:547,14:247:168,15:44:29",
    "UNDER_3_5": "4:1:1,5:5:1,6:14:4,7:43:16,8:104:50,9:270:132,10:643:361,11:1337:806,12:2421:1562,13:3634:2542,14:4716:3429,15:4751:3602,16:2979:2371,17:724:624,18:51:43",
    "X_TWO": "1:11:0,2:43:2,3:87:14,4:210:34,5:307:66,6:541:153,7:867:262,8:1513:595,9:2351:1112,10:3283:1708,11:3724:2096,12:3392:2170,13:2486:1738,14:1474:1113,15:818:658,16:380:330,17:167:147,18:38:36,19:1:1",
}


def _parse_calibration(raw: dict[str, str]) -> dict[str, dict[int, tuple[int, int]]]:
    out: dict[str, dict[int, tuple[int, int]]] = {}
    for market, text in raw.items():
        bins: dict[int, tuple[int, int]] = {}
        for part in text.split(","):
            b, n, w = (int(x) for x in part.split(":"))
            bins[b] = (n, w)
        out[market] = bins
    return out


VALORE_CALIBRATION = _parse_calibration(_VALORE_RAW)


# Piste dei campionati in osservazione (docs/campionati/PISTE_V1_PREREGISTRAZIONE.md): solo quota Bet365, nessun massimo.
LEAGUE_LEADS_FROM = date(2026, 10, 25)

@dataclass(frozen=True)
class LeagueLead:
    key: str
    label: str
    market: str  # chiave classica V4 (DRAW, UNDER_3_5, OVER_1_5)
    leagues: dict[str, float]  # campionato -> frequenza reale 2021/22-2025/26
    min_quota: float | None = None  # fascia fissa; senza, la quota minima e' 1 / frequenza
    max_quota: float | None = None

    def quota_range(self, league: str) -> tuple[float, float]:
        if self.min_quota is not None:
            return self.min_quota, self.max_quota or 100.0
        rate = self.leagues[league]
        return math.ceil(100.0 / rate - 1e-9) / 100.0, 100.0


LEAGUE_LEADS: tuple[LeagueLead, ...] = (
    LeagueLead("camp_pareggio_i2", "Pareggio Serie B", "DRAW", {"I2": 0.321}, 2.50, 3.49),
    LeagueLead(
        "camp_under35",
        "Under 3,5 campionati",
        "UNDER_3_5",
        {"I1": 0.737, "E1": 0.759, "SP1": 0.752, "T1": 0.693, "B1": 0.681, "D2": 0.663},
    ),
    LeagueLead("camp_over15", "Over 1,5 campionati", "OVER_1_5", {"D1": 0.836, "E0": 0.799, "I2": 0.724}),
)

# Combo sulla stessa partita (docs/combo/COMBO_V1_*.md): osservazione dal 25/10/2026, una per partita.
COMBO_KEY = "combo"
COMBO_LABEL = "Combo"
COMBO_FROM = date(2026, 10, 25)
# Combo delle giocabili (05/12/2026, in prova): 2-4 giocabili della stessa partita, probabilita' congiunta >= 40%.
COMBO_GIOC_KEY = "combo_gioc"
COMBO_GIOC_LABEL = "Combo giocabili"
COMBO_KEYS = (COMBO_KEY, COMBO_GIOC_KEY)


# --- Fase 2 (docs/v5/esami/FASE2_FORZA_DINAMICA_RISULTATO.md) -------------------------------------------------
# Forza dinamica delle squadre: (partite di dimezzamento del peso, restringimento k, corretta per l'avversaria).
HISTORY_DYNAMIC = True
DYNAMIC_PARAMS: dict[str, tuple[float, float, bool]] = {
    "shots": (12.0, 5.0, True),
    "sot": (12.0, 5.0, True),
    "corners": (24.0, 20.0, True),
    "cards": (24.0, 20.0, True),
}

# Linee giocabili: per mercato (statistica x totale/casa/ospite) la linea piu' alta in quota con probabilita'
# tarata >= 70%. Il margine sulla quota e' solo un bollino "valore", non un filtro.
PLAYABLE_STATS: dict[str, tuple[str, str]] = {
    "shots": ("tiri", "Tiri"),
    "sot": ("tiri_porta", "Tiri in porta"),
    "corners": ("angoli", "Angoli"),
    "cards": ("cartellini", "Cartellini"),
}
PLAYABLE_SIDES: dict[str, str] = {"total": "tot", "home": "casa", "away": "osp"}
PLAYABLE_SIDE_LABELS: dict[str, str] = {"total": "totali", "home": "casa", "away": "ospite"}
PLAYABLE_R: dict[str, tuple[float, float]] = {  # dispersione (squadra, totale) della variante scelta, dall'esame
    "shots": (20.41, 85.91),
    "sot": (33.16, 90.84),
    "corners": (11.56, 72.05),
    "cards": (26.24, 17.21),
}
PLAYABLE_THRESHOLD = 0.70
# Partite V4 dal 20/09 al 04/12/2026 con le quote del mattino: giocabili scelte (giocate, % vinte). Le linee scelte vincono meno della
# probabilita' tarata (si prende la quota piu' alta, dove il book e' meno d'accordo): il dato si mostra accanto.
PLAYABLE_EXAM_HIT: dict[str, tuple[int, float]] = {
    "shots": (59, 66.1),
    "sot": (31, 74.2),
    "corners": (382, 67.8),
    "cards": (191, 59.2),
}
PLAYABLE_MIN_QUOTA = 1.20
PLAYABLE_SMOOTH = 20.0
# Statistiche di squadra con la taratura continua (docs/v5/esami/TARATURA_CONTINUA_PREREGISTRAZIONE.md): il valore della
# fascia vale al suo centro e fra due centri si passa in linea retta. Entra qui solo chi ha passato il controllo.
# 08/12/2026: passano tutte e quattro (docs/v5/esami/TARATURA_CONTINUA_RISULTATO.md).
CALIBRATION_CONTINUOUS: tuple[str, ...] = ("sot", "shots", "corners", "cards")


def _bins(pairs: tuple[tuple[int, int], ...]) -> dict[int, tuple[int, int]]:
    return dict(enumerate(pairs))


# Taratura (fasce di 5 punti, stagioni 2023/24-2024/25, tutte le linee, over e under): fascia -> (linee, vinte).
PLAYABLE_CALIBRATION: dict[str, dict[str, dict[int, tuple[int, int]]]] = {
    "shots": {
        "total": _bins(
            ((30254, 890), (27851, 2119), (24031, 3004), (21375, 3735), (19355, 4363), (17836, 4895), (16722, 5437), (16004, 6010), (15547, 6559), (15218, 7281), (15218, 7937), (15547, 8988), (16004, 9994), (16722, 11285), (17836, 12941), (19355, 14992), (21375, 17640), (24031, 21027), (27851, 25732), (30254, 29364)),
        ),
        "home": _bins(
            ((17408, 444), (22475, 1563), (20146, 2451), (17690, 3022), (16064, 3537), (14736, 4068), (13942, 4416), (13101, 4914), (13024, 5514), (12619, 5948), (12619, 6671), (13024, 7510), (13101, 8187), (13942, 9526), (14736, 10668), (16064, 12527), (17690, 14668), (20146, 17695), (22475, 20912), (17408, 16964)),
        ),
        "away": _bins(
            ((30397, 778), (22393, 1632), (18496, 2284), (16017, 2810), (14449, 3236), (13116, 3601), (12167, 3968), (11717, 4374), (11342, 4781), (11111, 5276), (11111, 5835), (11342, 6561), (11717, 7343), (12167, 8199), (13116, 9515), (14449, 11213), (16017, 13207), (18496, 16212), (22393, 20761), (30397, 29619)),
        ),
    },
    "sot": {
        "total": _bins(
            ((16509, 562), (18599, 1469), (15282, 1915), (12635, 2233), (10939, 2449), (9802, 2699), (9133, 2902), (8664, 3254), (8440, 3595), (8214, 3884), (8214, 4330), (8440, 4845), (8664, 5410), (9133, 6231), (9802, 7103), (10939, 8490), (12635, 10402), (15282, 13367), (18599, 17130), (16509, 15947)),
        ),
        "home": _bins(
            ((10925, 320), (13798, 1006), (11012, 1293), (9117, 1584), (8115, 1736), (7340, 1983), (6665, 2207), (6564, 2405), (6245, 2630), (6195, 2952), (6195, 3243), (6245, 3615), (6564, 4159), (6665, 4458), (7340, 5357), (8115, 6379), (9117, 7533), (11012, 9719), (13798, 12792), (10925, 10605)),
        ),
        "away": _bins(
            ((17230, 455), (12737, 965), (10449, 1376), (8575, 1487), (7249, 1600), (6626, 1830), (6201, 2012), (5751, 2187), (5570, 2346), (5588, 2595), (5588, 2993), (5570, 3224), (5751, 3564), (6201, 4189), (6626, 4796), (7249, 5649), (8575, 7088), (10449, 9073), (12737, 11772), (17230, 16775)),
        ),
    },
    "corners": {
        "total": _bins(
            ((66, 4), (3617, 333), (9981, 1343), (12326, 2201), (11624, 2657), (10813, 3012), (9909, 3216), (9482, 3572), (9148, 3914), (9010, 4298), (9010, 4712), (9148, 5234), (9482, 5910), (9909, 6693), (10813, 7801), (11624, 8967), (12326, 10125), (9981, 8638), (3617, 3284), (66, 62)),
        ),
        "home": _bins(
            ((6627, 251), (15351, 1165), (13252, 1687), (11414, 1991), (9847, 2211), (9030, 2505), (8218, 2656), (7931, 3028), (7484, 3192), (7569, 3540), (7569, 4029), (7484, 4292), (7931, 4903), (8218, 5562), (9030, 6525), (9847, 7636), (11414, 9423), (13252, 11565), (15351, 14186), (6627, 6376)),
        ),
        "away": _bins(
            ((12476, 345), (17162, 1266), (13168, 1633), (9703, 1717), (8940, 1934), (7996, 2230), (7069, 2242), (6917, 2586), (6826, 2923), (6466, 3025), (6466, 3441), (6826, 3903), (6917, 4331), (7069, 4827), (7996, 5766), (8940, 7006), (9703, 7986), (13168, 11535), (17162, 15896), (12476, 12131)),
        ),
    },
    "cards": {
        "total": _bins(
            ((7335, 274), (14171, 1071), (12133, 1471), (9599, 1652), (8442, 1814), (7745, 2070), (6949, 2236), (6743, 2421), (6454, 2739), (6405, 3107), (6405, 3298), (6454, 3715), (6743, 4322), (6949, 4713), (7745, 5675), (8442, 6628), (9599, 7947), (12133, 10662), (14171, 13100), (7335, 7061)),
        ),
        "home": _bins(
            ((3560, 135), (8458, 661), (9162, 1091), (6583, 1123), (4631, 998), (4324, 1183), (4404, 1434), (4436, 1633), (4223, 1760), (3954, 1849), (3954, 2105), (4223, 2463), (4436, 2803), (4404, 2970), (4324, 3141), (4631, 3633), (6583, 5460), (9162, 8071), (8458, 7797), (3560, 3425)),
        ),
        "away": _bins(
            ((1712, 70), (8998, 676), (8479, 993), (5911, 938), (5066, 1127), (5184, 1335), (5110, 1572), (4774, 1713), (4304, 1834), (4197, 2062), (4197, 2135), (4304, 2470), (4774, 3061), (5110, 3538), (5184, 3849), (5066, 3939), (5911, 4973), (8479, 7486), (8998, 8322), (1712, 1642)),
        ),
    },
}


def _playable_labels() -> dict[str, str]:
    return {
        f"gioc_{key}_{PLAYABLE_SIDES[side]}": f"Giocabile {label.lower()} {PLAYABLE_SIDE_LABELS[side]}"
        for key, label in PLAYABLE_STATS.values()
        for side in PLAYABLE_SIDES
    }


SPECIALIST_LABELS: dict[str, str] = {
    **{s.key: s.label for s in STAT_SPECIALISTS},
    VALORE_KEY: VALORE_LABEL,
    **{lead.key: lead.label for lead in LEAGUE_LEADS},
    COMBO_KEY: COMBO_LABEL,
    COMBO_GIOC_KEY: COMBO_GIOC_LABEL,
    **_playable_labels(),
}


# --- Verdetto della scheda partita (05/12/2026, in prova; docs/v5/esami/FASE2_DIAGNOSI.md) -------------------------
# Quali giocabili diventano "consigliate" nel verdetto: tutte, solo con il bollino valore, nessuna.
VERDICT_STATS: dict[str, str] = {"shots": "tutte", "sot": "tutte", "corners": "valore", "cards": "no"}
VERDICT_MAX = 3
COMBO_GIOC_STATS = frozenset({"shots", "sot", "corners"})
COMBO_GIOC_MIN_P = 0.40
COMBO_GIOC_MAX_LEGS = 4

# --- Linee probabili senza quota del book (05/12/2026 sera, docs/v5/esami/FASE2_DIAGNOSI.md) ------------------------
# Bet365 e Betfair (via API-Football) non quotano mai tiri e tiri in porta di una singola squadra e quotano i totali
# solo in 4 partite su 10. Per ogni mercato si prende la linea piu' esigente con probabilita' tarata >= 70% (over
# alla linea piu' alta, under alla piu' bassa; delle due la meno probabile, cioe' la piu' pagata). Sulle 1.031 partite
# V4 dal 20/09 al 04/12/2026 queste linee hanno vinto quanto stimato (tiri 71,5% contro 72,9%, tiri in porta 73,5%
# contro 75,0%, angoli 73,4% contro 74,2%). Si gioca solo se la quota trovata e' almeno 1,05 / probabilita'.
PROB_STATS = ("shots", "sot", "corners")  # cartellini fuori: dove il book li quota, perdono (diagnosi)
PROB_MAX = 3
PROB_MIN_EDGE = 1.05


def _prob_labels() -> dict[str, str]:
    return {
        f"prob_{PLAYABLE_STATS[stat][0]}_{PLAYABLE_SIDES[side]}": f"Linea probabile {PLAYABLE_STATS[stat][1].lower()} {PLAYABLE_SIDE_LABELS[side]}"
        for stat in PROB_STATS
        for side in PLAYABLE_SIDES
    }


SPECIALIST_LABELS.update(_prob_labels())
# esame C2 (05/12/2026): giocatori, almeno 1 tiro, una giocata per giocatore (prob_gioc_1 ... prob_gioc_8)
SPECIALIST_LABELS.update({f"prob_gioc_{i}": "Giocatore, almeno 1 tiro (linea probabile)" for i in range(1, 9)})
# esame M1 (05/12/2026 sera): motore giocatori, almeno 1 tiro (prob_m1tiri_1 ... 8) e almeno 1 tiro in porta (prob_m1porta_1 ... 4)
SPECIALIST_LABELS.update({f"prob_m1tiri_{i}": "Giocatore, almeno 1 tiro (motore M1)" for i in range(1, 9)})
SPECIALIST_LABELS.update({f"prob_m1porta_{i}": "Giocatore, almeno 1 tiro in porta (motore M1)" for i in range(1, 5)})
# esami M1b, F1, P1 (05/12/2026 notte): scala tiri (prob_m1b_1 ... 6), falli (prob_f1falli_1 ... 4), parate (prob_p1parate_1 ... 2)
SPECIALIST_LABELS.update({f"prob_m1b_{i}": "Giocatore, scala tiri (M1b)" for i in range(1, 7)})
SPECIALIST_LABELS.update({f"prob_f1falli_{i}": "Giocatore, almeno 1 fallo (F1)" for i in range(1, 5)})
SPECIALIST_LABELS.update({f"prob_p1parate_{i}": "Portiere, parate (P1)" for i in range(1, 3)})

# --- Scheda per mercato (07/12/2026, richiesta dell'utente) ---------------------------------------------------------
# Una riga per mercato, una sola giocata per riga oppure "nessun consiglio" con il motivo (docs/v5/LIVE_REGOLE.md).
# Regola "In evidenza" di Giovanni (13/10/2026): la probabilita' piu' alta fra le linee con quota >= 1,41 e >= quota
# minima (1,05 / probabilita'); senza quota del book conta la quota minima. Ogni mercato e' in prova secondo
# docs/v5/esami/SCHEDA_PROVA_PREREGISTRAZIONE.md: bocciatura anticipata da CONS_EARLY_N esiti, giudizio a CONS_GATE_N
# (taratura entro CONS_GATE_TOL e profitto positivo anche nel caso peggiore, intervalli a una coda al 90%).
CONS_MARKETS: tuple[tuple[str, str, str, str], ...] = (  # (chiave, etichetta, team|player, statistica)
    ("tiri_squadra", "Tiri di squadra", "team", "shots"),
    ("porta_squadra", "Tiri in porta di squadra", "team", "sot"),
    ("angoli", "Angoli", "team", "corners"),
    ("cartellini", "Cartellini", "team", "cards"),
    ("tiri_giocatore", "Tiri del giocatore", "player", "shots"),
    ("porta_giocatore", "Tiri in porta del giocatore", "player", "sot"),
    ("falli_giocatore", "Falli del giocatore", "player", "fouls"),
    ("parate", "Parate del portiere", "player", "saves"),
)
CONS_PREFIX = "cons_"
CONS_MIN_QUOTA = 1.41
CONS_MIN_P = 0.65
CONS_EDGE = 1.05  # quota minima = CONS_EDGE / probabilita'
CONS_GATE_N = 300  # giudizio: promosso o bocciato
CONS_EARLY_N = 100  # da qui la bocciatura anticipata
CONS_GATE_TOL = 0.03  # taratura: vinte >= stima - 3 punti
CONS_Z = 1.2816  # intervalli a una coda al 90%
CONS_GATE_FROM = date(2026, 12, 5)  # forza dinamica e giocatori dal vivo
# qualita' della singola giocata: bollino se i dati sono scarsi
CONS_SHORT_HISTORY = 10  # partite nella forza dinamica sotto cui lo storico e' corto
CONS_QUALITY_MIN = 50  # esiti con e senza bollino per confrontarli
CONS_QUALITY_GAP = 0.05  # con bollino vincono piu' di 5 punti meno -> non si mostrano
# esclusi finche' la prova non dice che reggono. Angoli e cartellini lo erano dal 05/12 (dove il book li quota avevano
# perso, diagnosi fase 2); dal 11/12/2026 l'utente li vuole vedere: tornano in prova come gli altri mercati, con la stessa
# bocciatura anticipata da 100 esiti. Nascosti dal 05/12 avevano vinto 27 su 34 (angoli) e 26 su 34 (cartellini).
CONS_PRIOR_OFF: frozenset[str] = frozenset()
STATUS_CONS_SHOWN = "consiglio"
STATUS_CONS_HIDDEN = "nascosta"  # sigillata per misurare il mercato, non mostrata come consiglio
SPECIALIST_LABELS.update({f"{CONS_PREFIX}{k}": f"Scheda V5: {label.lower()}" for k, label, _, _ in CONS_MARKETS})


# --- V5.3 dal vivo (docs/v5/esami/V53_RISULTATO.md, numeri da V53_RISULTATO.json) -------------------------------------
# Dal 08/12/2026 i mercati di squadra di tiri in porta, angoli e cartellini (giocabili, linee probabili, scheda) usano
# l'attesa V5.3: arbitro storico anche dalle partite V4, scalino di serie, appoggio a tiri e falli. I tiri non hanno
# passato l'esame e restano sulla fase 2. Motori dei giocatori, specialisti in osservazione e combo V1 non cambiano.
V53_FROM = date(2026, 12, 8)
V53_SINCE = date(2021, 7, 1)  # stesso storico dell'esame
# statistica -> (scalino, peso dell'appoggio, peso dell'arbitro o None = non usato, restringimento dell'arbitro)
V53_LIVE: dict[str, tuple[str, float, float | None, float]] = {
    "sot": ("pieno", 0.5, None, 10.0),
    "corners": ("meta", 0.5, None, 10.0),
    "cards": ("nessuno", 0.25, 0.75, 10.0),
}
# scalini stimati sulle entrate 2022/23-2024/25: statistica -> tipo -> (attacco, difesa)
V53_STEPS: dict[str, dict[str, tuple[float, float]]] = {
    "shots": {"promossa": (0.8164, 1.2403), "retrocessa": (1.1526, 0.8581), "nuova": (0.9264, 1.0916)},
    "sot": {"promossa": (0.7524, 1.3224), "retrocessa": (1.2066, 0.8404), "nuova": (0.9218, 1.1136)},
    "corners": {"promossa": (0.8467, 1.2115), "retrocessa": (1.1721, 0.902), "nuova": (0.9324, 1.0544)},
}
V53_R: dict[str, tuple[float, float]] = {  # dispersione (squadra, totale) della variante scelta
    "sot": (36.4, 99.0),
    "corners": (12.41, 73.33),
    "cards": (26.18, 17.49),
}
# Taratura V5.3 (fasce di 5 punti, stagioni 2023/24-2024/25): fascia -> (linee, vinte).
V53_CALIBRATION: dict[str, dict[str, dict[int, tuple[int, int]]]] = {
    "sot": {
        "total": _bins(
            ((16036, 527), (19077, 1436), (15520, 1945), (12579, 2204), (10992, 2452), (9687, 2646), (9096, 2992), (8673, 3237), (8393, 3520), (8164, 3903), (8164, 4261), (8393, 4873), (8673, 5436), (9096, 6104), (9687, 7041), (10992, 8540), (12579, 10375), (15520, 13575), (19077, 17641), (16036, 15509)),
        ),
        "home": _bins(
            ((10889, 293), (14023, 980), (10971, 1297), (9125, 1594), (7960, 1707), (7425, 1996), (6744, 2159), (6412, 2404), (6249, 2609), (6178, 2908), (6178, 3270), (6249, 3640), (6412, 4008), (6744, 4585), (7425, 5429), (7960, 6253), (9125, 7531), (10971, 9674), (14023, 13043), (10889, 10596)),
        ),
        "away": _bins(
            ((17255, 429), (12840, 949), (10472, 1339), (8608, 1495), (7198, 1594), (6570, 1802), (6146, 2011), (5754, 2159), (5570, 2345), (5563, 2617), (5563, 2946), (5570, 3225), (5754, 3595), (6146, 4135), (6570, 4768), (7198, 5604), (8608, 7113), (10472, 9133), (12840, 11891), (17255, 16826)),
        ),
    },
    "corners": {
        "total": _bins(
            ((134, 2), (3863, 366), (9906, 1345), (12044, 2173), (11727, 2682), (10639, 2959), (10029, 3264), (9470, 3589), (9163, 3843), (9001, 4403), (9001, 4598), (9163, 5320), (9470, 5881), (10029, 6765), (10639, 7680), (11727, 9045), (12044, 9871), (9906, 8561), (3863, 3497), (134, 132)),
        ),
        "home": _bins(
            ((8021, 314), (15116, 1148), (12913, 1678), (11245, 1945), (9670, 2235), (8832, 2405), (8184, 2716), (7890, 2962), (7333, 3121), (7519, 3591), (7519, 3928), (7333, 4212), (7890, 4928), (8184, 5468), (8832, 6427), (9670, 7435), (11245, 9300), (12913, 11235), (15116, 13968), (8021, 7707)),
        ),
        "away": _bins(
            ((13578, 370), (16831, 1208), (12671, 1572), (9982, 1749), (8647, 1957), (7827, 2143), (7312, 2326), (6685, 2503), (6735, 2881), (6455, 3019), (6455, 3436), (6735, 3854), (6685, 4182), (7312, 4986), (7827, 5684), (8647, 6690), (9982, 8233), (12671, 11099), (16831, 15623), (13578, 13208)),
        ),
    },
    "cards": {
        "total": _bins(
            ((8056, 324), (13945, 1013), (12015, 1499), (9495, 1592), (8338, 1808), (7707, 2052), (6952, 2172), (6668, 2458), (6433, 2723), (6367, 3037), (6367, 3330), (6433, 3710), (6668, 4210), (6952, 4780), (7707, 5655), (8338, 6530), (9495, 7903), (12015, 10516), (13945, 12932), (8056, 7732)),
        ),
        "home": _bins(
            ((3781, 151), (8383, 663), (9038, 1068), (6600, 1119), (4728, 1010), (4298, 1146), (4358, 1440), (4366, 1618), (4204, 1775), (3979, 1908), (3979, 2071), (4204, 2429), (4366, 2748), (4358, 2918), (4298, 3152), (4728, 3718), (6600, 5481), (9038, 7970), (8383, 7720), (3781, 3630)),
        ),
        "away": _bins(
            ((1757, 69), (8966, 655), (8566, 967), (5981, 983), (5007, 1092), (5067, 1315), (5111, 1532), (4831, 1809), (4392, 1819), (4057, 1905), (4057, 2152), (4392, 2573), (4831, 3022), (5111, 3579), (5067, 3752), (5007, 3915), (5981, 4998), (8566, 7599), (8966, 8311), (1757, 1688)),
        ),
    },
}
# La prova della scheda di questi mercati riparte da zero dal giorno della V5.3 (preregistrazione, "Cosa succede dopo").
CONS_RESTART: dict[str, date] = {"porta_squadra": V53_FROM, "angoli": V53_FROM, "cartellini": V53_FROM}


# --- Colpi scelti, in prova (08/12/2026, docs/v5/esami/COLPI_SCELTI_PREREGISTRAZIONE.md) ----------------------------------
# Poche giocate sui tiri in porta di squadra dove il modello si allontana dalle medie di stagione; gambe da combo a parte.
# Non entrano nella scheda per mercato ne' nella sua prova.
# A schermo (richiesta dell'utente, 08/12/2026): il colpo si chiama «singola», la gamba «multipla». Le chiavi restano.
COLPO_PREFIX = "colpo_"
GAMBA_PREFIX = "gamba_"
COLPI_PREFIXES = (COLPO_PREFIX, GAMBA_PREFIX)
STATUS_COLPO = "colpo_prova"
STATUS_GAMBA = "gamba_prova"
# sotto la soglia per essere mostrati: sigillati lo stesso, solo per misurare (non si vedono e l'analista non li giudica)
STATUS_COLPO_OSS = "colpo_oss"
STATUS_GAMBA_OSS = "gamba_oss"
COLPI_SHOWN_STATUSES = (STATUS_COLPO, STATUS_GAMBA)
SPECIALIST_LABELS.update({f"{COLPO_PREFIX}porta_{s}": "Singola, tiri in porta (in prova)" for s in ("tot", "casa", "osp")})
SPECIALIST_LABELS.update({f"{GAMBA_PREFIX}porta_{s}": "Multipla, tiri in porta (in prova)" for s in ("tot", "casa", "osp")})
