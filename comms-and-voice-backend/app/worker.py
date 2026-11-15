"""The comms_and_voice worker. Two things, side by side:

    main thread    consumes comms_and_voice.events from RabbitMQ (Notification: emailed / failed)
    expiry thread  every INVITATION_EXPIRY_POLL_SECONDS, open invitations past their expiry → EXPIRED

    python -m app.worker

The calls themselves run in the API (a call is a WebSocket held by the API process).
"""

import logging
import signal
import threading

from prometheus_client import start_http_server

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.calls.invitations import expire_due_invitations
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine, ensure_database_exists
from app.core.logging_config import setup_logging
from app.core.telemetry import instrument_engine, setup_telemetry, shutdown_telemetry
from app.messaging import Consumer
from app.messaging.handlers import HANDLERS

logger = logging.getLogger("app.worker")


def run_expiry(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            expire_due_invitations(SessionLocal)
        except Exception:
            logger.exception("Expiring invitations failed")
        stop.wait(settings.INVITATION_EXPIRY_POLL_SECONDS)


def main() -> None:
    setup_logging()
    setup_telemetry()
    if settings.OTEL_ENABLED:
        instrument_engine(engine)
    ensure_database_exists()
    Base.metadata.create_all(bind=engine)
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
    stopping = threading.Event()
    expiry = threading.Thread(target=run_expiry, args=(stopping,), name="invitation-expiry", daemon=True)
    expiry.start()
    try:
        consumer.run_forever()
    finally:
        stopping.set()
        expiry.join(timeout=10)
        shutdown_telemetry()


if __name__ == "__main__":
    main()
