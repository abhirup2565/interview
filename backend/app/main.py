import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.core.auth_middleware import AuthMiddleware
from app.core.config import settings
from app.core.database import Base, engine, ensure_database_exists
from app.core.exceptions import register_exception_handlers
from app.events import logging_observer, outbox_dispatcher, run_dispatch_loop
from app.routes import api_router

logging.basicConfig(level=logging.DEBUG if settings.DEBUG else logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        ensure_database_exists()
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables are ready")
    except Exception as exc:  # keep the API up even if MySQL is down
        logger.error("Could not connect to the database: %s", exc)

    # Deliver outbox events (e.g. approval requests) to observers in the background.
    # A notification-service forwarder will be subscribed here later.
    outbox_dispatcher.subscribe(logging_observer)  # no-op if already subscribed
    dispatch_task = None
    if settings.OUTBOX_DISPATCH_ENABLED:
        dispatch_task = asyncio.create_task(run_dispatch_loop(outbox_dispatcher, settings.OUTBOX_POLL_SECONDS))

    yield

    if dispatch_task is not None:
        dispatch_task.cancel()
        with suppress(asyncio.CancelledError):
            await dispatch_task
    engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(title=settings.APP_NAME, debug=settings.DEBUG, lifespan=lifespan)

    # Added first so CORS (added last) is the outermost layer and answers preflights.
    app.add_middleware(AuthMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.API_PREFIX)
    return app


app = create_app()
