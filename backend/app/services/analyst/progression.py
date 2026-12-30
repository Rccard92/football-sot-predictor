"""Calcoli delle Progressioni (Prompt P di Giovanni, 05/12/2026). Solo funzioni pure, senza database.

Regola di calcolo (rivista il 06/12/2026 sui dati veri di novembre): importi in Decimal, mai in virgola mobile.
La cassa del mattino e' al centesimo; puntata ed esito restano esatti (6 decimali) e si arrotondano solo quando
si mostrano. E' il solo modo che rifa' i conti di Giovanni sulle 65 giocate di novembre (1.007,02 EUR all'1%,
984,67 EUR al 5%) e la cassa 1.009,41 EUR del 4 dicembre; arrotondare riga per riga da' 1.007,03 e 984,70.
L'esposizione somma le puntate come si vedono (10,24 + 10,24 + 10,24 = 30,72). La chiusura del mese lavora al
centesimo. Il giorno di una giocata e' quello del calcio d'inizio in ora italiana. Collaudo in
tests/test_analyst_progression.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Iterable
from zoneinfo import ZoneInfo

ROME = ZoneInfo("Europe/Rome")
CENT = Decimal("0.01")
PREC = Decimal("0.000001")
ZERO = Decimal("0.00")
HUNDRED = Decimal(100)

# Regole dell'amministratore (P4-10): una riga di analyst_settings, chiave "progression_rules"
RULES_KEY = "progression_rules"
DEFAULT_RULES: dict[str, Any] = {
    "initial_bank": "1000.00",  # cassa iniziale proposta quando si attiva un analista
    "default_pct": "1",  # percentuale di partenza
    "max_pct": "5",  # voce piu' alta del menu
    "exposure_cap_pct": "10",  # tetto di esposizione: % della cassa del mattino
    "stop_pct": "20",  # stop del mese: -20% dalla cassa di inizio mese
    "admin_pct": "30",
    "reinvest_pct": "20",
    "analyst_pct": "50",
    "clv_cap_pct": "2",  # percentuale massima finche' il CLV non e' provato
    "clv_min_plays": 100,  # giocate con CLV necessarie per superare il tetto
    "day_cap_pct": "12",  # tetto del giorno: stake di un giorno (data della gara) / cassa di riferimento (07/12/2026)
}

# Stake secondo la quota (prompt di Giovanni del 07/12/2026, punti 3 e 4): metodo «varianza uguale» riferito a 1,40
STAKE_REF_QUOTA = Decimal("1.40")
STAKE_COEF_CAP = Decimal("1.25")  # mai oltre il 2,5% della cassa con percentuale 2%
# 30/12/2026 (Word unico, punto 6): sotto 1,45 la puntata e' quella a quota 1,45, mai piu' alta
STAKE_MIN_QUOTA = Decimal("1.45")
MONTH_PCT = Decimal("2")  # 30/12/2026 (punto 11): il 1° di ogni mese la percentuale torna al 2%
CALO_ADVICE_PCT = Decimal("10")  # calo dall'inizio del mese che fa comparire il consiglio di scendere all'1%
CALO_ADVICE = "Calo del 10%: valuta di scendere all'1%"
CALO_STEPS = ((Decimal("10"), Decimal("0.50")), (Decimal("5"), Decimal("0.75")))  # calo >= soglia -> coefficiente

PCT_OPTIONS = (1, 2, 3, 4, 5)
PCT_LABELS = {
    1: "1% — consigliato",
    2: "2% — prudente",
    3: "3% — rischio alto",
    4: "4% — rischio molto alto",
    5: "5% — sconsigliato",
}


def D(value: Any) -> Decimal:
    """Decimal da numero o testo; i float passano dal testo (1.36 -> Decimal('1.36'), non 1.3600000000000000977)."""
    if isinstance(value, Decimal):
        return value
    if value is None:
        return ZERO
    return Decimal(str(value))


def q2(value: Any) -> Decimal:
    """Al centesimo, a meta' per eccesso."""
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


def q6(value: Any) -> Decimal:
    """Valore esatto da conservare (puntate, esiti, casse durante il mese): 6 decimali."""
    return D(value).quantize(PREC, rounding=ROUND_HALF_UP)


