"""The Screening worker. Two things, side by side:

    main thread      consumes screening.events from RabbitMQ (application.received → a PENDING
                     screening; call.completed → a PENDING call analysis)
    screener thread  screens the PENDING ones: Recruitment's input, the CV, Gemini, the score
    analyser thread  analyses the PENDING calls: the transcript, Recruitment's input, Gemini, the score

    python -m app.worker

It runs next to the API (same code and image, its own container), so slow CV reading never
holds up HTTP requests, and either can be restarted or scaled on its own. Its metrics are served
on WORKER_METRICS_PORT for Prometheus.

Without GEMINI_API_KEY the screener doesn't start: new applications are still queued, and wait
as PENDING until a key is set and the worker restarted.
"""

import logging
import signal
import threading

from prometheus_client import start_http_server

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine, ensure_database_exists
from app.core.logging_config import setup_logging
from app.core.telemetry import instrument_engine, setup_telemetry, shutdown_telemetry
from app.call_analysis.analyser import CallAnalyser
from app.call_analysis.reader import GeminiTranscriptReader
from app.clients.comms import CommsClient
from app.clients.recruitment import RecruitmentClient
from app.documents import LocalDocumentStorage
from app.messaging import Consumer
from app.messaging.handlers import HANDLERS
from app.screening.reader import CvReaderError, GeminiCvReader
from app.screening.screener import Screener

logger = logging.getLogger("app.worker")


def start_screener(stop: threading.Event) -> threading.Thread | None:
    try:
        reader = GeminiCvReader.from_settings(settings)
    except CvReaderError as exc:
        logger.warning("Screener not started: %s. Screenings wait as PENDING.", exc)
        return None
    screener = Screener(
        SessionLocal, RecruitmentClient.from_settings(), LocalDocumentStorage(settings.DOCUMENT_ROOT), reader,
        retry_seconds=settings.SCREENING_RETRY_SECONDS, max_chars=settings.CV_MAX_CHARS,
    )
    thread = threading.Thread(target=screener.run_forever, args=(stop, settings.SCREENER_POLL_SECONDS),
                              name="screener", daemon=True)
    thread.start()
    return thread


def start_call_analyser(stop: threading.Event) -> threading.Thread | None:
    try:
        reader = GeminiTranscriptReader.from_settings(settings)
    except CvReaderError as exc:
        logger.warning("Call analyser not started: %s. Call analyses wait as PENDING.", exc)
        return None
    analyser = CallAnalyser(SessionLocal, RecruitmentClient.from_settings(), CommsClient.from_settings(), reader,
                            retry_seconds=settings.SCREENING_RETRY_SECONDS, max_chars=settings.TRANSCRIPT_MAX_CHARS)
    thread = threading.Thread(target=analyser.run_forever, args=(stop, settings.CALL_ANALYSER_POLL_SECONDS),
                              name="call-analyser", daemon=True)
    thread.start()
    return thread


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
    stopping = threading.Event()
    threads = [t for t in (start_screener(stopping), start_call_analyser(stopping)) if t is not None]
    try:
        consumer.run_forever()
    finally:
        stopping.set()  # each finishes the CV or call it's on, then stops
        for thread in threads:
            thread.join(timeout=30)
        shutdown_telemetry()


if __name__ == "__main__":
    main()
