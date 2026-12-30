"""Progressioni Segni X e Segni X PT (prompt del 16/12/2026). Solo tabelle nuove, separate da tutto il resto.

Ogni analista ha al massimo una progressione per tipo (X finale, X primo tempo), ognuna con la sua cassa: nessun
euro passa da una all'altra ne' dalle progressioni del 05/12 (analyst_progressions). Le giocate vengono dal Diario
(analyst_entries); puntata, quota e book si fissano all'aggiunta e non cambiano piu'. I cicli non si salvano: si
ricostruiscono sempre dalle giocate chiuse in ordine di chiusura (app/services/analyst/segni.py).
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


class AnalystSegniProgression(Base, TimestampMixin):
    """La progressione Segni X (kind «X») o Segni X PT (kind «XPT») di un analista."""

    __tablename__ = "analyst_segni_progressions"
    __table_args__ = (UniqueConstraint("user_id", "kind", name="uq_analyst_segni_user_kind"),)

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(_PK, ForeignKey("app_users.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(4), nullable=False)  # X | XPT
    initial_bank: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    mode: Mapped[str] = mapped_column(String(8), nullable=False)  # reale | carta (lo cambia solo l'amministratore)
    exposure_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2, asdecimal=True), nullable=False)  # 10..20
    manual_pause: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # ultima conferma admin
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    opened_by: Mapped[int | None] = mapped_column(_PK, nullable=True)
    # 30/12/2026 (Word unico, punto 8): periodi in PROVA [[inizio, fine o null], ...]. Un ciclo che nasce in uno di
    # questi periodi parte dalla cassa di prova dell'analista, altrimenti dalla cassa vera.
    paper_spans: Mapped[list[Any] | None] = mapped_column(JSON(none_as_null=True), nullable=True)


class AnalystPaperBank(Base, TimestampMixin):
    """Cassa di PROVA di un analista (30/12/2026, punto 8): una sola per Segni X e X PT. Parte uguale alla cassa vera
    nel momento del passaggio e si muove solo con i risultati delle giocate in prova (e con la scelta di fine mese)."""

    __tablename__ = "analyst_paper_banks"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(_PK, ForeignKey("app_users.id"), nullable=False, unique=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    start_bank: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    month: Mapped[date] = mapped_column(Date, nullable=False)  # primo giorno del mese in corso
    month_start_bank: Mapped[Decimal] = mapped_column(_EUR, nullable=False)


class AnalystSegniEntry(Base, TimestampMixin):
    """Una giocata del Diario messa in una progressione Segni. active_key = id della giocata finche' non viene tolta:
    una giocata sta in una sola progressione Segni alla volta."""

    __tablename__ = "analyst_segni_entries"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    progression_id: Mapped[int] = mapped_column(_PK, ForeignKey("analyst_segni_progressions.id"), nullable=False, index=True)
    entry_id: Mapped[int] = mapped_column(_PK, ForeignKey("analyst_entries.id"), nullable=False, index=True)
    active_key: Mapped[int | None] = mapped_column(_PK, nullable=True, unique=True)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)  # giorno della partita, ora italiana
    kickoff: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    quota: Mapped[Decimal] = mapped_column(Numeric(8, 3, asdecimal=True), nullable=False)
    bookmaker: Mapped[str | None] = mapped_column(String(40), nullable=True)
    mode: Mapped[str] = mapped_column(String(8), nullable=False)  # reale | carta al momento dell'aggiunta
    stake: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    chain_stake: Mapped[Decimal] = mapped_column(_EUR, nullable=False)  # prossima della catena (prima del tetto 10%)
    cycle_no: Mapped[int] = mapped_column(Integer, nullable=False)  # ciclo in corso all'aggiunta
    cycle_base: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    bank_at_insert: Mapped[Decimal] = mapped_column(_EUR, nullable=False)
    is_exception: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    exception_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    added_by: Mapped[int | None] = mapped_column(_PK, nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_by: Mapped[int | None] = mapped_column(_PK, nullable=True)
    remove_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(12), nullable=True)  # won | lost | void, dalla giocata
    profit: Mapped[Decimal | None] = mapped_column(_EUR, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AnalystSegniLog(Base, TimestampMixin):
    """Registro delle progressioni Segni: aggiunte, tolte, esposizione, modalita', pause e conferme. Mai cancellato."""

    __tablename__ = "analyst_segni_log"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    progression_id: Mapped[int | None] = mapped_column(_PK, nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(_PK, nullable=True)
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
