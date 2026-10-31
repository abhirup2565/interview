"""The transactional outbox and its dispatcher (observer pattern)."""

import pytest
from sqlalchemy import select

from app.core.context import request_context
from app.core.database import SessionLocal, transaction
from app.events import EventEnvelope, OutboxDispatcher, record_event
from app.models.events import OutboxEvent, OutboxStatus


class Recorder:
    """An observer that remembers what it got, and can be told to fail."""

    def __init__(self, fail_times=0):
        self.received: list[EventEnvelope] = []
        self.fail_times = fail_times

    def handle(self, envelope):
        if self.fail_times:
            self.fail_times -= 1
            raise RuntimeError("mail server down")
        self.received.append(envelope)


@pytest.fixture(autouse=True)
def actor():
    with request_context("TESTER"):
        yield


def add_events(db, *items):
    """items: (aggregate_id, label)"""
    with transaction(db):
        for aggregate_id, label in items:
            record_event(db, "test.happened", "THING", aggregate_id, {"label": label})


def rows(db):
    # End the session's read snapshot (MySQL REPEATABLE READ) to see the dispatcher's commits.
    db.rollback()
    return list(db.scalars(select(OutboxEvent).order_by(OutboxEvent.id)))


def test_record_event_is_part_of_the_callers_transaction(db):
    with pytest.raises(RuntimeError):
        with transaction(db):
            record_event(db, "test.happened", "THING", 1, {"label": "lost"})
            raise RuntimeError("the change failed")
    assert rows(db) == []

    add_events(db, (1, "kept"))
    [row] = rows(db)
    assert row.status == OutboxStatus.PENDING and row.created_by == "TESTER"
    envelope = EventEnvelope.model_validate(row.payload)
    assert envelope.event_id == row.event_id and envelope.payload == {"label": "kept"}


def test_dispatch_delivers_in_order_to_every_observer_once(db):
    add_events(db, (1, "a"), (2, "b"), (1, "c"))
    first, second = Recorder(), Recorder()
    dispatcher = OutboxDispatcher(SessionLocal)
    dispatcher.subscribe(first)
    dispatcher.subscribe(second)
    dispatcher.subscribe(first)  # subscribing twice has no effect

    assert dispatcher.dispatch_pending() == 3
    assert [e.payload["label"] for e in first.received] == ["a", "b", "c"]
    assert [e.payload["label"] for e in second.received] == ["a", "b", "c"]
    assert all(row.status == OutboxStatus.PUBLISHED and row.published_at for row in rows(db))
    assert dispatcher.dispatch_pending() == 0  # nothing is sent again

    dispatcher.unsubscribe(second)
    add_events(db, (3, "d"))
    dispatcher.dispatch_pending()
    assert len(second.received) == 3 and len(first.received) == 4


def test_failed_event_is_retried_and_keeps_its_record_in_order(db):
    add_events(db, (1, "a1"), (1, "a2"), (2, "b1"))
    flaky = Recorder(fail_times=1)
    dispatcher = OutboxDispatcher(SessionLocal)
    dispatcher.subscribe(flaky)

    # a1 fails; a2 waits behind it (same record); b1 (another record) still goes out.
    assert dispatcher.dispatch_pending() == 1
    a1, a2, b1 = rows(db)
    assert (a1.status, a1.attempts, a1.last_error) == (OutboxStatus.PENDING, 1, "RuntimeError: mail server down")
    assert (a2.status, b1.status) == (OutboxStatus.PENDING, OutboxStatus.PUBLISHED)

    assert dispatcher.dispatch_pending() == 2
    assert [e.payload["label"] for e in flaky.received] == ["b1", "a1", "a2"]
    assert all(row.status == OutboxStatus.PUBLISHED for row in rows(db))
    assert rows(db)[0].last_error is None


def test_event_fails_for_good_after_max_attempts(db):
    add_events(db, (1, "a"), (1, "b"))
    dispatcher = OutboxDispatcher(SessionLocal, max_attempts=2)
    dispatcher.subscribe(Recorder(fail_times=2))

    assert dispatcher.dispatch_pending() == 0  # a fails, b waits behind it
    # a fails again and is given up; b is no longer held back and goes out in the same run.
    assert dispatcher.dispatch_pending() == 1
    first, second = rows(db)
    assert (first.status, first.attempts, first.modified_by) == (OutboxStatus.FAILED, 2, "OUTBOX")
    assert second.status == OutboxStatus.PUBLISHED
    assert dispatcher.dispatch_pending() == 0
