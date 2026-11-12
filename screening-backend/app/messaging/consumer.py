"""Consumes this service's queue and runs a handler per event type (in the worker process).

For each message:

    1. continue the sender's trace (traceparent header) in a "consume <event type>" span
    2. in ONE database transaction:
         insert the event id into processed_events   ← already there? a repeat: skip it
         run the handler (e.g. create the candidate)
       commit
    3. acknowledge (ack): RabbitMQ deletes the message
       – or, if anything failed: reject (nack) with requeue; the quorum queue counts the
         failure, and after MESSAGING_DELIVERY_LIMIT failures moves it to the dead-letter queue.

The ack comes *after* the commit: if the worker dies between the two, the message is
delivered again and the inbox table turns it into a no-op. That is "at least once" delivery
made safe by "idempotent" handling.
"""

import json
import logging
import time
from collections.abc import Callable

from opentelemetry import propagate
from opentelemetry.trace import SpanKind, Status, StatusCode
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import telemetry
from app.core.metrics import MESSAGES_CONSUMED
from app.events.contracts import EventEnvelope
from app.messaging.topology import declare_queue
from app.models.events import ProcessedEvent

logger = logging.getLogger(__name__)

Handler = Callable[[Session, EventEnvelope], None]


class Consumer:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        handlers: dict[str, Handler],
        url: str = "",
        exchange: str = "",
        queue: str = "",
        delivery_limit: int = 5,
    ):
        self.session_factory = session_factory
        self.handlers = handlers
        self.url = url
        self.exchange = exchange
        self.queue = queue
        self.delivery_limit = delivery_limit
        self._channel = None

    # ---------- One message (no RabbitMQ needed: tests call this directly) ----------

    def process(self, body: bytes, headers: dict | None = None) -> str:
        """Handle one message body. Returns "processed", "duplicate" or "ignored"; raises on failure."""
        envelope = EventEnvelope.model_validate(json.loads(body))
        parent = propagate.extract(headers or {})
        with telemetry.tracer.start_as_current_span(
            f"consume {envelope.event_type}",
            context=parent,
            kind=SpanKind.CONSUMER,
            attributes={"messaging.system": "rabbitmq", "messaging.destination.name": self.queue,
                        "messaging.message.id": envelope.event_id},
        ) as span:
            handler = self.handlers.get(envelope.event_type)
            if handler is None:
                return self._count(envelope, "ignored")
            db = self.session_factory()
            try:
                db.add(ProcessedEvent(event_id=envelope.event_id, event_type=envelope.event_type))
                try:
                    db.flush()
                except IntegrityError:
                    db.rollback()
                    logger.info("Skipping %s %s: already processed", envelope.event_type, envelope.event_id)
                    return self._count(envelope, "duplicate")
                handler(db, envelope)
                db.commit()
            except Exception as error:
                db.rollback()
                span.set_status(Status(StatusCode.ERROR, type(error).__name__))
                self._count(envelope, "failed")
                raise
            finally:
                db.close()
            return self._count(envelope, "processed")

    @staticmethod
    def _count(envelope: EventEnvelope, outcome: str) -> str:
        MESSAGES_CONSUMED.labels(envelope.event_type, outcome).inc()
        return outcome

    # ---------- The RabbitMQ loop ----------

    def _on_message(self, channel, method, properties, body) -> None:
        try:
            outcome = self.process(body, properties.headers)
        except Exception:
            logger.exception("Handling a message from %s failed; it will be retried or dead-lettered", self.queue)
            channel.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
            return
        logger.debug("Message %s: %s", properties.message_id, outcome)
        channel.basic_ack(delivery_tag=method.delivery_tag)

    def run_forever(self) -> None:
        """Connect, declare the queue, consume. Reconnects (with a growing pause) if RabbitMQ goes away."""
        import pika  # imported here so tests of process() don't need it

        pause = 1
        while True:
            try:
                connection = pika.BlockingConnection(pika.URLParameters(self.url))
                self._channel = connection.channel()
                declare_queue(self._channel, self.exchange, self.queue, sorted(self.handlers), self.delivery_limit)
                self._channel.basic_qos(prefetch_count=10)  # at most 10 unacknowledged messages at once
                self._channel.basic_consume(queue=self.queue, on_message_callback=self._on_message)
                logger.info("Consuming %s for %s", self.queue, ", ".join(sorted(self.handlers)) or "no event types yet")
                pause = 1
                self._channel.start_consuming()
            except KeyboardInterrupt:
                break
            except pika.exceptions.AMQPError as error:
                logger.warning("RabbitMQ connection lost (%s); reconnecting in %s s", type(error).__name__, pause)
                time.sleep(pause)
                pause = min(pause * 2, 30)

    def stop(self) -> None:
        if self._channel is not None and self._channel.is_open:
            self._channel.stop_consuming()
