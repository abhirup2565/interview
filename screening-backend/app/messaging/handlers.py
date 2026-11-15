"""Which event types the Screening service consumes, and the function that handles each.

A handler receives the database session (already in the consumer's transaction: don't commit)
and the event envelope. Raise to have the message retried.
"""

from app.call_analysis.analyser import handle_call_completed
from app.call_analysis.events import CallEventType
from app.messaging.consumer import Handler
from app.screening.events import ScreeningEventType
from app.screening.screener import handle_application_received

HANDLERS: dict[str, Handler] = {
    ScreeningEventType.APPLICATION_RECEIVED: handle_application_received,  # a new application: queue its screening
    CallEventType.CALL_COMPLETED: handle_call_completed,  # a screening call is over: queue its analysis
}