def normalize_rules(raw: dict[str, Any] | None) -> dict[str, Any]:
    out = dict(DEFAULT_RULES)
    for k, v in (raw or {}).items():
        if k in DEFAULT_RULES and v is not None and v != "":
            out[k] = v
    return out


# esposizione massima ammessa nelle regole (Giovanni 20/12/2026, cassa unica): da 10% a 20%, il server rifiuta il resto
EXPOSURE_MIN = Decimal("10")
EXPOSURE_MAX = Decimal("20")


def validate_rules(raw: dict[str, Any]) -> dict[str, Any]:
    """Regole nuove scritte dall'amministratore: numeri positivi e ripartizione che fa 100."""
    rules = normalize_rules(raw)
    for k in DEFAULT_RULES:
        try:
            v = D(rules[k])
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"{k}: numero non valido") from exc
        if v <= 0:
            raise ValueError(f"{k}: deve essere maggiore di zero")
    if not EXPOSURE_MIN <= D(rules["exposure_cap_pct"]) <= EXPOSURE_MAX:
        raise ValueError("L'esposizione massima va da 10% a 20% della cassa (normali + Segni)")
    if D(rules["admin_pct"]) + D(rules["reinvest_pct"]) + D(rules["analyst_pct"]) != HUNDRED:
        raise ValueError("La ripartizione amministratori / reinvestito / analista deve fare 100")
    if not 1 <= int(D(rules["max_pct"])) <= 5:
        raise ValueError("La percentuale massima va da 1 a 5")
    rules["clv_min_plays"] = int(D(rules["clv_min_plays"]))
    return {k: (str(rules[k]) if k != "clv_min_plays" else rules[k]) for k in DEFAULT_RULES}


# --- date ------------------------------------------------------------------------------------------


def rome_day(dt: datetime | None, fallback: date | None = None) -> date:
    if dt is None:
        return fallback or datetime.now(ROME).date()
    aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(ROME).date()


def month_of(day: date) -> date:
    return day.replace(day=1)


def next_month(month: date) -> date:
    return date(month.year + (month.month == 12), month.month % 12 + 1, 1)


# --- puntata, esiti, tetti ------------------------------------------------------------------------


def stake_for(pct: Any, bank_morning: Any) -> Decimal:
    """Puntata = % del mese x cassa del mattino (P1-6), esatta: 1% di 1.001,40 = 10,014 (si vede 10,01)."""
    return q6(D(bank_morning) * D(pct) / HUNDRED)


def coef_quota(quota: Any) -> Decimal:
    """Coefficiente quota (07/12/2026, punto 3) = radice di (0,40 / (quota - 1)). Esatto: si arrotonda solo lo stake.
    Dal 30/12/2026 sotto 1,45 vale il coefficiente di 1,45 (0,9428): 1,30, 1,40 e 1,45 danno la stessa puntata.
    1,50 -> 0,8944; 2,00 -> 0,6325."""
    q = max(D(quota), STAKE_MIN_QUOTA)
    return min(((STAKE_REF_QUOTA - 1) / (q - 1)).sqrt(), STAKE_COEF_CAP)


def calo_pct(peak: Any, reference_bank: Any) -> Decimal:
    """Calo attuale dal massimo (07/12/2026, punto 2), in % al centesimo: e' il numero che si vede e che decide
    il coefficiente. (1.000,80 - 961,01) / 1.000,80 = 3,98%. Sopra il massimo: 0."""
    p, b = D(peak), D(reference_bank)
    if p <= 0 or b >= p:
        return ZERO
    return q2((p - b) / p * HUNDRED)


def coef_calo(calo: Any) -> Decimal:
    """Coefficiente calo (07/12/2026, punto 4): sotto il 5% -> 1; da 5% a sotto 10% -> 0,75; da 10% in giu' -> 0,50."""
    c = D(calo)
    for threshold, coef in CALO_STEPS:
        if c >= threshold:
            return coef
    return Decimal("1")


