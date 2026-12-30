"""Progressioni Segni X e Segni X PT (prompt del 16/12/2026, risposte di Giovanni del 17/12/2026). Calcoli puri.

Le regole sono in docs/regole/REGOLE_16DIC_2026.md. In breve:
- cassa del ciclo = 20% della cassa all'inizio del ciclo; base = 2% della cassa del ciclo (0,4% della cassa);
- prossima puntata: dopo una persa + meta' base, dopo una vinta - un quarto di base (mai sotto la base), dopo una
  nulla uguale; la «catena» si muove con gli esiti nell'ordine in cui le gare chiudono (risposta 1 del 17/12);
- ciclo: 10 gare chiuse (nulle escluse), oppure stop win +20% / stop loss -30% della cassa del ciclo; una gara in
  gioco quando il ciclo si chiude conta nel ciclo in cui chiude (risposta 2 del 17/12);
- stop generale: cassa <= 70% della cassa iniziale -> pausa fino alla conferma dell'amministratore;
- tetto della singola puntata 10% della cassa; esposizione 10% (fino al 20% dall'amministratore).

Lo stato si ricostruisce sempre rifacendo le giocate chiuse in ordine di chiusura con le puntate gia' fissate: le
puntate delle giocate salvate non si ricalcolano mai.

Dal 20/12/2026 (cassa unica, prompt di Giovanni e risposte alle 6 domande): replay riceve bank_at, la cassa unica
dell'analista in un momento. Ogni ciclo parte dal 20% della cassa unica di quel momento (il ciclo 1 dall'apertura
della progressione), le regole della catena restano le stesse, lo stop generale non c'e' piu' (vale lo stop del mese
della cassa unica) e il tetto del 10% e' sulla cassa unica. Senza bank_at resta il calcolo con la cassa propria.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Callable, Iterable

CENT = Decimal("0.01")
HUNDRED = Decimal(100)

KIND_X = "X"
KIND_XPT = "XPT"
MODE_REAL = "reale"
MODE_PAPER = "carta"

KINDS: dict[str, dict[str, Any]] = {
    KIND_X: {
        "market_key": "DRAW",
        "sign": "X",
        "label": "Segni X",
        "title": "Progressione Segni X",
        "min_quota": Decimal("3.00"),
        "min_strict": False,  # quota >= 3,00
        "min_text": "quota minima 3,00",
        "start_mode": MODE_PAPER,  # dal 30/12/2026 le Segni sono in PROVA, con una cassa di prova (paper_bank.py)
        "closes": "a fine partita",
    },
    KIND_XPT: {
        "market_key": "DRAW_PT",
        "sign": "X PT",
        "label": "Segni X PT",
        "title": "Progressione Segni X PT",
        "min_quota": Decimal("2.00"),
        "min_strict": True,  # quota > 2,00 (da 2,01)
        "min_text": "quota oltre 2,00",
        "start_mode": MODE_PAPER,  # soldi veri dal 20/12 al 30/12/2026, poi in PROVA
        "closes": "a fine primo tempo",
    },
}
KIND_BY_MARKET = {v["market_key"]: k for k, v in KINDS.items()}

CYCLE_BANK_PCT = Decimal(20)
BASE_PCT = Decimal(2)
STOP_WIN_PCT = Decimal(20)
STOP_LOSS_PCT = Decimal(30)
GENERAL_STOP_PCT = Decimal(30)
STAKE_CAP_PCT = Decimal(10)
CYCLE_GAMES = 10
EXPOSURE_DEFAULT = Decimal(10)
EXPOSURE_OPTIONS = (Decimal(10), Decimal(12), Decimal(15), Decimal(18), Decimal(20))
EXPOSURE_MAX = Decimal(20)

REASON_WIN = "stop_win"
REASON_LOSS = "stop_loss"
REASON_GAMES = "10_gare"
REASON_LABELS = {REASON_WIN: "stop win", REASON_LOSS: "stop loss", REASON_GAMES: "10 gare"}


def D(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if value is None:
        return Decimal(0)
    return Decimal(str(value))


def q2(value: Any) -> Decimal:
    """Al centesimo, a meta' per eccesso (4,012 -> 4,01; 2,005 -> 2,01)."""
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


def pct_of(value: Any, pct: Any) -> Decimal:
    return q2(D(value) * D(pct) / HUNDRED)


