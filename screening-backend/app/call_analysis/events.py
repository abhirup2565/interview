"""The events of call analysis (RabbitMQ, exchange hr.events).

    in   call.completed            from comms_and_voice: an invitation's calls are over
    out  call_analysis.completed   to Recruitment: the outcome for one application's call
"""

from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel

AGGREGATE_TYPE = "CALL_ANALYSIS"


class CallEventType(StrEnum):
    CALL_COMPLETED = "call.completed"
    CALL_ANALYSIS_COMPLETED = "call_analysis.completed"


class CallCompleted(BaseModel):
    """As comms_and_voice publishes it (app/calls/events.py there). Holds no words: the transcript
    is fetched from its internal route."""

    invitation_id: int
    application_id: int
    job_code: str
    call_ids: list[int]
    complete: bool
    end_reason: str


class CallAnalysisCompleted(BaseModel):
    """Sent once an analysis is final: DONE (with a score), NO_TRANSCRIPT, NO_CRITERIA or FAILED.
    Holds no words of the call."""

    analysis_id: int
    invitation_id: int
    application_id: int
    job_code: str
    status: str
    score: Decimal | None = None
    complete: bool
    reason: str | None = None