def quota_stake(reference_bank: Any, pct: Any, quota: Any, calo_coef: Any = 1) -> Decimal:
    """Stake = cassa di riferimento x percentuale x coefficiente quota x coefficiente calo, al centesimo (punto 3).
    961,01 al 2% fino a quota 1,45 -> 18,12; a 2,00 -> 12,16."""
    return q2(D(reference_bank) * D(pct) / HUNDRED * coef_quota(quota) * D(calo_coef))


def day_cap(reference_bank: Any, cap_pct: Any = 12) -> Decimal:
    """Tetto del giorno (07/12/2026, punto 5): 12% di 961,01 = 115,32. Si puo' toccare ma non superare."""
    return q2(D(reference_bank) * D(cap_pct) / HUNDRED)


def calo_peak(start_peak: Any, month_start_bank: Any, rows: list["Row"]) -> Decimal:
    """Massimo per il calo (07/12/2026, punto 2; risposta di Giovanni del 08/12): cassa piu' alta a FINE GIORNATA
    da quando la progressione e' attiva, partendo dal massimo portato dai mesi prima. Non e' hwm (soglia dei compensi)."""
    peak = max(D(start_peak), D(month_start_bank))
    for _, bank in day_end_banks(month_start_bank, rows):
        peak = max(peak, bank)
    return q6(peak)


def calo_advice(month_start_bank: Any, rows: list["Row"]) -> bool:
    """Consiglio «Calo del 10%» (30/12/2026, punto 11): compare quando la cassa scende del 10% dall'inizio del mese e
    sparisce solo quando la cassa torna sopra quella di inizio mese."""
    start = D(month_start_bank)
    level = start * (HUNDRED - CALO_ADVICE_PCT) / HUNDRED
    epoch = datetime.min.replace(tzinfo=timezone.utc)

    def when(r: "Row") -> datetime:
        dt = r.settled_at or r.kickoff
        return epoch if dt is None else (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc))

    bank, on = start, False
    for r in sorted((r for r in rows if r.profit is not None), key=when):
        bank += D(r.profit)
        if bank <= level:
            on = True
        elif bank > start:
            on = False
    return on


def fmt_coef_quota(value: Any) -> str:
    """Coefficiente quota a 3 decimali senza zeri in coda: 1,054 · 1,155 · 1,25 · 1."""
    v = D(value).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    text = f"{v:.3f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def fmt_coef_calo(value: Any) -> str:
    """Coefficiente calo: «1», «0,75», «0,50»."""
    v = D(value)
    return "1" if v == 1 else f"{v:.2f}".replace(".", ",")


def fmt_pct(value: Any) -> str:
    """2 -> «2», 1.5 -> «1,5»."""
    return f"{D(value).normalize():f}".replace(".", ",")


def stake_formula(pct: Any, coef_q: Any, coef_c: Any) -> str:
    """«2% × coeff. quota 1,054 × calo 1» (Registro e carta, punto 6 con la correzione accettata l'08/12/2026)."""
    return f"{fmt_pct(pct)}% × coeff. quota {fmt_coef_quota(coef_q)} × calo {fmt_coef_calo(coef_c)}"


def outcome_profit(stake: Any, quota: Any, outcome: str | None) -> Decimal | None:
    """Esito della riga (Prompt P punto 4): vinta = puntata x (quota - 1); persa = -puntata; nulla = 0.
    None finche' la giocata e' aperta."""
    if outcome == "won":
        return q6(D(stake) * (D(quota) - 1))
    if outcome == "lost":
        return -q6(stake)
    if outcome == "void":
        return ZERO
    return None


def potential_win(stake: Any, quota: Any) -> Decimal:
    """Vincita possibile del riquadro di conferma (P2b-4): 10,2424 a 1,50 = +5,1212 (si vede +5,12)."""
    return q6(D(stake) * (D(quota) - 1))


def exposure_cap(bank_morning: Any, cap_pct: Any = 10) -> Decimal:
    """Massimo esposto insieme: 10% della cassa del mattino (P2-3). 1.024,24 -> 102,42."""
    return q2(D(bank_morning) * D(cap_pct) / HUNDRED)


