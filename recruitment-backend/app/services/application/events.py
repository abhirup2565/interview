"""The events of candidate intake (Recruitment's copy of the contract shared with Notification).

    Notification ──resume.received──▶ Recruitment ──application.intake_result──▶ Notification
                                                  ──application.received──▶ (Screening, later)
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class ApplicationEventType:
    RESUME_RECEIVED = "resume.received"                       # consumed (from Notification)
    APPLICATION_INTAKE_RESULT = "application.intake_result"   # published: the answer to one mail
    APPLICATION_RECEIVED = "application.received"             # published: a new application exists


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
