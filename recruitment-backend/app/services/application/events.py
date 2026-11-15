"""The events of candidate intake and screening (Recruitment's copy of the contracts shared with
Notification and Screening).

    Notification ──resume.received──▶ Recruitment ──application.intake_result──▶ Notification
                                                  ──application.received──▶ Screening
    Screening ──screening.completed──▶ Recruitment (the score and suggestion, on the application)
    Screening ──call_analysis.completed──▶ Recruitment (the screening call's score, on the application)
"""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel


class ApplicationEventType:
    RESUME_RECEIVED = "resume.received"                       # consumed (from Notification)
    APPLICATION_INTAKE_RESULT = "application.intake_result"   # published: the answer to one mail
    APPLICATION_RECEIVED = "application.received"             # published: a new application exists
    SCREENING_COMPLETED = "screening.completed"               # consumed (from Screening): its CV's outcome
    CALL_ANALYSIS_COMPLETED = "call_analysis.completed"       # consumed (from Screening): its call's outcome


AGGREGATE_TYPE = "APPLICATION"


class ResumeReceived(BaseModel):
    inbound_email_id: int
    message_id: str
    email: str
    first_name: str
    last_name: str
    phone: str
    job_code: str
    cv_key: str
    cv_filename: str
    received_at: datetime


class IntakeOutcome(StrEnum):
    ACCEPTED = "ACCEPTED"
    DUPLICATE = "DUPLICATE"
    REJECTED = "REJECTED"


class ApplicationIntakeResult(BaseModel):
    inbound_email_id: int
    outcome: IntakeOutcome
    reason: str | None = None
    candidate_id: int | None = None
    application_id: int | None = None


class ApplicationReceived(BaseModel):
    application_id: int
    candidate_id: int
    job_id: int
    job_code: str
    cv_key: str
    received_at: datetime


class ScreeningCompleted(BaseModel):
    """As Screening publishes it (app/screening/events.py there)."""

    screening_id: int
    application_id: int
    job_code: str
    status: str                    # DONE, UNREADABLE, NO_CRITERIA, FAILED
    score: Decimal | None = None   # out of 100 (DONE only)
    pass_mark: int | None = None
    suggestion: str | None = None  # PASS / BELOW; None without a pass mark
    reason: str | None = None


class CallAnalysisCompleted(BaseModel):
    """As Screening publishes it (app/call_analysis/events.py there)."""

    analysis_id: int
    invitation_id: int
    application_id: int
    job_code: str
    status: str                   # DONE, NO_TRANSCRIPT, NO_CRITERIA, FAILED
    score: Decimal | None = None  # out of 100 (DONE only)
    complete: bool                # False: the candidate stopped early
    reason: str | None = None
