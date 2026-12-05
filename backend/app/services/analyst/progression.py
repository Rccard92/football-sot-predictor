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
}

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


def clv_text(clv_values: list[float]) -> str:
    """«CLV −6,3% su 54 giocate» (prompt del 05/12, punto 1: il numero di giocate sempre accanto al CLV)."""
    n = len(clv_values)
    if not n:
        return "CLV non ancora letto (0 giocate)"
    mean = sum(clv_values) / n * 100
    sign = "+" if mean > 0 else ("−" if mean < 0 else "")
    return f"CLV {sign}{abs(mean):.1f}% su {n} giocate".replace(".", ",")


def max_pct_allowed(clv_values: list[float], rules: dict[str, Any]) -> tuple[int, str | None]:
    """Tetto del CLV (prompt del 05/12/2026, punti 1 e 2). CLV = media sulle giocate chiuse con chiusura letta.
    Sotto 100 giocate il CLV non sblocca nulla: resta la percentuale di partenza (1%). Con 100 giocate o piu' e
    CLV medio non positivo: fino al 2%. Oltre il 2% solo con CLV positivo su almeno 100 giocate.
    Torna la voce piu' alta permessa e il motivo del limite."""
    top = int(D(rules["max_pct"]))
    base = int(D(rules["default_pct"]))
    cap = int(D(rules["clv_cap_pct"]))
    need = int(rules["clv_min_plays"])
    n = len(clv_values)
    mean = (sum(clv_values) / n) if n else None
    if n < need:
        return min(top, base), f"{clv_text(clv_values)}: sotto {need} giocate il limite resta {base}%"
    if mean is None or mean <= 0:
        return min(top, cap), f"{clv_text(clv_values)}: serve un CLV positivo per andare oltre il {cap}%"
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


def close_month(start_bank: Any, end_bank: Any, hwm: Any, admin_pct: Any = 30, analyst_pct: Any = 50) -> MonthClose:
    """Prompt P punto 7. Utile da dividere = max(0, fine - soglia); amministratori 30% e analista 50% al
    centesimo; reinvestito = utile - amministratori - analista; cassa del mese dopo = fine - amministratori -
    analista; nuovo massimo = cassa del mese dopo solo se l'utile e' > 0; in perdita resta da recuperare
    soglia - fine."""
    start, end, h = q2(start_bank), q2(end_bank), q2(hwm)
    dist = max(ZERO, end - h)
    admin = q2(dist * D(admin_pct) / HUNDRED)
    analyst = q2(dist * D(analyst_pct) / HUNDRED)
    reinvest = dist - admin - analyst
    nxt = end - admin - analyst
    return MonthClose(
        start_bank=start,
        end_bank=end,
        hwm_before=h,
        distributable=q2(dist),
        admin_share=admin,
        reinvest=q2(reinvest),
        analyst_share=analyst,
        next_bank=q2(nxt),
        hwm_after=q2(nxt) if dist > 0 else h,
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
    """«Cassa dopo» di ogni riga, nell'ordine dell'ora del via (P1-14); None per le righe ancora in corso."""
    bank = D(month_start_bank)
    out: list[Decimal | None] = []
    for r in rows:
        if r.profit is None:
            out.append(None)
            continue
        bank += D(r.profit)
        out.append(q6(bank))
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
