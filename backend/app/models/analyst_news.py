"""Ricerche «Cerca notizie» del Diario (Parte B del prompt unico del 16/12/2026).

Una riga per clic: chi, quale partita e segno, quando, e il riassunto dei tre riquadri (stato, formazioni uscite,
titolari abituali mancanti, quota Bet365 in quel momento, risposta proposta). Al salvataggio della giocata il
riassunto si copia in analyst_entries.news_json, cosi' ora e quota del clic non dipendono da quello che manda la pagina.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.mixins import TimestampMixin

_PK = BigInteger().with_variant(Integer(), "sqlite")


class AnalystNewsSearch(Base, TimestampMixin):
    __tablename__ = "analyst_news_searches"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(_PK, ForeignKey("app_users.id"), nullable=False, index=True)
    today_fixture_id: Mapped[int] = mapped_column(_PK, nullable=False, index=True)
    market_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