def quota_ok(kind: str, quota: Any) -> bool:
    """X: quota >= 3,00. X PT: quota > 2,00 (2,00 no, 2,01 si')."""
    spec = KINDS[kind]
    q = q2(quota)
    return q > spec["min_quota"] if spec["min_strict"] else q >= spec["min_quota"]


def exposure_valid(pct: Any) -> bool:
    try:
        return D(pct) in EXPOSURE_OPTIONS
    except Exception:  # noqa: BLE001
        return False


def general_stop_level(initial_bank: Any) -> Decimal:
    """Cassa a cui scatta lo stop generale: 70% della cassa iniziale (1.000 -> 700)."""
    return pct_of(initial_bank, HUNDRED - GENERAL_STOP_PCT)


def play_profit(stake: Any, quota: Any, outcome: str | None) -> Decimal | None:
    """Vinta = puntata x (quota - 1) al centesimo; persa = - puntata; nulla = 0; aperta = None."""
    if outcome == "won":
        return q2(D(stake) * (D(quota) - 1))
    if outcome == "lost":
        return -q2(stake)
    if outcome == "void":
        return Decimal("0.00")
    return None


@dataclass
class Cycle:
    number: int
    bank_start: Decimal
    cycle_bank: Decimal
    base: Decimal
    half: Decimal
    quarter: Decimal
    next_stake: Decimal
    stop_win: Decimal
    stop_loss: Decimal
    started_at: datetime | None = None
    games: int = 0  # gare chiuse, nulle escluse
    won: int = 0
    lost: int = 0
    void: int = 0
    pnl: Decimal = Decimal("0.00")
    ended_at: datetime | None = None
    reason: str | None = None
    bank_end: Decimal | None = None


def new_cycle(number: int, bank: Any, at: datetime | None) -> Cycle:
    """Inizio ciclo: cassa del ciclo 20% della cassa, base 2% della cassa del ciclo, prima puntata = base.
    1.000 -> 200,00 / 4,00 (+2,00 / -1,00); 1.003 -> 200,60 / 4,01 (+2,01 / -1,00)."""
    cycle_bank = pct_of(bank, CYCLE_BANK_PCT)
    base = pct_of(cycle_bank, BASE_PCT)
    return Cycle(
        number=number,
        bank_start=q2(bank),
        cycle_bank=cycle_bank,
        base=base,
        half=q2(base / 2),
        quarter=q2(base / 4),
        next_stake=base,
        stop_win=pct_of(cycle_bank, STOP_WIN_PCT),
        stop_loss=pct_of(cycle_bank, STOP_LOSS_PCT),
        started_at=at,
    )


@dataclass
class Play:
    """Una giocata della progressione, quanto serve ai calcoli."""

    id: int
    stake: Decimal
    quota: Decimal
    outcome: str | None = None  # won | lost | void | None (in gioco)
    closed_at: datetime | None = None
    kickoff: datetime | None = None
    added_at: datetime | None = None


@dataclass
class PlayResult:
    cycle: int
    order: int  # posizione nell'ordine di chiusura (1 = la prima chiusa)
    profit: Decimal
    bank_after: Decimal
    next_after: Decimal  # prossima puntata dopo questo esito (nel ciclo in cui e' chiusa)
    cycle_closed: str | None = None  # motivo, se questa gara ha chiuso il ciclo


@dataclass
class State:
    initial_bank: Decimal
    bank: Decimal  # cassa: iniziale + esiti chiusi
    current: Cycle
    cycles: list[Cycle] = field(default_factory=list)  # chiusi, in ordine
    plays: dict[int, PlayResult] = field(default_factory=dict)
    last_general_stop_at: datetime | None = None  # ultima chiusura che ha lasciato la cassa <= 70% dell'iniziale


_EPOCH = datetime.min.replace(tzinfo=timezone.utc)


def _aware(dt: datetime | None) -> datetime:
    if dt is None:
        return _EPOCH
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def close_order_key(p: Play) -> tuple:
    """Ordine di chiusura (risposta 1 del 17/12): minuto di chiusura, poi orario d'inizio, poi ordine di inserimento."""
    closed = _aware(p.closed_at).replace(second=0, microsecond=0)
    return (closed, _aware(p.kickoff), _aware(p.added_at), p.id)


