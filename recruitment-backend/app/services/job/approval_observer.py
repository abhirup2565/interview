"""Moves a job on when its approval request finishes (observer of the outbox dispatcher)."""

import logging
from collections.abc import Callable
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.context import request_context
from app.core.database import SessionLocal
from app.events.contracts import EventEnvelope
from app.models.authorisation import AuthorisationStatus
from app.services.authorisation.events import AuthorisationEventType
from app.services.job.job_service import JobService
from app.services.job.states import ENTITY_TYPE

logger = logging.getLogger(__name__)

SYSTEM_ACTOR = "SYSTEM"

# event type -> (outcome, payload field holding the decider, payload field holding the comment)
_OUTCOMES = {
    AuthorisationEventType.REQUEST_APPROVED: (AuthorisationStatus.APPROVED, None, None),
    AuthorisationEventType.REQUEST_REJECTED: (AuthorisationStatus.REJECTED, "decided_by", "comment"),
    AuthorisationEventType.REQUEST_CANCELLED: (AuthorisationStatus.CANCELLED, "cancelled_by", "reason"),
}


class JobApprovalObserver:
    """Approved -> the job becomes APPROVED; rejected or cancelled -> back to DRAFT.

    Delivery is at least once, so a repeated or stale event changes nothing
    (JobService.apply_request_outcome checks the job still waits on that request)."""

    def __init__(self, session_factory: Callable[[], Session]):
        self.session_factory = session_factory

    def handle(self, envelope: EventEnvelope) -> None:
        mapping = _OUTCOMES.get(envelope.event_type)
        payload = envelope.payload
        if mapping is None or payload.get("entity_type") != ENTITY_TYPE:
            return
        outcome, actor_field, comment_field = mapping
        actor = (payload.get(actor_field) if actor_field else None) or SYSTEM_ACTOR
        completed_at = payload.get("completed_at")

        with self.session_factory() as db, request_context(actor):
            applied = JobService(db).apply_request_outcome(
                job_id=int(payload["entity_id"]),
                request_id=int(payload["request_id"]),
                outcome=outcome,
                comment=payload.get(comment_field) if comment_field else None,
                completed_at=datetime.fromisoformat(completed_at).replace(tzinfo=None) if completed_at else None,
            )
        if not applied:
            logger.info("Job %s: ignored %s (stale or already applied)", payload["entity_id"], envelope.event_type)


# The instance the app subscribes to the outbox dispatcher (see app/main.py).
job_approval_observer = JobApprovalObserver(SessionLocal)
