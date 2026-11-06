from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.audit_mixin import utc_now
from app.core.database import Base


class ProcessedEvent(Base):
    """The *inbox*: ids of events this service has already handled from RabbitMQ.

    Delivery is "at least once": after a crash or a lost acknowledgement the same message can
    arrive again. The consumer inserts the event id in the same transaction as the handler's
    work; a second delivery fails the unique key and is skipped."""

    __tablename__ = "processed_events"

    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(100))
    processed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
