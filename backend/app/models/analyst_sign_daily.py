"""Archivio della tabella del Diario per segno e giorno (ritocchi del 17/12/2026, ritocchi 1 e 2).

Una riga per giorno, segno, fascia di scarto e fascia di quota, con le somme che servono a resa e intervallo al 95%:
segni, vinti, somma e somma dei quadrati del profitto a puntata fissa alla quota del mattino. Da quando si legge la
chiusura di tutte le gare (18/12/2026) anche CLV e vinte attese (probabilita' di chiusura senza margine, Bet365).

Si ricostruisce ogni notte dai dati salvati (Today del mattino ed esito finale): e' un riassunto, non un dato nuovo.
- storico della scheda = somma di tutte le righe dello stesso segno e della stessa fascia di scarto;
- Tabella B del Report = somma per gruppo di segni e fascia di quota nel periodo scelto.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

_PK = BigInteger().with_variant(Integer(), "sqlite")


class AnalystSignDaily(Base):
    __tablename__ = "analyst_sign_daily"
    __table_args__ = (UniqueConstraint("day", "market_key", "scarto_band", "quota_band", name="uq_analyst_sign_daily_cell"),)

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    market_key: Mapped[str] = mapped_column(String(16), nullable=False)
    scarto_band: Mapped[str] = mapped_column(String(8), nullable=False)  # lt0, 0_5, 5_10, 10_15, 15p, nd
    quota_band: Mapped[str] = mapped_column(String(8), nullable=False)  # lt145, 145_159, 160_199, 200p
    n: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    won: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    profit_sum: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    profit_sq: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    # dalla chiusura di tutte le gare: segni con la chiusura, somma CLV, somma probabilita' di chiusura, vinti tra quelli
    clv_n: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clv_sum: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    exp_sum: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    exp_won: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