def stop_level(month_start_bank: Any, stop_pct: Any = 20) -> Decimal:
    """La cassa a cui scatta lo stop del mese: 0,80 x inizio mese. 1.001,40 -> 801,12."""
    return q2(D(month_start_bank) * (HUNDRED - D(stop_pct)) / HUNDRED)


def stop_bar(bank_now: Any, month_start_bank: Any, stop_pct: Any = 20) -> float:
    """Barra della distanza dallo stop (P1-8): piena a inizio mese o sopra, vuota allo stop."""
    start, stop = D(month_start_bank), stop_level(month_start_bank, stop_pct)
    if start <= stop:
        return 0.0
    ratio = (D(bank_now) - stop) / (start - stop)
    return float(max(Decimal(0), min(Decimal(1), ratio)))


def is_stop(bank_now: Any, month_start_bank: Any, stop_pct: Any = 20) -> bool:
    return D(bank_now) <= stop_level(month_start_bank, stop_pct)


def bank_morning(month_start_bank: Any, rows: Iterable["Row"], day: date) -> Decimal:
    """Cassa del mattino del giorno D = inizio mese + esiti chiusi delle giocate con giorno prima di D, al centesimo."""
    total = D(month_start_bank)
    for r in rows:
        if r.profit is not None and r.day < day:
            total += D(r.profit)
    return q2(total)


def bank_now(month_start_bank: Any, rows: Iterable["Row"]) -> Decimal:
    """Cassa adesso (P1-5) = inizio mese + utile delle giocate chiuse del mese."""
    return q6(D(month_start_bank) + sum((D(r.profit) for r in rows if r.profit is not None), ZERO))


def open_exposure(rows: Iterable["Row"]) -> Decimal:
    """Esposizione: le puntate in progressione con giocata non ancora chiusa, sommate come si vedono (al centesimo)."""
    return q2(sum((q2(r.stake) for r in rows if r.profit is None), ZERO))


def available_bank(bank: Any, rows: Iterable["Row"]) -> Decimal:
    """Cassa disponibile (12/12/2026, punto 2) = cassa chiusa - puntate in corso, al centesimo: e' la cassa su cui si
    calcola la prossima puntata (punto 4) ed e' anche il caso peggiore per lo stop del mese (punto 5)."""
    return q2(q2(bank) - open_exposure(rows))


# --- schedine da 2 gare (risposte di Giovanni del 12/12/2026) -------------------------------------------------

COMBO_LEGS = 2
COMBO_QUOTA_TOLERANCE = Decimal("0.20")  # quota totale scritta a mano: al massimo il 20% lontana dal prodotto


def combo_quota(quotas: Iterable[Any]) -> Decimal:
    """Quota totale = prodotto delle quote delle gambe, a due decimali come sul bookmaker: 1,36 x 1,40 = 1,90."""
    total = Decimal(1)
    for q in quotas:
        total *= D(q)
    return q2(total)


def combo_effective_quota(total: Any, legs: Iterable[tuple[Any, str | None]]) -> Decimal:
    """Quota che paga davvero: con una gamba nulla resta la quota dell'altra gamba (30/12/2026, punto 9)."""
    items = list(legs)
    left = [D(q) for q, outcome in items if outcome != "void"]
    if len(left) == len(items):
        return D(total)
    q = Decimal(1)
    for leg_quota in left:
        q *= leg_quota
    return max(Decimal(1), q)


def combo_result(stake: Any, total: Any, legs: list[tuple[Any, str | None]]) -> tuple[str | None, Decimal | None]:
    """Esito della schedina (punto 3): persa alla prima gamba persa, vinta quando l'ultima e' decisa; le gambe nulle
    valgono 1; tutte nulle = nulla. (None, None) finche' non e' decisa."""
    outcomes = [o for _, o in legs]
    if "lost" in outcomes:
        return "lost", outcome_profit(stake, total, "lost")
    if not outcomes or any(o not in ("won", "void") for o in outcomes):
        return None, None
    if all(o == "void" for o in outcomes):
        return "void", ZERO
    return "won", outcome_profit(stake, combo_effective_quota(total, legs), "won")


