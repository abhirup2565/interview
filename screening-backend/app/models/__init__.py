"""Every table of the Screening service. Importing this registers them on Base.metadata."""

from app.models.call_analysis import CallAnalysis, CallAnswer
from app.models.events import OutboxEvent, ProcessedEvent
from app.models.screening import Screening, ScreeningResult

__all__ = ["CallAnalysis", "CallAnswer", "OutboxEvent", "ProcessedEvent", "Screening", "ScreeningResult"]
