"""Delivers outbox events to observers (observer pattern).

The dispatcher is the subject: observers subscribe and get every event. Today
the only observer logs; later a forwarder sends events to the notification
microservice, and features can react in-process (e.g. publish an approved job).
"""

import asyncio
import logging
from collections.abc import Callable
from typing import Protocol

from opentelemetry import propagate, trace
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit_mixin import utc_now
from app.core.metrics import OUTBOX_DELIVERIES
from app.core import telemetry
from app.events.contracts import EventEnvelope
from app.models.events.outbox_event import OutboxEvent, OutboxStatus

logger = logging.getLogger(__name__)

DISPATCHER_ID = "OUTBOX"  # recorded as modified_by on outbox rows


class EventObserver(Protocol):
    def handle(self, envelope: EventEnvelope) -> None:
        """React to one event. Raise to have it retried later.

        Delivery is at least once: ignore an `event_id` you have already handled.
        """


class LoggingObserver:
    """Writes every event to the log."""

    def handle(self, envelope: EventEnvelope) -> None:
        logger.info("Event %s %s: %s", envelope.event_type, envelope.event_id, envelope.payload)


class OutboxDispatcher:
    def __init__(self, session_factory: Callable[[], Session], max_attempts: int = 10):
        self.session_factory = session_factory
        self.max_attempts = max_attempts
        self._observers: list[EventObserver] = []

    # ----- Subject -----

    def subscribe(self, observer: EventObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def unsubscribe(self, observer: EventObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    @property
    def observers(self) -> list[EventObserver]:
        return list(self._observers)

    # ----- Delivery -----

    def dispatch_pending(self, limit: int = 100) -> int:
        """Deliver up to `limit` pending events, oldest first. Returns how many were published.

        Rows are locked with SKIP LOCKED, so several app instances can run this
        at once without sending an event twice. If an event of a record fails,
        later events of the same record wait, so each record's events stay in order.
        """
        delivered = 0
        with self.session_factory() as db:
            # READ COMMITTED: lock only the rows picked, not the gaps around them. Under
            # MySQL's default (REPEATABLE READ) the gap locks would block observers that
            # record new events from their own session (e.g. the job approval observer).
            db.connection(execution_options={"isolation_level": "READ COMMITTED"})
            rows = db.scalars(
                select(OutboxEvent)
                .where(OutboxEvent.status == OutboxStatus.PENDING)
                .order_by(OutboxEvent.id)
                .limit(limit)
                .with_for_update(skip_locked=True)
            ).all()

            if not rows:  # nothing to do: no trace (see SkipBackgroundQueries in telemetry.py)
                return 0

            # A trace for this run: one span per event, the observers' work inside it.
            with telemetry.tracer.start_as_current_span("outbox.dispatch", attributes={"outbox.events": len(rows)}):
                blocked: set[tuple[str, str]] = set()
                for row in rows:
                    aggregate = (row.aggregate_type, row.aggregate_id)
                    if aggregate in blocked:
                        continue
                    # The delivery continues the trace of the request that recorded the event,
                    # and links back to this dispatch run.
                    origin = (row.payload or {}).get("trace_context")
                    with telemetry.tracer.start_as_current_span(
                        f"outbox.deliver {row.event_type}",
                        context=propagate.extract(origin) if origin else None,
                        links=[trace.Link(trace.get_current_span().get_span_context())],
                        attributes={"event.id": str(row.event_id), "event.type": row.event_type},
                    ):
                        if self._deliver(row):
                            delivered += 1
                        elif row.status == OutboxStatus.PENDING:
                            blocked.add(aggregate)
                db.commit()
        return delivered

    def _deliver(self, row: OutboxEvent) -> bool:
        envelope = EventEnvelope.model_validate(row.payload)
        try:
            for observer in self.observers:
                observer.handle(envelope)
        except Exception as exc:  # any observer failure: retry the whole event later
            row.attempts += 1
            row.last_error = f"{type(exc).__name__}: {exc}"[:1000]
            if row.attempts >= self.max_attempts:
                row.status = OutboxStatus.FAILED
                OUTBOX_DELIVERIES.labels("failed").inc()
                logger.error("Giving up on event %s after %d attempts: %s", row.event_id, row.attempts, exc)
            else:
                OUTBOX_DELIVERIES.labels("retry").inc()
                logger.warning("Event %s failed (attempt %d), will retry: %s", row.event_id, row.attempts, exc)
            row.set_audit_mixin_on_update(DISPATCHER_ID)
            return False
        row.status = OutboxStatus.PUBLISHED
        OUTBOX_DELIVERIES.labels("delivered").inc()
        row.published_at = utc_now()
        row.last_error = None
        row.set_audit_mixin_on_update(DISPATCHER_ID)
        return True


async def run_dispatch_loop(dispatcher: OutboxDispatcher, interval_seconds: float) -> None:
    """Background loop for the app's lifespan. The database work runs in a thread."""
    while True:
        try:
            await asyncio.to_thread(dispatcher.dispatch_pending)
        except Exception:
            logger.exception("Outbox dispatch failed")
        await asyncio.sleep(interval_seconds)
