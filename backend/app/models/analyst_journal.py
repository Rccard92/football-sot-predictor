"""Diario analisi (dal 30/10/2026): le giocate scelte da un analista e le sue progressioni di cassa.

Sostituisce il file "IL CECCHINO (Report).xlsm": scheda pronostico (checklist), gare della settimana, esiti,
report e gestione cassa con i metodi Cecchino / CeccXino / 8a Meraviglia.
Decisioni dell'utente (30/10/2026): puntate reali in euro; ogni analista vede solo le sue giocate, gli
amministratori tutte; una giocata si blocca al calcio d'inizio (restano modificabili solo le note).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.mixins import TimestampMixin

_PK = BigInteger().with_variant(Integer(), "sqlite")

ENTRY_PENDING = "pending"
ENTRY_WON = "won"
ENTRY_LOST = "lost"
ENTRY_VOID = "void"

CYCLE_OPEN = "aperta"
CYCLE_CLOSED = "chiusa"


class AnalystCycle(Base, TimestampMixin):
    """Una progressione di cassa: metodo, impostazioni iniziali e le giocate collegate."""

    __tablename__ = "analyst_cycles"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(_PK, ForeignKey("app_users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    method: Mapped[str] = mapped_column(String(16), nullable=False)  # cecchino | ceccxino | meraviglia
    settings_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=CYCLE_OPEN)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AnalystEntry(Base, TimestampMixin):
    """Una giocata del diario (una riga del foglio "GARE ATTUALE KW" + la sua scheda pronostico)."""

    __tablename__ = "analyst_entries"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(_PK, ForeignKey("app_users.id"), nullable=False, index=True)
    cycle_id: Mapped[int | None] = mapped_column(_PK, ForeignKey("analyst_cycles.id"), nullable=True, index=True)
    # partita (da Cecchino Today); se viene rinviata si segue con provider_fixture_id
    today_fixture_id: Mapped[int | None] = mapped_column(_PK, nullable=True, index=True)
    provider_fixture_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    match_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    kickoff: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    league_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    country_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    home_team: Mapped[str] = mapped_column(String(120), nullable=False)
    away_team: Mapped[str] = mapped_column(String(120), nullable=False)
    # pronostico
    source: Mapped[str] = mapped_column(String(24), nullable=False)  # today | bet_builder | bet_builder_v3
    market_key: Mapped[str] = mapped_column(String(24), nullable=False)
    market_label: Mapped[str] = mapped_column(String(40), nullable=False)
    quota: Mapped[float] = mapped_column(Float, nullable=False)
    stake: Mapped[float | None] = mapped_column(Float, nullable=True)  # euro puntati
    stake_suggested: Mapped[float | None] = mapped_column(Float, nullable=True)  # dal metodo, quando e' stata salvata
    tool_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)  # cosa diceva il tool in quel momento
    # scheda pronostico: {chiave: {"value": favorevole|neutro|contrario, "note": "..."}}
    checklist_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    analysis_note: Mapped[str | None] = mapped_column(Text, nullable=True)  # descrizione modalita' di intervento
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)  # modificabili anche dopo la partita
    minutes_spent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # esito (automatico dai risultati)
    outcome: Mapped[str] = mapped_column(String(12), nullable=False, default=ENTRY_PENDING)
    result_ht: Mapped[str | None] = mapped_column(String(12), nullable=True)
    result_ft: Mapped[str | None] = mapped_column(String(12), nullable=True)
    profit: Mapped[float | None] = mapped_column(Float, nullable=True)  # euro
    profit_units: Mapped[float | None] = mapped_column(Float, nullable=True)  # a 1 unita'
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # controllo delle regole di acquisto al salvataggio (07/11/2026): tipo di partita, quota Cecchino, avvisi
    rule_check_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # quota presa e CLV (09/11/2026): "quota" e' la quota presa dall'analista, con il suo bookmaker;
    # la quota del tool (book di Today) resta a parte con l'ora in cui e' stata letta
    bookmaker: Mapped[str | None] = mapped_column(String(40), nullable=True)
    quota_tool: Mapped[float | None] = mapped_column(Float, nullable=True)
    quota_tool_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # chiusura: quota riletta 60 minuti prima del calcio d'inizio (Bet365, poi Pinnacle, poi Betfair)
    closing_quota: Mapped[float | None] = mapped_column(Float, nullable=True)
    closing_bookmaker: Mapped[str | None] = mapped_column(String(40), nullable=True)
    closing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closing_status: Mapped[str | None] = mapped_column(String(16), nullable=True)  # ok | nd
    closing_note: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # dal 18/11/2026 (Giovanni): CLV = quota presa x probabilita' di chiusura senza margine - 1;
    # la vecchia formula (quota presa / chiusura - 1) resta in clv_ratio per confronto
    clv: Mapped[float | None] = mapped_column(Float, nullable=True)
    clv_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    closing_prob: Mapped[float | None] = mapped_column(Float, nullable=True)  # chiusura senza margine
    # capitolato del 24/11/2026: eccezione (segno bloccato registrato con il motivo), le tre domande e "cosa
    # potrebbe smentire questa giocata?" al posto della checklist, scheda tecnica salvata e non modificabile
    is_exception: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    exception_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    answers_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    risk_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    tech_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # chiusura in diretta delle giocate in progressione (06/12/2026): settle_source "live" quando l'esito e' stato
    # deciso a partita in corso (o appena finita); live_settle_json conserva minuto, punteggio visto e l'ultima
    # osservazione, poi il ricontrollo con il finale ufficiale (verified true/false)
    settle_source: Mapped[str | None] = mapped_column(String(8), nullable=True)
    live_settle_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # giocate LIVE (correzioni del 06/12/2026, punto 10): is_live true per le giocate salvate a gara in corso;
    # live_json = minuto, risultato e ora del salvataggio messi dal tool, controllo antitrucco, conferma o
    # annullamento di un amministratore (services/analyst/live_entries.py). None per le giocate pre-gara.
    is_live: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    live_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # notizia dell'ultima ora (16/12/2026, Parte B): domanda unica, proposta del tool, ricerca «Cerca notizie» e
    # versione della regola (services/analyst/news.py). None per le giocate salvate prima: answers_json resta.
    news_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # ritocchi del 17/12/2026: storico del segno come mostrato nella scheda al salvataggio (scarto, fascia, resa,
    # gare) e «dati da verificare» (si/no, motivi, conferma dell'analista). None per le giocate salvate prima.
    storico_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    data_check_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # progressioni Segni automatiche (20/12/2026): dove e' finita la X o la X PT al salvataggio (progressione Segni o
    # carta, con il motivo). None per le altre giocate e per quelle salvate prima (services/analyst/segni_auto.py).
    segni_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # Word unico del 30/12/2026: versione del tool al salvataggio (punto 7) e consigli mostrati, con la probabilita'
    # corretta (punto 12). Si scrivono una volta e non si ricalcolano piu'. None per le giocate salvate prima.
    tool_version: Mapped[str | None] = mapped_column(String(24), nullable=True)
    advice_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class AnalystMatchNote(Base, TimestampMixin):
    """Nota dell'analista su una partita della Tabella analisi (dal 05/11/2026): una per analista e partita.

    Non e' una giocata: resta modificabile anche dopo il calcio d'inizio."""

    __tablename__ = "analyst_match_notes"
    __table_args__ = (UniqueConstraint("user_id", "today_fixture_id", name="uq_analyst_match_notes_user_fixture"),)

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(_PK, ForeignKey("app_users.id"), nullable=False, index=True)
    today_fixture_id: Mapped[int] = mapped_column(_PK, nullable=False, index=True)
    note: Mapped[str] = mapped_column(Text, nullable=False)


class AnalystEntryReview(Base, TimestampMixin):
    """Revisione di una giocata dopo la partita (dal 07/11/2026): una per persona e giocata.

    La scrivono l'analista della giocata e gli amministratori, per rianalizzare soprattutto le gare sbagliate;
    resta modificabile e svuotarla non cancella la riga."""

    __tablename__ = "analyst_entry_reviews"
    __table_args__ = (UniqueConstraint("entry_id", "user_id", name="uq_analyst_entry_reviews_entry_user"),)

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    entry_id: Mapped[int] = mapped_column(_PK, ForeignKey("analyst_entries.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(_PK, ForeignKey("app_users.id"), nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    tags: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)  # motivi d'errore scelti da chi rivede
    # correttivi del 04/12/2026 (prompt 11): per le eccezioni, "Il motivo ha retto?" (si | no | in_parte) e nota
    held: Mapped[str | None] = mapped_column(String(8), nullable=True)
    held_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class AnalystSetting(Base, TimestampMixin):
    """Impostazioni del Diario modificabili dagli amministratori (dal 07/11/2026), es. le regole di acquisto."""

    __tablename__ = "analyst_settings"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    updated_by: Mapped[int | None] = mapped_column(_PK, ForeignKey("app_users.id"), nullable=True)
