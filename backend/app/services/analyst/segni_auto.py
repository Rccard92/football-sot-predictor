"""Progressioni Segni automatiche (Giovanni 20/12/2026, decisione dell'amministratore del 20/12/2026).

- Una giocata con segno X o X PT salvata nel Diario entra da sola nella progressione Segni X o Segni X PT di chi la
  salva. Se la progressione non c'e' ancora, nasce in quel momento con i parametri del 16/12 (cassa del ciclo 20%,
  base 2% della cassa del ciclo, ciclo da 10). Dal 20/12/2026 (cassa unica) la cassa e' quella della progressione
  normale dell'analista e anche la X PT nasce a soldi veri; senza progressione normale aperta la giocata resta sulla
  carta con il motivo «nessuna cassa aperta».
- Una X o una X PT non entra mai nella progressione del mese (progression_db.preconditions la rifiuta).
- Sotto la quota minima (X sotto 3,00, X PT fino a 2,00) resta sulla carta, fuori da tutte le progressioni, con
  l'avviso «quota sotto il minimo della progressione Segni».
- Se un altro controllo non passa (esposizione, pausa, seconda giocata sulla stessa gara, gara iniziata o live,
  tetto del giorno, eccezione senza motivo) resta sulla carta con il motivo scritto. La sesta giocata del giorno di
  Cristian entra solo come eccezione, con il motivo (cap_reason).
- Le X PT gia' finite nella progressione del mese dopo la regola (17/12/2026, 12:32) restano dove sono, segnate
  «fuori regola»; quelle di prima no.
Dove e' finita la giocata si salva in analyst_entries.segni_json.

Dal 30/12/2026 (Word unico, punto 8) le Segni sono in PROVA: dest «segni» con mode «carta» vuol dire giocata in prova,
con la sua puntata sulla cassa di prova; la scheda del Diario resta senza euro.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analyst_journal import AnalystEntry
from app.models.analyst_segni import AnalystSegniProgression
from app.services.analyst import cassa_unica as cu
from app.services.analyst import segni as S
from app.services.analyst import segni_db as sdb
from app.services.analyst.live_entries import is_live
from app.services.analyst.progression_db import ProgressionError, _started

SEGNI_MARKETS = frozenset(S.KIND_BY_MARKET)
AUTO_BANK = Decimal("1000.00")  # cassa propria fino al 20/12/2026; dopo vale solo dove manca la cassa unica
# merge 2c083076 sul main: le progressioni Segni esistono da qui; le X PT messe dopo nel mese sono fuori regola
RULE_FROM = datetime(2026, 12, 17, 11, 32, 12, tzinfo=timezone.utc)
DEST_SEGNI = "segni"
DEST_PAPER = "carta"
UNDER_MIN = "quota sotto il minimo della progressione Segni"
NOT_IN_MONTH = "Le X e le X PT vanno solo nella loro progressione Segni, mai nella progressione del mese"
OUT_OF_RULE = "fuori regola: X PT nella progressione del mese dopo la regola del 17/12"
LIVE_REASON = "Giocata live: non entra nella progressione Segni"
STARTED_REASON = "La gara è già iniziata: non entra nella progressione Segni"


def is_segni_market(market_key: Any) -> bool:
    return str(market_key or "") in SEGNI_MARKETS


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _paper(kind: str, reason: str, now: datetime, prog: AnalystSegniProgression | None = None, **extra: Any) -> dict[str, Any]:
    return {
        "kind": kind,
        "title": S.KINDS[kind]["title"],
        "dest": DEST_PAPER,
        "reason": reason,
        "progression_id": getattr(prog, "id", None),
        "stake": None,
        "mode": None,
        "opened": False,
        "needs_cap_reason": False,
        "at": now.isoformat(),
        **extra,
    }


def _virtual(user_id: int, kind: str, now: datetime, bank: Decimal = AUTO_BANK) -> AnalystSegniProgression:
    """La progressione che nascerebbe al salvataggio (solo per l'anteprima: non si scrive)."""
    return AnalystSegniProgression(
        user_id=user_id, kind=kind, initial_bank=bank, mode=S.KINDS[kind]["start_mode"], exposure_pct=S.EXPOSURE_DEFAULT,
        manual_pause=False, resumed_at=None, opened_at=now, opened_by=None,
        paper_spans=[[now.isoformat(), None]] if S.KINDS[kind]["start_mode"] == S.MODE_PAPER else None,
    )


def decide(db: Session, e: AnalystEntry, now: datetime, cap_reason: str | None = None, *, write: bool, by: int | None = None) -> dict[str, Any]:
    """Dove va la giocata. write=False: anteprima della finestra di salvataggio (non scrive nulla); write=True: la
    giocata e' gia' salvata (flush) e qui entra nella progressione, aprendola se serve. Il commit lo fa add_entry o
    chi chiama."""
    kind = S.KIND_BY_MARKET[e.market_key]
    spec = S.KINDS[kind]
    if not S.quota_ok(kind, e.quota):
        return _paper(kind, f"{UNDER_MIN} ({spec['min_text']})", now)
    if is_live(e):
        return _paper(kind, LIVE_REASON, now)
    if _started(e, now):
        return _paper(kind, STARTED_REASON, now)
    nprog = cu.normal_progression(db, int(e.user_id))
    if nprog is None:  # cassa unica (20/12/2026): senza progressione normale aperta resta sulla carta
        return _paper(kind, cu.NO_BANK, now, sdb.progression(db, int(e.user_id), kind))
    prog = sdb.progression(db, int(e.user_id), kind)
    opened = False
    if prog is None:
        bank = cu.bank_at(db, nprog, now)
        if write:
            prog = sdb.open_progression(db, int(e.user_id), kind, bank, None, now, commit=False)
            opened = True
        else:
            prog = _virtual(int(e.user_id), kind, now, bank)
    if prog.id is not None:
        sdb.sync(db, prog, now)
    pre = sdb.preconditions(db, prog, e) if e.id is not None else None
    chk = sdb.checks(db, prog, e, now, cap_reason)
    failed = [c for c in chk["checks"] if not c["ok"]]
    if pre or failed:
        cap = next((c for c in failed if c["key"] == "day_count" and c.get("overridable")), None)
        reason = pre or "; ".join(c["reason"] or c["label"] for c in failed)
        return _paper(kind, reason, now, prog, opened=opened, needs_cap_reason=cap is not None)
    out = {
        "kind": kind,
        "title": spec["title"],
        "dest": DEST_SEGNI,
        "reason": None,
        "progression_id": prog.id,
        "stake": chk["stake"],
        "mode": prog.mode,
        "cycle": chk["cycle"],
        "opened": opened or prog.id is None,
        "needs_cap_reason": False,
        "is_exception": chk["is_exception"],
        "exception_reason": chk["exception_reason"],
        "at": now.isoformat(),
    }
    if write:
        # la puntata del Diario e' quella della progressione, solo con soldi veri (sulla carta niente euro)
        e.stake = float(chk["stake"]) if prog.mode == S.MODE_REAL else None
        e.segni_json = out
        try:
            sdb.add_entry(db, prog, e, by, now, cap_reason)  # commit
        except ProgressionError as exc:  # controlli cambiati tra l'anteprima e adesso: resta sulla carta
            db.rollback()
            raise _Retry(exc.detail) from None
    return out


class _Retry(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


def place(db: Session, e: AnalystEntry, now: datetime, cap_reason: str | None = None, by: int | None = None) -> dict[str, Any]:
    """Al salvataggio di una X o X PT (gia' nel database con flush): progressione Segni o carta. Fa il commit."""
    try:
        out = decide(db, e, now, cap_reason, write=True, by=by)
    except _Retry as exc:
        e = db.get(AnalystEntry, e.id) or e
        out = _paper(S.KIND_BY_MARKET[e.market_key], exc.detail, now)
    if out["dest"] == DEST_PAPER:
        e.stake = None
        e.segni_json = out
        db.commit()
    return out


def preview(
    db: Session,
    *,
    user_id: int,
    fields: dict[str, Any],
    market_key: str,
    quota: float,
    exception: bool,
    exception_reason: str | None,
    cap_reason: str | None,
    now: datetime,
) -> dict[str, Any] | None:
    """Anteprima per la finestra di salvataggio: stessa decisione, nessuna scrittura. None se non e' una X o X PT."""
    if not is_segni_market(market_key):
        return None
    e = AnalystEntry(
        user_id=user_id, **fields, market_key=market_key, market_label=S.KINDS[S.KIND_BY_MARKET[market_key]]["sign"], quota=quota,
        outcome="pending", is_exception=bool(exception), exception_reason=(exception_reason or None) if exception else None,
        answers_json={}, is_live=None,
    )
    try:
        return decide(db, e, now, cap_reason, write=False)
    finally:
        if e in db:
            db.expunge(e)


def out_of_rule(e: AnalystEntry, added_at: datetime | None) -> bool:
    """Riga della progressione del mese con una X o X PT messa dopo la regola del 17/12 (resta, segnata)."""
    at = _aware(added_at)
    return is_segni_market(e.market_key) and at is not None and at >= RULE_FROM


def out_of_rule_rows(db: Session, entries: list[AnalystEntry]) -> list[dict[str, Any]]:
    """Per il Report: le X e X PT nella progressione del mese dopo la regola (soldi veri, restano dove sono)."""
    from app.models.analyst_progression import AnalystProgressionEntry
    from app.services.analyst.progression_db import names

    wanted = {e.id: e for e in entries if is_segni_market(e.market_key)}
    if not wanted:
        return []
    rows = db.execute(
        select(AnalystProgressionEntry)
        .where(AnalystProgressionEntry.entry_id.in_(list(wanted)), AnalystProgressionEntry.removed_at.is_(None))
        .order_by(AnalystProgressionEntry.added_at, AnalystProgressionEntry.id)
    ).scalars().all()
    who = names(db, {wanted[pe.entry_id].user_id for pe in rows})
    out: list[dict[str, Any]] = []
    for pe in rows:
        e = wanted[pe.entry_id]
        if not out_of_rule(e, pe.added_at):
            continue
        out.append(
            {
                "entry_id": e.id,
                "user_id": e.user_id,
                "user_name": who.get(e.user_id),
                "match_date": e.match_date.isoformat() if e.match_date else None,
                "game": f"{e.home_team} – {e.away_team}",
                "market_label": e.market_label,
                "quota": f"{float(pe.quota):.2f}",
                "stake": None if pe.stake is None else f"{float(pe.stake):.2f}",
                "outcome": pe.outcome,
                "profit": None if pe.profit is None else f"{float(pe.profit):.2f}",
                "note": OUT_OF_RULE,
            }
        )
    return out