def combo_clv(legs: Iterable[tuple[Any, Any, str | None]]) -> tuple[float | None, float | None]:
    """(CLV, probabilita' attesa) della doppia da (quota presa, probabilita' di chiusura, esito) di ogni gamba:
    (q1 x pc1) x (q2 x pc2) - 1 e pc1 x pc2. Una gamba nulla non conta. None se manca una chiusura."""
    live = [(D(q), p) for q, p, outcome in legs if outcome != "void"]
    if not live or any(p is None for _, p in live):
        return None, None
    clv = exp = Decimal(1)
    for q, p in live:
        clv *= q * D(p)
        exp *= D(p)
    return round(float(clv - 1), 4), round(float(exp), 4)


def clv_text(clv_values: list[float]) -> str:
    """«CLV −6,3% su 54 giocate» (prompt del 05/12, punto 1: il numero di giocate sempre accanto al CLV)."""
    n = len(clv_values)
    if not n:
        return "CLV non ancora letto (0 giocate)"
    mean = sum(clv_values) / n * 100
    sign = "+" if mean > 0 else ("−" if mean < 0 else "")
    return f"CLV {sign}{abs(mean):.1f}% su {n} giocate".replace(".", ",")


def max_pct_allowed(clv_values: list[float], rules: dict[str, Any]) -> tuple[int, str | None]:
    """Tetto del CLV (prompt del 05/12/2026, punti 1 e 2; decisione di Giovanni del 06/12/2026, correzioni punto 5).
    CLV = media sulle giocate chiuse con chiusura letta. Con CLV non positivo o sotto 100 giocate: permessi 1% e 2%
    (clv_cap_pct), bloccati 3-4-5%. Oltre il 2% solo con CLV positivo su almeno 100 giocate.
    Torna la voce piu' alta permessa e il motivo del limite."""
    top = int(D(rules["max_pct"]))
    base = int(D(rules["default_pct"]))
    cap = int(D(rules["clv_cap_pct"]))
    need = int(rules["clv_min_plays"])
    n = len(clv_values)
    mean = (sum(clv_values) / n) if n else None
    reason = f"bloccato finché il CLV non è positivo su almeno {need} giocate (oggi {clv_text(clv_values)})"
    if n < need or mean is None or mean <= 0:
        return min(top, max(base, cap)), reason
    return top, None


def pct_menu(clv_values: list[float], rules: dict[str, Any]) -> list[dict[str, Any]]:
    allowed, reason = max_pct_allowed(clv_values, rules)
    top = int(D(rules["max_pct"]))
    return [
        {"pct": p, "label": PCT_LABELS[p], "enabled": p <= allowed, "reason": None if p <= allowed else reason}
        for p in PCT_OPTIONS
        if p <= top
    ]


# --- chiusura del mese -----------------------------------------------------------------------------


@dataclass
class MonthClose:
    start_bank: Decimal
    end_bank: Decimal
    hwm_before: Decimal
    distributable: Decimal
    admin_share: Decimal
    reinvest: Decimal
    analyst_share: Decimal
    next_bank: Decimal
    hwm_after: Decimal
    to_recover: Decimal

    def as_dict(self) -> dict[str, str]:
        return {k: f"{v:.2f}" for k, v in self.__dict__.items()}


def close_month(start_bank: Any, end_bank: Any, hwm: Any) -> MonthClose:
    """Chiusura del mese (30/12/2026, punto 10): la cassa va avanti com'e' e non si divide niente da solo. La divisione
    c'e' solo quando un amministratore sceglie «Riporta a 1.000 €» (capital.py). Sotto la soglia resta il conto di quanto
    manca per tornarci."""
    start, end, h = q2(start_bank), q2(end_bank), q2(hwm)
    return MonthClose(
        start_bank=start,
        end_bank=end,
        hwm_before=h,
        distributable=ZERO,
        admin_share=ZERO,
        reinvest=ZERO,
        analyst_share=ZERO,
        next_bank=end,
        hwm_after=h,
        to_recover=q2(h - end) if end < h else ZERO,
    )


