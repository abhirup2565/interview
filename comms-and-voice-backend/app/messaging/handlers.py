"""Which event types comms_and_voice consumes, and the function that handles each.

A handler receives the database session (already in the consumer's transaction: don't commit)
and the event envelope. Raise to have the message retried.
"""

from sqlalchemy.orm import Session

from app.calls.events import CommsEventType, InvitationEmailed
from app.calls.invitations import InvitationService
from app.events import EventEnvelope
from app.messaging.consumer import Handler


def handle_invitation_emailed(db: Session, envelope: EventEnvelope) -> None:
    InvitationService(db).mark_emailed(InvitationEmailed.model_validate(envelope.payload), failed=False)


def handle_invitation_email_failed(db: Session, envelope: EventEnvelope) -> None:
    InvitationService(db).mark_emailed(InvitationEmailed.model_validate(envelope.payload), failed=True)


HANDLERS: dict[str, Handler] = {
    CommsEventType.INVITATION_EMAILED: handle_invitation_emailed,          # Notification sent the link
    CommsEventType.INVITATION_EMAIL_FAILED: handle_invitation_email_failed,  # ...or couldn't
}
