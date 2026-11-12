"""Every table of the Screening service. Importing this registers them on Base.metadata."""

from app.models.events import OutboxEvent, ProcessedEvent
from app.models.screening import Screening, ScreeningResult

__all__ = ["OutboxEvent", "ProcessedEvent", "Screening", "ScreeningResult"]
