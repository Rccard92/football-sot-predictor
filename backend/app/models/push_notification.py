"""Notifiche push delle progressioni (09/12/2026).

Tre tabelle:
- push_subscriptions: un dispositivo (browser o icona sulla Home) iscritto alle notifiche, di un utente o
  dell'accesso di emergenza (owner_key «user:<id>» oppure «emergency»);
- push_prefs: cosa vuole ricevere ognuno (chi seguire, quali avvisi), una riga per owner_key;
- push_events: registro degli avvisi gia' preparati, uno per chiave (es. «started:123»): serve a non mandarli due
  volte ed e' anche l'elenco «ultimi avvisi» in pagina.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

_PK = BigInteger().with_variant(Integer(), "sqlite")


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    owner_key: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # user:<id> | emergency
    user_id: Mapped[int | None] = mapped_column(_PK, ForeignKey("app_users.id"), nullable=True)
    endpoint_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    endpoint: Mapped[str] = mapped_column(Text, nullable=False)
    p256dh: Mapped[str] = mapped_column(String(200), nullable=False)
    auth: Mapped[str] = mapped_column(String(64), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fail_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PushPrefs(Base):
    __tablename__ = "push_prefs"

    owner_key: Mapped[str] = mapped_column(String(40), primary_key=True)
    prefs_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PushEvent(Base):
    __tablename__ = "push_events"

    id: Mapped[int] = mapped_column(_PK, primary_key=True, autoincrement=True)
    event_key: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # added | started | goal | won | lost | void | day | bootstrap
    analyst_user_id: Mapped[int | None] = mapped_column(_PK, nullable=True, index=True)  # di chi e' la giocata
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    sent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
