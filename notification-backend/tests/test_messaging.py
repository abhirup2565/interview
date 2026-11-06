"""RabbitMQ messaging without RabbitMQ: fake channels, and Consumer.process() called directly."""

import json

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import select

from app.core import telemetry
from app.core.database import SessionLocal
from app.events.contracts import EventEnvelope
from app.messaging import Consumer, RabbitMqPublisher
from app.messaging import publisher as publisher_module
from app.messaging.topology import declare_queue
from app.models.events import ProcessedEvent


@pytest.fixture
def spans(monkeypatch):
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(telemetry, "tracer", provider.get_tracer("test"))
    return provider.get_tracer("test"), exporter


def message(event_type="resume.received", event_id="11111111-1111-1111-1111-111111111111"):
    return EventEnvelope(event_id=event_id, event_type=event_type, payload={"job_code": "JOB-1"}).model_dump_json().encode()


# ---------- Consumer ----------

def test_a_message_is_handled_once(db):
    seen = []
    consumer = Consumer(SessionLocal, {"resume.received": lambda session, envelope: seen.append(envelope.payload)})

    assert consumer.process(message()) == "processed"
    assert consumer.process(message()) == "duplicate"  # delivered again: skipped
    assert seen == [{"job_code": "JOB-1"}]
    assert db.scalar(select(ProcessedEvent.event_type)) == "resume.received"


def test_events_without_a_handler_are_ignored(db):
    consumer = Consumer(SessionLocal, {})
    assert consumer.process(message("job.status_changed")) == "ignored"
    assert db.scalar(select(ProcessedEvent)) is None


def test_a_failed_handler_saves_nothing_so_the_retry_runs_again(db):
    calls = []

    def flaky(session, envelope):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("database hiccup")

    consumer = Consumer(SessionLocal, {"resume.received": flaky})
    with pytest.raises(RuntimeError):
        consumer.process(message())
    assert db.scalar(select(ProcessedEvent)) is None   # rolled back with the handler's work
    assert consumer.process(message()) == "processed"  # the redelivery succeeds
    assert len(calls) == 2


def test_the_consumer_continues_the_senders_trace(db, spans):
    tracer, exporter = spans
    headers = {}
    with tracer.start_as_current_span("publish resume.received") as sender:
        from opentelemetry import propagate

        propagate.inject(headers)
    Consumer(SessionLocal, {"resume.received": lambda s, e: None}).process(message(), headers)

    [consume] = [s for s in exporter.get_finished_spans() if s.name == "consume resume.received"]
    assert consume.context.trace_id == sender.get_span_context().trace_id
    assert consume.parent.span_id == sender.get_span_context().span_id


def test_rejected_messages_are_retried_by_rabbitmq():
    class Channel:
        def __init__(self):
            self.acks, self.nacks = [], []

        def basic_ack(self, delivery_tag):
            self.acks.append(delivery_tag)

        def basic_nack(self, delivery_tag, requeue):
            self.nacks.append((delivery_tag, requeue))

    class Method:
        delivery_tag = 7

    class Properties:
        headers = {}
        message_id = "m"

    def boom(session, envelope):
        raise RuntimeError("boom")

    channel = Channel()
    Consumer(SessionLocal, {"resume.received": boom})._on_message(channel, Method, Properties, message())
    assert channel.nacks == [(7, True)] and channel.acks == []  # back on the queue; counted by RabbitMQ


# ---------- Publisher ----------

class FakeChannel:
    def __init__(self, fail=False):
        self.fail = fail
        self.published = []
        self.is_closed = False

    def exchange_declare(self, **kwargs):
        pass

    def confirm_delivery(self):
        pass

    def basic_publish(self, **kwargs):
        if self.fail:
            raise RuntimeError("connection reset")
        self.published.append(kwargs)


class FakeConnection:
    channels = []

    def __init__(self, params):
        self.is_open = True

    def channel(self):
        return FakeConnection.channels.pop(0)

    def close(self):
        self.is_open = False


def test_events_are_published_with_their_type_id_and_trace(monkeypatch, spans):
    channel = FakeChannel()
    FakeConnection.channels = [channel]
    monkeypatch.setattr(publisher_module.pika, "BlockingConnection", FakeConnection)
    envelope = EventEnvelope(event_type="application.received", payload={"id": 1})

    RabbitMqPublisher("amqp://x", "hr.events").handle(envelope)

    [sent] = channel.published
    assert (sent["exchange"], sent["routing_key"]) == ("hr.events", "application.received")
    assert sent["properties"].message_id == envelope.event_id
    assert sent["properties"].delivery_mode == 2  # persistent
    assert sent["properties"].headers["traceparent"].startswith("00-")
    assert json.loads(sent["body"])["payload"] == {"id": 1}


def test_a_connection_closed_while_idle_is_reopened_at_once(monkeypatch):
    class StaleChannel(FakeChannel):
        def basic_publish(self, **kwargs):
            raise publisher_module.pika.exceptions.StreamLostError("Connection reset by peer")

    stale, fresh = StaleChannel(), FakeChannel()
    FakeConnection.channels = [stale, fresh]
    monkeypatch.setattr(publisher_module.pika, "BlockingConnection", FakeConnection)

    RabbitMqPublisher("amqp://x", "hr.events").handle(EventEnvelope(event_type="resume.received", payload={}))
    assert len(fresh.published) == 1  # sent in the same call: no outbox retry, no reordering


def test_a_failed_publish_raises_and_reconnects_next_time(monkeypatch):
    broken, healthy = FakeChannel(fail=True), FakeChannel()
    FakeConnection.channels = [broken, healthy]
    monkeypatch.setattr(publisher_module.pika, "BlockingConnection", FakeConnection)
    publisher = RabbitMqPublisher("amqp://x", "hr.events")
    envelope = EventEnvelope(event_type="application.received", payload={})

    with pytest.raises(RuntimeError):
        publisher.handle(envelope)  # the outbox keeps the event and retries
    publisher.handle(envelope)
    assert len(healthy.published) == 1


# ---------- Topology ----------

def test_queue_has_a_dead_letter_queue():
    class Recorder:
        def __init__(self):
            self.calls = []

        def __getattr__(self, name):
            return lambda **kwargs: self.calls.append((name, kwargs))

    channel = Recorder()
    declare_queue(channel, "hr.events", "recruitment.events", ["resume.received"], delivery_limit=5)

    queues = {k["queue"]: k.get("arguments") for name, k in channel.calls if name == "queue_declare"}
    assert queues["recruitment.events"]["x-delivery-limit"] == 5
    assert queues["recruitment.events"]["x-dead-letter-exchange"] == "hr.events.dlx"
    assert "recruitment.events.dead" in queues
    binds = [(k["queue"], k["exchange"], k["routing_key"]) for name, k in channel.calls if name == "queue_bind"]
    assert ("recruitment.events", "hr.events", "resume.received") in binds
    assert ("recruitment.events.dead", "hr.events.dlx", "recruitment.events") in binds
