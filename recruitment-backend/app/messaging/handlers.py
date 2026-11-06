"""Which event types this service consumes, and the function that handles each.

A handler receives the database session (already in the consumer's transaction: don't commit)
and the event envelope. Raise to have the message retried.
"""

from app.messaging.consumer import Handler
from app.services.application.events import ApplicationEventType
from app.services.application.intake import handle_resume_received

HANDLERS: dict[str, Handler] = {
    ApplicationEventType.RESUME_RECEIVED: handle_resume_received,  # an application mail, from Notification
}
