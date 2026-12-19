"""Cecchino V5: giocate degli specialisti (liste sigillate, docs/v5/LIVE_REGOLE.md)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, Float, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.cecchino_v4 import PkInteger


class CecchinoV5Play(Base):
    __tablename__ = "cecchino_v5_plays"
    __table_args__ = (
        UniqueConstraint("day", "specialist", "fixture_id", name="uq_cecchino_v5_plays_day_specialist_fixture"),
        Index("ix_cecchino_v5_plays_day", "day"),
        Index("ix_cecchino_v5_plays_fixture", "fixture_id"),
    )

    id: Mapped[int] = mapped_column(PkInteger, primary_key=True, autoincrement=True)
    day: Mapped[date] = mapped_column(Date, nullable=False)  # data della partita, ora di Roma
    specialist: Mapped[str] = mapped_column(String(24), nullable=False)  # tiri_porta | angoli | cartellini | valore
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # consigliata | osservazione
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    fixture_id: Mapped[int] = mapped_column(BigInteger, nullable=False)  # cecchino_v4_fixtures.id
    league_code: Mapped[str] = mapped_column(String(8), nullable=False)
    market_key: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    expected: Mapped[float | None] = mapped_column(Float, nullable=True)  # valore atteso della statistica
    probability: Mapped[float] = mapped_column(Float, nullable=False)
    prob_prudent: Mapped[float] = mapped_column(Float, nullable=False)
    quota: Mapped[float] = mapped_column(Float, nullable=False)
    bookmaker_id: Mapped[int] = mapped_column(Integer, nullable=False)
    taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # orario della quota
    closing_quota: Mapped[float | None] = mapped_column(Float, nullable=True)
    clv: Mapped[float | None] = mapped_column(Float, nullable=True)
    # 18/11/2026 (Giovanni): chiusura dell'esito opposto (stesso book, stessa linea) e CLV senza margine
    closing_opposite: Mapped[float | None] = mapped_column(Float, nullable=True)
    clv_novig: Mapped[float | None] = mapped_column(Float, nullable=True)
    result: Mapped[str | None] = mapped_column(String(16), nullable=True)
    profit_units: Mapped[float | None] = mapped_column(Float, nullable=True)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # combo (dal 24/10/2026): giocate della combo [{key, label}] e dettagli; bookmaker_id 0 = prodotto delle singole, -1 = senza quote
    legs_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class CecchinoV5FoundQuote(Base):
    """Quota trovata davvero sul proprio bookmaker per un consiglio della scheda V5 (07/12/2026,
    docs/v5/esami/SCHEDA_PROVA_PREREGISTRAZIONE.md): una per giocata e utente, solo prima del calcio d'inizio."""

    __tablename__ = "cecchino_v5_found_quotes"
    __table_args__ = (UniqueConstraint("play_id", "user_key", name="uq_cecchino_v5_found_quotes_play_user"),)

    id: Mapped[int] = mapped_column(PkInteger, primary_key=True, autoincrement=True)
    play_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)  # cecchino_v5_plays.id
    user_key: Mapped[str] = mapped_column(String(32), nullable=False)  # u<id> oppure admin
    user_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    quota: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CecchinoV5MarketReport(Base):
    """Segnalazione «non c'è su Bet365» di una giocata mostrata della V5 (08/12/2026,
    app/services/cecchino_v5/bet365_markets.py): una per giocata e utente. Annullare non cancella la riga."""

    __tablename__ = "cecchino_v5_market_reports"
    __table_args__ = (UniqueConstraint("play_id", "user_key", name="uq_cecchino_v5_market_reports_play_user"),)

    id: Mapped[int] = mapped_column(PkInteger, primary_key=True, autoincrement=True)
    play_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)  # cecchino_v5_plays.id
    fixture_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    league_code: Mapped[str] = mapped_column(String(8), nullable=False)
    market: Mapped[str] = mapped_column(String(24), nullable=False)  # mercato della scheda, es. porta_squadra
    market_key: Mapped[str] = mapped_column(String(80), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    user_key: Mapped[str] = mapped_column(String(32), nullable=False)  # u<id> oppure admin
    user_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CecchinoV5AnalystReport(Base):
    """Analista AI della V5 (08/12/2026, docs/v5/esami/ANALISTA_AI_PREREGISTRAZIONE.md): i sei controlli, la sintesi e
    le fonti di una partita. Una riga per partita; vale l'ultimo invio prima del calcio d'inizio."""

    __tablename__ = "cecchino_v5_analyst_reports"

    id: Mapped[int] = mapped_column(PkInteger, primary_key=True, autoincrement=True)
    fixture_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)  # cecchino_v4_fixtures.id
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    checks_json: Mapped[dict] = mapped_column(JSON, nullable=False)  # controllo -> niente | segnalo | non_trovato
    summary: Mapped[str] = mapped_column(String(1000), nullable=False)
    sources_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # canoni di esposizione che la partita soddisfaceva al momento del giudizio: [{key, text}]
    exposure_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # lettura della partita (19/12/2026, docs/v5/LETTURA_PARTITA_PIANO.md): {punti, giocherei, niente}
    lettura_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    author: Mapped[str] = mapped_column(String(64), nullable=False)
    revisions: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CecchinoV5AnalystProposal(Base):
    """Consiglio «giocherei» dell'analista AI (19/12/2026, fase 4): una giocata della partita o una linea di squadra, con
    la probabilita' della V5 al momento del consiglio. Vale l'ultimo invio prima del calcio d'inizio (active); i consigli
    sostituiti restano, non attivi. L'esito si legge dalla giocata o dalle statistiche della partita."""

    __tablename__ = "cecchino_v5_analyst_proposals"
    __table_args__ = (Index("ix_cecchino_v5_analyst_proposals_fixture", "fixture_id"),)

    id: Mapped[int] = mapped_column(PkInteger, primary_key=True, autoincrement=True)
    fixture_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    play_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # cecchino_v5_plays.id, se e' una giocata
    market_key: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    probability: Mapped[float] = mapped_column(Float, nullable=False)
    model: Mapped[str | None] = mapped_column(String(16), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    author: Mapped[str] = mapped_column(String(64), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CecchinoV5AnalystVerdict(Base):
    """Giudizio dell'analista AI su una giocata sigillata della scheda V5: confermo, dubbio o scarto, con il motivo.
    Una riga per giocata; non tocca la giocata ne' la sua probabilita'."""

    __tablename__ = "cecchino_v5_analyst_verdicts"

    id: Mapped[int] = mapped_column(PkInteger, primary_key=True, autoincrement=True)
    play_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)  # cecchino_v5_plays.id
    fixture_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    verdict: Mapped[str] = mapped_column(String(16), nullable=False)  # confermo | dubbio | scarto
    reason: Mapped[str] = mapped_column(String(16), nullable=False)  # nessuno | assenze | turnover | ...
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    author: Mapped[str] = mapped_column(String(64), nullable=False)
    revisions: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
