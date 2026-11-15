"""The events of screening calls (RabbitMQ, exchange hr.events).

    out  invitation.created        → Notification: email this link to the candidate
    in   invitation.emailed        ← Notification: it was sent
    in   invitation.email_failed   ← Notification: it couldn't be sent (and why)
    out  call.completed            → Screening: the calls are over; fetch the transcript to analyse
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel

AGGREGATE_TYPE = "CALL_INVITATION"


class CommsEventType(StrEnum):
    INVITATION_CREATED = "invitation.created"
    INVITATION_EMAILED = "invitation.emailed"
    INVITATION_EMAIL_FAILED = "invitation.email_failed"
    CALL_COMPLETED = "call.completed"


class InvitationCreated(BaseModel):
    """Everything Notification needs to write the email. `link` holds the token: this event is the
    only place it leaves this service (it travels inside RabbitMQ, never in logs)."""

    invitation_id: int
    application_id: int
    job_code: str
    job_title: str
    candidate_first_name: str
    candidate_last_name: str
    candidate_email: str
    link: str
    expires_at: datetime


class CallCompleted(BaseModel):
    """An invitation's calls are over: the transcript is ready to analyse. Holds no words: Screening
    fetches them from /internal/v1/invitations/{id}/transcript.

    `complete` is False when the candidate stopped early and the link expired before they came back:
    the transcript has only part of the answers."""

    invitation_id: int
    application_id: int
    job_code: str
    call_ids: list[int]
    complete: bool
    end_reason: str  # of the last call: COMPLETED, CANDIDATE_ENDED, TIME_LIMIT, DROPPED


class InvitationEmailed(BaseModel):
    """invitation.emailed, and invitation.email_failed with `error`."""

    invitation_id: int
    sent_at: datetime | None = None
    error: str | None = None
