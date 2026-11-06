"""The Notification service's API.

Today: health, metrics and the event plumbing (outbox → RabbitMQ). Step 3 adds reading
application mails; later, sending emails to candidates.
"""

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.core.auth_middleware import AuthMiddleware
from app.core.body_limit import BodySizeLimitMiddleware
from app.core.config import settings
from app.core.database import Base, engine, ensure_database_exists
from app.core.exceptions import register_exception_handlers
from app.core.logging_config import setup_logging
from app.core.metrics import METRICS_PATH, metrics_endpoint, register_collectors
from app.core.request_logging import REQUEST_ID_HEADER, RequestLogMiddleware
from app.core.telemetry import instrument_app, setup_telemetry, shutdown_telemetry
from app.core.database import SessionLocal
from app.documents import LocalDocumentStorage
from app.intake.mailbox import ImapMailbox
from app.intake.poller import run_intake_loop
from app.events import logging_observer, outbox_dispatcher, run_dispatch_loop
from app.messaging import RabbitMqPublisher
from app.routes import api_router

setup_logging()
setup_telemetry()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        ensure_database_exists()
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables are ready")
    except Exception as exc:  # keep the API up even if MySQL is down
        logger.error("Could not connect to the database: %s", exc)

    outbox_dispatcher.subscribe(logging_observer)
    publisher = None
    if settings.MESSAGING_ENABLED:
        publisher = RabbitMqPublisher.from_settings(settings)
        outbox_dispatcher.subscribe(publisher)
    tasks = []
    if settings.OUTBOX_DISPATCH_ENABLED:
        tasks.append(asyncio.create_task(run_dispatch_loop(outbox_dispatcher, settings.OUTBOX_POLL_SECONDS)))
    # Read application mails every MAIL_POLL_SECONDS (only when an account is configured).
    if settings.MAIL_INTAKE_ENABLED and settings.MAIL_USERNAME and settings.MAIL_APP_PASSWORD:
        tasks.append(asyncio.create_task(run_intake_loop(
            lambda: ImapMailbox.from_settings(settings),
            SessionLocal,
            LocalDocumentStorage(settings.DOCUMENT_ROOT),
            settings.CV_MAX_BYTES,
            settings.MAIL_POLL_SECONDS,
        )))
        logger.info("Reading application mails for %s every %ss", settings.MAIL_USERNAME, settings.MAIL_POLL_SECONDS)
    else:
        logger.info("Mail intake is off (set MAIL_INTAKE_ENABLED, MAIL_USERNAME and MAIL_APP_PASSWORD)")

    yield

    for task in tasks:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    if publisher is not None:
        outbox_dispatcher.unsubscribe(publisher)
        publisher.close()
    engine.dispose()
    shutdown_telemetry()


def create_app() -> FastAPI:
    app = FastAPI(title=settings.APP_NAME, debug=settings.DEBUG, lifespan=lifespan)
    app.add_middleware(AuthMiddleware)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.MAX_REQUEST_BYTES)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )
    app.add_middleware(RequestLogMiddleware)  # outermost: times and logs everything
    register_exception_handlers(app)
    register_collectors()
    app.add_route(METRICS_PATH, metrics_endpoint, methods=["GET"], include_in_schema=False)
    app.include_router(api_router, prefix=settings.API_PREFIX)
    instrument_app(app, engine)
    return app


app = create_app()
