"""The Screening service's API.

Today (step 3): health, metrics, the event plumbing (outbox → RabbitMQ) and the public key
Recruitment checks our service tokens with. Step 4 adds the screening itself (in the worker),
step 5 the screening results API for HR.
"""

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

setup_logging()
setup_telemetry()
logger = logging.getLogger(__name__)

JWKS_PATH = "/.well-known/jwks.json"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # No signing key, no service tokens: stop here with the command that makes one, rather
    # than failing on the first call to Recruitment.
    logger.info("Signing service tokens with key %s", signing_key().kid)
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
    shutdown_telemetry()


async def jwks_endpoint(_: Request) -> JSONResponse:
    # Public keys aren't secret; caching lets Recruitment skip asking again for 5 minutes.
    return JSONResponse(jwks(), headers={"Cache-Control": "public, max-age=300"})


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
    # Our public key(s), for Recruitment to check our service tokens. At the root, where JWKS
    # clients look; a plain JWK Set, not wrapped in the standard response.
    app.add_route(JWKS_PATH, jwks_endpoint, methods=["GET"], include_in_schema=False)
    app.include_router(api_router, prefix=settings.API_PREFIX)
    instrument_app(app, engine)
    return app


app = create_app()
