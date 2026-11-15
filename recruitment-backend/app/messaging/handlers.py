"""Which event types this service consumes, and the function that handles each.

A handler receives the database session (already in the consumer's transaction: don't commit)
and the event envelope. Raise to have the message retried.
"""

from app.messaging.consumer import Handler
from app.services.application.events import ApplicationEventType
from app.services.application.call_analysis import handle_call_analysis_completed
from app.services.application.intake import handle_resume_received
from app.services.application.screening import handle_screening_completed

HANDLERS: dict[str, Handler] = {
    ApplicationEventType.RESUME_RECEIVED: handle_resume_received,  # an application mail, from Notification
    ApplicationEventType.SCREENING_COMPLETED: handle_screening_completed,  # a CV's screening outcome, from Screening
    ApplicationEventType.CALL_ANALYSIS_COMPLETED: handle_call_analysis_completed,  # a call's analysis, from Screening
}