def replay(
    initial_bank: Any, plays: Iterable[Play], started_at: datetime | None = None, bank_at: Callable[[datetime | None], Decimal] | None = None
) -> State:
    """Rifà le giocate chiuse in ordine di chiusura e restituisce cassa, ciclo in corso, cicli chiusi e il conto di
    ogni giocata. Le giocate in gioco non cambiano niente. Con bank_at (cassa unica, 20/12/2026) ogni ciclo parte dalla
    cassa unica del momento in cui inizia e lo stop generale non scatta; bank resta la somma delle sole Segni."""
    bank = q2(initial_bank)
    cur = new_cycle(1, bank_at(started_at) if bank_at else bank, started_at)
    st = State(initial_bank=q2(initial_bank), bank=bank, current=cur)
    stop_level = general_stop_level(initial_bank) if bank_at is None else None
    closed = sorted((p for p in plays if p.outcome in ("won", "lost", "void")), key=close_order_key)
    for i, p in enumerate(closed, start=1):
        profit = play_profit(p.stake, p.quota, p.outcome) or Decimal("0.00")
        res = PlayResult(cycle=cur.number, order=i, profit=profit, bank_after=bank, next_after=cur.next_stake)
        if p.outcome == "void":
            cur.void += 1  # puntata restituita, prossima uguale, non conta nel ciclo
            res.bank_after = bank
            res.next_after = cur.next_stake
            st.plays[p.id] = res
            continue
        bank = q2(bank + profit)
        cur.pnl = q2(cur.pnl + profit)
        cur.games += 1
        if p.outcome == "won":
            cur.won += 1
            cur.next_stake = max(cur.base, q2(cur.next_stake - cur.quarter))
        else:
            cur.lost += 1
            cur.next_stake = q2(cur.next_stake + cur.half)
        res.bank_after = bank
        res.next_after = cur.next_stake
        if stop_level is not None and bank <= stop_level:
            st.last_general_stop_at = _aware(p.closed_at)
        reason = None
        if cur.pnl >= cur.stop_win:
            reason = REASON_WIN
        elif cur.pnl <= -cur.stop_loss:
            reason = REASON_LOSS
        elif cur.games >= CYCLE_GAMES:
            reason = REASON_GAMES
        if reason is not None:
            cur.ended_at = p.closed_at
            cur.reason = reason
            cur.bank_end = bank
            st.cycles.append(cur)
            res.cycle_closed = reason
            cur = new_cycle(cur.number + 1, bank_at(p.closed_at) if bank_at else bank, p.closed_at)
        st.plays[p.id] = res
    st.bank = bank
    st.current = cur
    return st


def next_stake(st: State, bank: Any = None) -> Decimal:
    """Puntata della prossima gara: la prossima della catena, mai oltre il 10% della cassa (cassa 100, prossima 12 -> 10).
    bank: la cassa unica (20/12/2026); senza, la cassa propria."""
    return min(st.current.next_stake, pct_of(st.bank if bank is None else bank, STAKE_CAP_PCT))


def exposure_cap(bank: Any, exposure_pct: Any) -> Decimal:
    return pct_of(bank, exposure_pct)


def exposure_ok(bank: Any, exposure_pct: Any, in_play: Any, stake: Any) -> bool:
    """Cassa 1.000, 10%: in gioco 96 + 6 = 102 > 100 -> no; al 20% (200) si'."""
    return q2(D(in_play) + D(stake)) <= exposure_cap(bank, exposure_pct)


def is_paused(st: State, manual_pause: bool, resumed_at: datetime | None) -> bool:
    """In pausa se l'amministratore l'ha messa in pausa, oppure se lo stop generale e' scattato dopo l'ultima
    conferma dell'amministratore."""
    if manual_pause:
        return True
    if st.last_general_stop_at is None:
        return False
    return resumed_at is None or st.last_general_stop_at > _aware(resumed_at)


def fmt_eur(value: Any) -> str:
    s = f"{q2(value):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_quota(value: Any) -> str:
    return f"{q2(value):.2f}".replace(".", ",")


def fmt_pct(value: Any) -> str:
    """Percentuale senza zeri inutili, anche quando arriva dal database come 10.00: 10 -> «10», 12.50 -> «12.5»."""
    s = f"{D(value).normalize():f}"
    return s
