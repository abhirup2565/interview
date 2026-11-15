"""Every table of the Notification service. Importing this registers them on Base.metadata."""

from app.models.events import OutboxEvent, ProcessedEvent
from app.models.intake import InboundEmail, InboundEmailStatus
from app.models.outbound import OutboundEmail

__all__ = ["InboundEmail", "InboundEmailStatus", "OutboundEmail", "OutboxEvent", "ProcessedEvent"]
