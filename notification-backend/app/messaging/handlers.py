"""Which event types the Notification service consumes, and the function that handles each.

A handler receives the database session (already in the consumer's transaction: don't commit)
and the event envelope. Raise to have the message retried.

"""

from app.intake.events import IntakeEventType
from app.intake.service import handle_intake_result
from app.messaging.consumer import Handler
from app.outbound.events import OutboundEventType
from app.outbound.sender import handle_invitation_created

HANDLERS: dict[str, Handler] = {
    IntakeEventType.APPLICATION_INTAKE_RESULT: handle_intake_result,  # Recruitment's answer for a forwarded mail
    OutboundEventType.INVITATION_CREATED: handle_invitation_created,   # comms_and_voice: email this call link
}
