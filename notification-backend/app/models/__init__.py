"""Every table of the Notification service. Importing this registers them on Base.metadata."""

from app.models.events import OutboxEvent, ProcessedEvent
from app.models.intake import InboundEmail, InboundEmailStatus

__all__ = ["InboundEmail", "InboundEmailStatus", "OutboxEvent", "ProcessedEvent"]
