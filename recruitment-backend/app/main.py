import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.core.auth_middleware import AuthMiddleware
from app.core.body_limit import BodySizeLimitMiddleware
from app.core.config import settings
from app.core.database import Base, engine, ensure_database_exists
from app.core.exceptions import register_exception_handlers
from app.core.logging_config import setup_logging
from app.core.metrics import METRICS_PATH, metrics_endpoint, register_collectors
from app.core.request_logging import REQUEST_ID_HEADER, RequestLogMiddleware
from app.core.signing_key import jwks, signing_key
from app.core.telemetry import instrument_app, setup_telemetry, shutdown_telemetry
from app.events import logging_observer, outbox_dispatcher, run_dispatch_loop
from app.messaging import RabbitMqPublisher
from app.routes import api_router
from app.routes.internal import call as internal_call
from app.routes.internal import screening as internal_screening
from app.services.job import job_approval_observer

setup_logging()  # first, so everything after this logs in the same format
setup_telemetry()  # then also send the logs to the OTel Collector (if OTEL_ENABLED)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # No signing key, no sign-in: stop here with the command that makes one, rather than
    # failing on the first sign-in.
    logger.info("Signing tokens with key %s", signing_key().kid)
    try:
        ensure_database_exists()
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables are ready")
    except Exception as exc:  # keep the API up even if MySQL is down
        logger.error("Could not connect to the database: %s", exc)

    # Deliver outbox events (e.g. approval requests) to observers in the background.
    outbox_dispatcher.subscribe(logging_observer)  # no-op if already subscribed
    # Moves a job to APPROVED (or back to DRAFT) when its approval request finishes.
    outbox_dispatcher.subscribe(job_approval_observer)
    # Publishes every event to RabbitMQ, for the other services.
    publisher = None
    if settings.MESSAGING_ENABLED:
        publisher = RabbitMqPublisher.from_settings(settings)
        outbox_dispatcher.subscribe(publisher)
    dispatch_task = None
    if settings.OUTBOX_DISPATCH_ENABLED:
        dispatch_task = asyncio.create_task(run_dispatch_loop(outbox_dispatcher, settings.OUTBOX_POLL_SECONDS))

    yield

    if dispatch_task is not None:
        dispatch_task.cancel()
        with suppress(asyncio.CancelledError):
            await dispatch_task
    if publisher is not None:
        outbox_dispatcher.unsubscribe(publisher)
        publisher.close()
    engine.dispose()
    shutdown_telemetry()  # send the last batch of logs


JWKS_PATH = "/.well-known/jwks.json"


async def jwks_endpoint(_: Request) -> JSONResponse:
    # Public keys aren't secret; caching lets clients skip asking again for 5 minutes.
    return JSONResponse(jwks(), headers={"Cache-Control": "public, max-age=300"})


def create_app() -> FastAPI:
    app = FastAPI(title=settings.APP_NAME, debug=settings.DEBUG, lifespan=lifespan)

    # Added first so CORS (added last) is the outermost layer and answers preflights.
    app.add_middleware(AuthMiddleware)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.MAX_REQUEST_BYTES)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],  # lets the browser read the request id
    )
    # Added last, so it's the outermost layer: it times and logs everything, CORS included.
    app.add_middleware(RequestLogMiddleware)

    register_exception_handlers(app)
    # Prometheus reads this; it's left out of the API docs and needs no token.
    register_collectors()
    app.add_route(METRICS_PATH, metrics_endpoint, methods=["GET"], include_in_schema=False)
    # The public key(s) other services check tokens with. At the root, where JWKS clients
    # look for it; a plain JWK Set, not wrapped in this API's standard response.
    app.add_route(JWKS_PATH, jwks_endpoint, methods=["GET"], include_in_schema=False)
    app.include_router(api_router, prefix=settings.API_PREFIX)
    # Service-to-service routes: service tokens only, never routed by the gateway.
    app.include_router(internal_screening.router)
    app.include_router(internal_call.router)
    instrument_app(app, engine)  # a span per request and per SQL query (if OTEL_ENABLED)
    return app


app = create_app()
