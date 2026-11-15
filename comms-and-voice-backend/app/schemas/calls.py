"""Invitations and calls as the API returns them."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, PositiveInt

from app.core.schemas import AuditOut
from app.models.calls import CallEndReason, InvitationStatus, ItemStatus, Speaker


class InvitationCreate(BaseModel):
    application_id: PositiveInt


class CallOut(BaseModel):
    """A call without its words (see CallDetailOut)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    started_at: datetime
    ended_at: datetime | None  # None while it runs
    end_reason: CallEndReason | None
    model: str


class InvitationOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    job_id: int
    job_code: str
    job_title: str
    status: InvitationStatus
    expires_at: datetime
    emailed_at: datetime | None
    email_error: str | None  # why Notification couldn't send it
    calls: list[CallOut]


class TurnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    seq: int
    speaker: Speaker
    text: str
    spoken_at: datetime


class CallDetailOut(CallOut):
    invitation_id: int
    application_id: int
    turns: list[TurnOut]


class ChecklistItemOut(BaseModel):
    """An interview checklist item the calls covered. `number`: 1… for the job's questions in
    question-group order, then its selection criteria in their order (Recruitment's call input).
    SKIPPED: a criterion the team assesses itself, left out of the call (and of the call's score)."""

    model_config = ConfigDict(from_attributes=True)

    number: int
    status: ItemStatus


class InvitationTranscriptOut(BaseModel):
    """All of an invitation's calls with their words, oldest first (a candidate may have come back),
    and which checklist items they covered or skipped."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    job_code: str
    status: InvitationStatus
    calls: list[CallDetailOut]
    checklist: list[ChecklistItemOut]


class PublicCallView(BaseModel):
    """What the candidate's page shows before the call. OPEN: the link works."""

    state: str  # OPEN, EXPIRED, COMPLETED, CANCELLED, NOT_FOUND
    job_title: str | None = None
    expires_at: datetime | None = None
