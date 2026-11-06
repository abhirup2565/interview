"""The events of candidate intake, shared (by contract) with the Recruitment service.

    Notification ──resume.received──▶ Recruitment ──application.intake_result──▶ Notification

Payloads hold plain data only. Recruitment has its own copy of these shapes; change both
together, and bump the envelope's `version` for changes old readers can't handle.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class IntakeEventType:
    RESUME_RECEIVED = "resume.received"                       # published by Notification
    APPLICATION_INTAKE_RESULT = "application.intake_result"   # published by Recruitment


AGGREGATE_TYPE = "INBOUND_EMAIL"


class ResumeReceived(BaseModel):
    inbound_email_id: int
    message_id: str
    email: str            # the sender: the candidate's email address
    first_name: str
    last_name: str
    phone: str
    job_code: str
    cv_key: str           # where the PDF is stored (shared documents folder)
    cv_filename: str
    received_at: datetime


class IntakeOutcome(StrEnum):
    ACCEPTED = "ACCEPTED"
    DUPLICATE = "DUPLICATE"
    REJECTED = "REJECTED"


class ApplicationIntakeResult(BaseModel):
    inbound_email_id: int
    outcome: IntakeOutcome
    reason: str | None = None        # e.g. "job JOB-2026-0099 is not open for applications"
    candidate_id: int | None = None
    application_id: int | None = None
