"""Progressioni del Diario analisi (Prompt P di Giovanni, 05/12/2026). Solo tabelle nuove.

Ogni analista ha una sola progressione aperta: una cassa che punta una percentuale fissa della cassa del mattino
sulle giocate che l'analista sceglie di mettere in progressione. A fine mese si divide solo l'utile oltre il
massimo gia' raggiunto (30% amministratori, 20% reinvestito, 50% analista).

Le vecchie progressioni (analyst_cycles, metodi Cecchino / CeccXino / 8a Meraviglia) restano com'erano, in sola
lettura: queste tabelle non le toccano. Gli importi sono in euro, Numeric a due decimali (mai virgola mobile).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.mixins import TimestampMixin

_PK = BigInteger().with_variant(Integer(), "sqlite")
_EUR = Numeric(14, 2, asdecimal=True)
_EXACT = Numeric(16, 6)  # puntata ed esito esatti: si arrotondano solo quando si mostrano
_PCT = Numeric(5, 2, asdecimal=True)

PROG_ACTIVE = "attiva"
PROG_PAUSED = "pausa"
PROG_STOP = "stop"
PROG_CLOSED = "chiusa"
PROG_STATUSES = (PROG_ACTIVE, PROG_PAUSED, PROG_STOP, PROG_CLOSED)

MONTH_TO_APPROVE = "da_approvare"
MONTH_APPROVED = "approvata"


class AnalystProgression(Base, TimestampMixin):
    """La progressione di un analista. `open_key` vale l'id dell'analista finche' non e' chiusa (poi NULL):
    il vincolo di unicita' garantisce una sola progressione non chiusa per analista."""

    __tablename__ = "analyst_progressions"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(_PK, ForeignKey("app_users.id"), nullable=False, index=True)
    open_key: Mapped[int | None] = mapped_column(_PK, nullable=True, unique=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    opened_by: Mapped[int | None] = mapped_column(_PK, ForeignKey("app_users.id"), nullable=True)
    initial_bank: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    pct: Mapped[Decimal] = mapped_column(_PCT, nullable=False)  # % del mese in corso (1.00 = 1%)
    pct_next: Mapped[Decimal | None] = mapped_column(_PCT, nullable=True)  # richiesta per il mese dopo
    pct_next_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pct_next_requested_by: Mapped[int | None] = mapped_column(_PK, nullable=True)
    pct_next_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pct_next_approved_by: Mapped[int | None] = mapped_column(_PK, nullable=True)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default=PROG_ACTIVE)
    month: Mapped[date] = mapped_column(Date, nullable=False)  # primo giorno del mese in corso
    month_start_bank: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    hwm: Mapped[Decimal] = mapped_column(_EUR, nullable=False)  # soglia: cassa ripartita dopo l'ultima divisione
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 06/12/2026: primo mese ricostruito dalle giocate gia' chiuse (es. novembre di Cristian), None se parte da oggi
    rebuilt_from: Mapped[date | None] = mapped_column(Date, nullable=True)


class AnalystProgressionEntry(Base, TimestampMixin):
    """Una giocata del Diario messa in progressione. `active_key` = id della giocata finche' non viene tolta:
    una sola riga attiva per giocata. Cassa del mattino e puntata si fissano all'aggiunta e non cambiano piu'."""

    __tablename__ = "analyst_progression_entries"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    progression_id: Mapped[int] = mapped_column(_PK, ForeignKey("analyst_progressions.id"), nullable=False, index=True)
    entry_id: Mapped[int] = mapped_column(_PK, ForeignKey("analyst_entries.id"), nullable=False, index=True)
    active_key: Mapped[int | None] = mapped_column(_PK, nullable=True, unique=True)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)  # giorno del calcio d'inizio, ora italiana
    kickoff: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    quota: Mapped[Decimal] = mapped_column(Numeric(8, 3, asdecimal=True), nullable=False)
    pct: Mapped[Decimal] = mapped_column(_PCT, nullable=False)
    bank_morning: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    stake: Mapped[Decimal] = mapped_column(_EXACT, nullable=False)
    is_exception: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    exception_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    added_by: Mapped[int | None] = mapped_column(_PK, nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_by: Mapped[int | None] = mapped_column(_PK, nullable=True)
    remove_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(12), nullable=True)  # won | lost | void, dalla giocata
    profit: Mapped[Decimal | None] = mapped_column(_EXACT, nullable=True)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # stake secondo la quota (prompt di Giovanni del 07/12/2026): i coefficienti usati al salvataggio, fissi da allora.
    # NULL sulle righe salvate prima (stake fisso sulla cassa del mattino, mai ricalcolato).
    coef_quota: Mapped[Decimal | None] = mapped_column(Numeric(10, 6, asdecimal=True), nullable=True)
    coef_calo: Mapped[Decimal | None] = mapped_column(Numeric(4, 2, asdecimal=True), nullable=True)
    calo_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2, asdecimal=True), nullable=True)
    calo_peak: Mapped[Decimal | None] = mapped_column(_EUR, nullable=True)
    stake_note: Mapped[str | None] = mapped_column(Text, nullable=True)  # stake cambiato dall'amministratore: motivo
    # schedina da 2 gare (risposte di Giovanni del 12/12/2026): le gambe [{"entry_id": 12, "quota": "1.36"}, ...].
    # entry_id = la gara che inizia prima, active_key NULL (la stessa giocata puo' stare anche da singola),
    # quota = quota totale presa. combo_key = una sola volta la stessa coppia; torna NULL quando si toglie.
    legs_json: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    combo_key: Mapped[str | None] = mapped_column(String(60), nullable=True, unique=True)
    # 30/12/2026: «reale» o «carta» (segue l'esito, fuori dai conti). NULL = reale (righe di prima). Dal 02/01/2027
    # ogni doppia e' reale, anche la terza aperta insieme.
    mode: Mapped[str | None] = mapped_column(String(8), nullable=True)
    paper_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    bookmaker: Mapped[str | None] = mapped_column(String(40), nullable=True)  # solo doppie: dove si gioca (02/01/2027)


