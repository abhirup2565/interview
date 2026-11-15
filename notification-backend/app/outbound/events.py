"""The events of outgoing emails (Notification's copy of the contract with comms_and_voice).

    comms_and_voice ──invitation.created──▶ Notification: email this link to the candidate
    Notification ──invitation.emailed / invitation.email_failed──▶ comms_and_voice
"""

from datetime import datetime

from pydantic import BaseModel

AGGREGATE_TYPE = "OUTBOUND_EMAIL"


class OutboundEventType:
    INVITATION_CREATED = "invitation.created"            # consumed (from comms_and_voice)
    INVITATION_EMAILED = "invitation.emailed"            # published: sent
    INVITATION_EMAIL_FAILED = "invitation.email_failed"  # published: couldn't be sent, and why


class InvitationCreated(BaseModel):
    invitation_id: int
    application_id: int
    job_code: str
    job_title: str
    candidate_first_name: str
    candidate_last_name: str
    candidate_email: str
    link: str
    expires_at: datetime


class InvitationEmailed(BaseModel):
    invitation_id: int
    sent_at: datetime | None = None
    error: str | None = None
