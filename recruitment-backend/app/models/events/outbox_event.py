from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, DateTime, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.core.db_types import enum_column_type


class OutboxStatus(StrEnum):
    PENDING = "PENDING"  # waiting to be delivered (or to be retried)
    PUBLISHED = "PUBLISHED"
    FAILED = "FAILED"  # gave up after too many attempts; needs a look


class OutboxEvent(AuditMixin, Base):
    """An event saved in the same transaction as the change that caused it,
    then delivered to observers by the OutboxDispatcher."""

    __tablename__ = "outbox_events"
    __table_args__ = (
        Index("ix_outbox_status_id", "status", "id"),
        Index("ix_outbox_aggregate", "aggregate_type", "aggregate_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(36), unique=True)
    event_type: Mapped[str] = mapped_column(String(100))
    # The record the event is about, e.g. ("AUTHORISATION_REQUEST", "12").
    # Events of one record are delivered in order.
    aggregate_type: Mapped[str] = mapped_column(String(50))
    aggregate_id: Mapped[str] = mapped_column(String(50))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)  # the whole EventEnvelope
    status: Mapped[OutboxStatus] = mapped_column(enum_column_type(OutboxStatus), default=OutboxStatus.PENDING)
    attempts: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None] = mapped_column(String(1000), default=None)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