def max_drawdown_pct(start_bank: Any, day_end_banks: list[Any]) -> Decimal:
    """Calo massimo sulle casse di fine giornata, in % dal massimo precedente, a un decimale.
    1.000 -> 1.030 -> 970 -> 1.010 = 5,8% (da 1.030 a 970)."""
    peak = D(start_bank)
    worst = Decimal(0)
    for b in day_end_banks:
        b = D(b)
        peak = max(peak, b)
        if peak > 0:
            worst = max(worst, (peak - b) / peak)
    return (worst * HUNDRED).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


# --- righe di un mese -----------------------------------------------------------------------------


@dataclass
class Row:
    """La parte di una riga di progressione che serve ai calcoli."""

    day: date
    stake: Decimal
    profit: Decimal | None = None
    kickoff: datetime | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    settled_at: datetime | None = None  # quando la riga ha preso l'esito (ordine della «Cassa dopo», 17/12/2026)


def day_end_banks(month_start_bank: Any, rows: list[Row]) -> list[tuple[date, Decimal]]:
    """Cassa a fine giornata, un punto per ogni giorno con giocate chiuse (grafico P1-12)."""
    by_day: dict[date, Decimal] = {}
    for r in rows:
        if r.profit is not None:
            by_day[r.day] = by_day.get(r.day, ZERO) + D(r.profit)
    bank = D(month_start_bank)
    out: list[tuple[date, Decimal]] = []
    for day in sorted(by_day):
        bank += by_day[day]
        out.append((day, q6(bank)))
    return out


def running_banks(month_start_bank: Any, rows: list[Row]) -> list[Decimal | None]:
    """«Cassa dopo» di ogni riga; None per le righe ancora in corso. Dal 17/12/2026 (Capitolo 3 del 16/12) la cassa
    si aggiorna nell'ordine in cui le gare chiudono: minuto di chiusura, poi ora del via, poi l'ordine delle righe.
    La lista resta allineata alle righe ricevute; la cassa finale non cambia (stessa somma)."""
    epoch = datetime.min.replace(tzinfo=timezone.utc)

    def minute(dt: datetime | None) -> datetime:
        if dt is None:
            return epoch
        aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        return aware.replace(second=0, microsecond=0)

    def ko(dt: datetime | None) -> datetime:
        if dt is None:
            return epoch
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    # una riga chiusa senza momento di chiusura (dati vecchi) si mette all'ora del via
    closed = sorted(
        (i for i, r in enumerate(rows) if r.profit is not None),
        key=lambda i: (minute(rows[i].settled_at or rows[i].kickoff), ko(rows[i].kickoff), i),
    )
    out: list[Decimal | None] = [None] * len(rows)
    bank = D(month_start_bank)
    for i in closed:
        bank += D(rows[i].profit)
        out[i] = q6(bank)
    return out


def replay(month_start_bank: Any, plays: list[tuple[date, Any, str]], pct: Any, stop_pct: Any = 20) -> Decimal:
    """Cassa di fine mese rifacendo le stesse giocate (giorno, quota, esito) con un'altra percentuale, con le
    stesse regole: cassa del mattino al centesimo, stop del mese (dopo lo stop le giocate dei giorni seguenti non
    entrano). Novembre di Cristian al 5% -> 984,67 (nota sotto lo storico, P3-14)."""
    rows: list[Row] = []
    start = D(month_start_bank)
    stop_day: date | None = None
    for day, quota, outcome in sorted(plays, key=lambda t: t[0]):
        if stop_day is not None and day > stop_day:
            continue
        stake = stake_for(pct, bank_morning(start, rows, day))
        rows.append(Row(day=day, stake=stake, profit=outcome_profit(stake, quota, outcome)))
        if stop_day is None and is_stop(bank_now(start, rows), start, stop_pct):
            stop_day = day
    return q2(bank_now(start, rows))


MONTHS_IT = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre")


def month_name(month: date, year: bool = False) -> str:
    return MONTHS_IT[month.month - 1] + (f" {month.year}" if year else "")


def fmt_quota(value: Any) -> str:
    return f"{D(value):.2f}".replace(".", ",")


def fmt_eur(value: Any) -> str:
    """1024.24 -> '1.024,24' (all'italiana, per i testi del registro)."""
    s = f"{q2(value):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")