class AnalystProgressionMonth(Base, TimestampMixin):
    """Chiusura di un mese (Prompt P punto 7). Nasce «da approvare»; l'amministratore la approva."""

    __tablename__ = "analyst_progression_months"
    __table_args__ = (UniqueConstraint("progression_id", "month", name="uq_analyst_prog_months_prog_month"),)

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    progression_id: Mapped[int] = mapped_column(_PK, ForeignKey("analyst_progressions.id"), nullable=False, index=True)
    month: Mapped[date] = mapped_column(Date, nullable=False)
    pct: Mapped[Decimal] = mapped_column(_PCT, nullable=False)
    start_bank: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    end_bank: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    hwm_before: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    distributable: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    admin_share: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    reinvest: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    analyst_share: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    next_bank: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    hwm_after: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    to_recover: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    max_drawdown_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 1, asdecimal=True), nullable=True)
    plays: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    won: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=MONTH_TO_APPROVE)
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    approved_by: Mapped[int | None] = mapped_column(_PK, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AnalystCapitalMove(Base, TimestampMixin):
    """Registro del capitale (30/12/2026, Word unico punto 10): una riga per analista e mese chiuso, per la cassa vera
    («reale») e per quella delle Segni in prova («prova»). Nasce con la chiusura del mese («continua», la cassa va avanti
    com'e'); l'amministratore puo' scegliere «Riporta a 1.000 €» fino alla prima giocata vera del mese nuovo.
    Le righe non si cancellano mai. Le quote della parte divisa si calcolano e si mostrano: niente e' pagato senza
    l'approvazione del proprietario (approved_at)."""

    __tablename__ = "analyst_capital_moves"
    __table_args__ = (UniqueConstraint("user_id", "kind", "month", name="uq_analyst_capital_user_kind_month"),)

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(_PK, ForeignKey("app_users.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)  # reale | prova
    month: Mapped[date] = mapped_column(Date, nullable=False)  # mese chiuso (primo giorno)
    start_bank: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    result: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    end_bank: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    choice: Mapped[str] = mapped_column(String(12), nullable=False, default="continua")  # continua | riporta
    deposit: Mapped[Decimal] = mapped_column(_EUR, nullable=False, default=0)
    withdrawal: Mapped[Decimal] = mapped_column(_EUR, nullable=False, default=0)
    new_bank: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    # divisione del prelievo: prima si recuperano le ricariche dell'anno, poi 30% amministratori, 50% analista, 20% riserva
    recovered: Mapped[Decimal] = mapped_column(_EUR, nullable=False, default=0)
    admin_share: Mapped[Decimal] = mapped_column(_EUR, nullable=False, default=0)
    analyst_share: Mapped[Decimal] = mapped_column(_EUR, nullable=False, default=0)
    reserve_share: Mapped[Decimal] = mapped_column(_EUR, nullable=False, default=0)
    decided_by: Mapped[int | None] = mapped_column(_PK, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[int | None] = mapped_column(_PK, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AnalystProgressionLog(Base, TimestampMixin):
    """Registro di ogni azione: aggiunta, tolta con motivo, cambio %, pausa, riattivazione, stop, chiusure,
    approvazioni e modifiche delle regole. Solo righe nuove, mai cancellate."""

    __tablename__ = "analyst_progression_log"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    progression_id: Mapped[int | None] = mapped_column(_PK, nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(_PK, nullable=True)
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
