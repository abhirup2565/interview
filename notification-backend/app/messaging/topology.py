"""The RabbitMQ "topology": the exchanges and queues, declared by code so every environment
gets the same setup. Declaring is idempotent: declaring what already exists does nothing.

    publisher ──▶ exchange hr.events (topic) ──routing key = event type──▶ queue <service>.events
                                                                             │ a message that
                                                                             │ fails N times
                                                                             ▼
                  exchange hr.events.dlx (direct) ──key <service>.events──▶ queue <service>.events.dead

- **Exchange**: where messages are sent. It doesn't store anything; it routes copies to the
  queues bound to it. A *topic* exchange routes by the routing key, here the event type
  ("resume.received"); a binding may use wildcards ("application.*").
- **Queue**: stores messages until a consumer acknowledges them. Each service has its own,
  so every service gets its own copy of each event it subscribed to.
- **Quorum queue**: a replicated, durable queue type that also counts failed deliveries.
  After `x-delivery-limit` failures the message is moved to the dead-letter exchange instead
  of being retried forever.
- **Dead-letter queue**: where poison messages wait for a person to look at them.
"""

DEAD_LETTER_EXCHANGE_SUFFIX = ".dlx"
DEAD_QUEUE_SUFFIX = ".dead"


def declare_exchange(channel, exchange: str) -> None:
    channel.exchange_declare(exchange=exchange, exchange_type="topic", durable=True)


def declare_queue(channel, exchange: str, queue: str, routing_keys: list[str], delivery_limit: int) -> None:
    """The service's queue, bound to the event types it handles, with its dead-letter queue."""
    dead_exchange = exchange + DEAD_LETTER_EXCHANGE_SUFFIX
    dead_queue = queue + DEAD_QUEUE_SUFFIX
    declare_exchange(channel, exchange)
    channel.exchange_declare(exchange=dead_exchange, exchange_type="direct", durable=True)

    channel.queue_declare(queue=dead_queue, durable=True, arguments={"x-queue-type": "quorum"})
    channel.queue_bind(queue=dead_queue, exchange=dead_exchange, routing_key=queue)

    channel.queue_declare(
        queue=queue,
        durable=True,
        arguments={
            "x-queue-type": "quorum",
            "x-delivery-limit": delivery_limit,
            "x-dead-letter-exchange": dead_exchange,
            "x-dead-letter-routing-key": queue,  # so it lands in *this* service's dead queue
        },
    )
    for key in routing_keys:
        channel.queue_bind(queue=queue, exchange=exchange, routing_key=key)
