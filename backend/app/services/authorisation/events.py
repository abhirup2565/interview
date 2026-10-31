"""Authorisation events: the payloads other services (e.g. notifications) receive.

They travel inside an EventEnvelope (app/events/contracts.py). Keep changes
backwards compatible, or bump the envelope version.
"""

from datetime import datetime

from pydantic import BaseModel

AGGREGATE_TYPE = "AUTHORISATION_REQUEST"


class AuthorisationEventType:
    APPROVAL_REQUESTED = "authorisation.approval_requested"
    STEP_APPROVED = "authorisation.step_approved"
    REQUEST_APPROVED = "authorisation.request_approved"
    REQUEST_REJECTED = "authorisation.request_rejected"
    REQUEST_CANCELLED = "authorisation.request_cancelled"


class AuthorisationEventPayload(BaseModel):
    """Fields every authorisation event carries."""

    request_id: int
    template_code: str
    entity_type: str  # e.g. "JOB"
    entity_id: str  # e.g. "42"
    requested_by: str | None


class ApprovalRequested(AuthorisationEventPayload):
    """A step is waiting for a decision: tell its approvers."""

    step_no: int
    is_group: bool
    authoriser_group_code: str | None
    approver_employee_ids: list[str]


class StepApproved(AuthorisationEventPayload):
    step_no: int
    decided_by: str
    comment: str | None


class RequestApproved(AuthorisationEventPayload):
    completed_at: datetime


class RequestRejected(AuthorisationEventPayload):
    step_no: int
    decided_by: str
    comment: str


class RequestCancelled(AuthorisationEventPayload):
    cancelled_by: str | None
    reason: str | None
