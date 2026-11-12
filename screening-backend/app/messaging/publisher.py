"""Publishes outbox events to RabbitMQ: one more observer on the outbox dispatcher.

    request ──▶ outbox row (same transaction as the change)
                  └─ OutboxDispatcher (every 2 s) ──▶ RabbitMqPublisher.handle(envelope)
                                                       └─ basic_publish ──▶ hr.events

Why this is safe ("transactional outbox"):
- The event is saved with the change, so it can't be lost if RabbitMQ is down.
- *Publisher confirms*: basic_publish returns only after RabbitMQ has stored the message. If it
  raises, the dispatcher keeps the row PENDING and tries again later.
- So every event is published at least once; consumers ignore repeats (their inbox table).

Messages are *persistent* (delivery_mode=2: written to disk) and carry the event id as
message_id and the W3C `traceparent` header, so the consumer continues the same trace.
Events no service has subscribed to are simply dropped by the exchange (that's pub/sub).
"""

import logging
import threading

import pika
from opentelemetry import propagate
from opentelemetry.trace import SpanKind

from app.core import telemetry
from app.core.metrics import MESSAGES_PUBLISHED
from app.events.contracts import EventEnvelope
from app.messaging.topology import declare_exchange

logger = logging.getLogger(__name__)

# Errors meaning "the connection is gone" (as opposed to RabbitMQ refusing the message).
_CONNECTION_GONE = (pika.exceptions.AMQPConnectionError, pika.exceptions.ConnectionClosed,
                    pika.exceptions.ChannelClosed, ConnectionError)


class RabbitMqPublisher:
    def __init__(self, url: str, exchange: str):
        self.url = url
        self.exchange = exchange
        self._connection = None
        self._channel = None
        self._lock = threading.Lock()  # the dispatcher runs in worker threads; one publish at a time

    @classmethod
    def from_settings(cls, settings) -> "RabbitMqPublisher":
        return cls(settings.RABBITMQ_URL, settings.EVENTS_EXCHANGE)

    def handle(self, envelope: EventEnvelope) -> None:
        with self._lock, telemetry.tracer.start_as_current_span(
            f"publish {envelope.event_type}",
            kind=SpanKind.PRODUCER,
            attributes={"messaging.system": "rabbitmq", "messaging.destination.name": self.exchange,
                        "messaging.message.id": envelope.event_id},
        ):
            headers: dict[str, str] = {}
            propagate.inject(headers)  # traceparent of this span
            try:
                self._publish(envelope, headers)
            except _CONNECTION_GONE:
                # The kept-open connection was closed while idle (RabbitMQ drops connections whose
                # heartbeats stop; a BlockingConnection only sends them while it's in use). The
                # message never reached RabbitMQ, so reconnecting and sending it again is safe.
                self.close()
                logger.info("RabbitMQ connection was closed while idle; reconnecting")
                try:
                    self._publish(envelope, headers)
                except Exception:
                    self.close()
                    raise
            except Exception:
                self.close()  # start with a fresh connection next time
                raise
            MESSAGES_PUBLISHED.labels(envelope.event_type).inc()

    def _publish(self, envelope: EventEnvelope, headers: dict[str, str]) -> None:
        self._open_channel().basic_publish(
            exchange=self.exchange,
            routing_key=envelope.event_type,
            body=envelope.model_dump_json().encode(),
            properties=pika.BasicProperties(
                content_type="application/json",
                delivery_mode=pika.DeliveryMode.Persistent,
                message_id=envelope.event_id,
                type=envelope.event_type,
                headers=headers,
            ),
        )

    def _open_channel(self):
        if self._channel is None or self._channel.is_closed:
            self._connection = pika.BlockingConnection(pika.URLParameters(self.url))
            self._channel = self._connection.channel()
            declare_exchange(self._channel, self.exchange)
            self._channel.confirm_delivery()  # basic_publish now waits for RabbitMQ's "stored"
            logger.info("Connected to RabbitMQ, publishing to %s", self.exchange)
        return self._channel

    def close(self) -> None:
        try:
            if self._connection is not None and self._connection.is_open:
                self._connection.close()
        except Exception:  # closing a broken connection may itself fail
            pass
        self._connection = None
        self._channel = None
