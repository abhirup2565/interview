"""The events of the screening, in and out (RabbitMQ, exchange hr.events).

    in   application.received   from Recruitment: a new application whose CV should be screened
    out  screening.completed    to Recruitment (step 5): the outcome for one application
"""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel

AGGREGATE_TYPE = "SCREENING"


class ScreeningEventType(StrEnum):
    APPLICATION_RECEIVED = "application.received"
    SCREENING_COMPLETED = "screening.completed"


class ApplicationReceived(BaseModel):
    """As Recruitment publishes it (app/services/application/events.py there)."""

    application_id: int
    candidate_id: int
    job_id: int
    job_code: str
    cv_key: str
    received_at: datetime


class ScreeningCompleted(BaseModel):
    """Sent once a screening is final: DONE (with a score), UNREADABLE, NO_CRITERIA or FAILED.
    Holds no CV content: the details stay here, behind the Screening API."""

    screening_id: int
    application_id: int
    job_code: str
    status: str
    score: Decimal | None = None
    pass_mark: int | None = None
    suggestion: str | None = None  # PASS / BELOW; None without a score or a pass mark
    reason: str | None = None
