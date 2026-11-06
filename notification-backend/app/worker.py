"""The Notification worker: consumes notification.events from RabbitMQ.

    python -m app.worker

It runs next to the API (same code and image, its own container), so slow message handling
never holds up HTTP requests, and either can be restarted or scaled on its own. Its metrics
are served on WORKER_METRICS_PORT for Prometheus.
"""

import logging
import signal

from prometheus_client import start_http_server

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine, ensure_database_exists
from app.core.logging_config import setup_logging
from app.core.telemetry import instrument_engine, setup_telemetry, shutdown_telemetry
from app.messaging import Consumer
from app.messaging.handlers import HANDLERS

logger = logging.getLogger("app.worker")


def main() -> None:
    setup_logging()
    setup_telemetry()
    if settings.OTEL_ENABLED:
        instrument_engine(engine)  # a span per SQL query, inside the "consume" span
    ensure_database_exists()
    Base.metadata.create_all(bind=engine)  # e.g. processed_events, if the API hasn't run yet
    start_http_server(settings.WORKER_METRICS_PORT)

    consumer = Consumer(
        SessionLocal,
        HANDLERS,
        url=settings.RABBITMQ_URL,
        exchange=settings.EVENTS_EXCHANGE,
        queue=settings.MESSAGING_QUEUE,
        delivery_limit=settings.MESSAGING_DELIVERY_LIMIT,
    )

    def stop(signum, frame):  # docker stop sends SIGTERM
        logger.info("Stopping")
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    logger.info("Worker started (metrics on :%s)", settings.WORKER_METRICS_PORT)
    try:
        consumer.run_forever()
    finally:
        shutdown_telemetry()


if __name__ == "__main__":
    main()
