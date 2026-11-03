"""Domain events: recorded in an outbox table, then delivered to observers.

    record_event(db, ...)          inside the transaction that makes the change
    outbox_dispatcher.subscribe()  to react to events (in-process or forwarding)
"""

from app.core.config import settings
from app.core.database import SessionLocal
from app.events.contracts import EventEnvelope
from app.events.dispatcher import EventObserver, LoggingObserver, OutboxDispatcher, run_dispatch_loop
from app.events.outbox import record_event

# The app's shared dispatcher, and the observer every app instance subscribes.
outbox_dispatcher = OutboxDispatcher(SessionLocal, max_attempts=settings.OUTBOX_MAX_ATTEMPTS)
logging_observer = LoggingObserver()

__all__ = [
    "EventEnvelope",
    "EventObserver",
    "LoggingObserver",
    "OutboxDispatcher",
    "logging_observer",
    "outbox_dispatcher",
    "record_event",
    "run_dispatch_loop",
]
