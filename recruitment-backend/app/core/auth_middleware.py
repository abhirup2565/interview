"""Requires a valid token on every request except PUBLIC_PATHS.

Two kinds of caller, kept strictly apart:

- **People** (the frontend), on every route except /internal: an employee access token.
  1. reads `Authorization: Bearer <token>` and decodes it as an access token,
  2. checks the token's session is still active (not signed out / expired)
     and its user is active,
  3. stores the token's `sub` (employee_id) and `sid` in context vars
     (app/core/context.py) for the rest of the request.
- **Other services** (Screening), on /internal routes only: a service token signed with the
  calling service's own key (app/core/service_tokens.py). The caller is recorded as
  "service:<name>". Employee tokens are refused there, and service tokens everywhere else
  (they aren't signed with this service's key, so decode_token refuses them).

The gateway has no route to /internal, so only containers on the Docker network reach it at all.

Errors are returned in the standard response shape. Exception handlers do
not run for middleware, so the response is built here.
"""

import logging

from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import settings
from app.core.context import request_context
from app.core.database import SessionLocal
from app.core.response import build_response
from app.core.security import decode_token
from app.core.service_tokens import SERVICE_ACTOR_PREFIX, verify_service_token

logger = logging.getLogger(__name__)

INTERNAL_PREFIX = "/internal/"  # service-to-service routes (app/routes/internal)

# APIs that work without a bearer token. Add a path here to make it public.
PUBLIC_PATHS: frozenset[str] = frozenset(
    {
        f"{settings.API_PREFIX}/auth/signin",
        f"{settings.API_PREFIX}/auth/refresh",
        f"{settings.API_PREFIX}/health",
        "/docs",
        "/docs/oauth2-redirect",
        "/redoc",
        "/openapi.json",
        "/metrics",  # read by Prometheus; never routed by the API gateway
        "/.well-known/jwks.json",  # the public key the other services check tokens with
    }
)


def is_public_path(path: str) -> bool:
    return path in PUBLIC_PATHS or path.rstrip("/") in PUBLIC_PATHS


def _bearer_token(scope: Scope) -> str | None:
    for name, value in scope.get("headers", []):
        if name == b"authorization":
            scheme, _, token = value.decode("latin-1").partition(" ")
            if scheme.lower() == "bearer" and token.strip():
                return token.strip()
            return None
    return None


def _session_is_valid(session_id: str, employee_id: str) -> bool:
    # Imported here to keep app.core free of service imports at load time.
    from app.services.auth.session_service import SessionService

    with SessionLocal() as db:
        return SessionService(db).is_valid(session_id, employee_id)


class AuthMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] == "OPTIONS" or is_public_path(scope["path"]):
            await self.app(scope, receive, send)
            return

        token = _bearer_token(scope)
        if token is None:
            await self._reject(scope, receive, send, "Not authenticated")
            return

        if scope["path"].startswith(INTERNAL_PREFIX):
            service = await verify_service_token(token)
            if service is None:
                await self._reject(scope, receive, send, "Invalid or expired service token")
                return
            with request_context(SERVICE_ACTOR_PREFIX + service["sub"]):
                await self.app(scope, receive, send)
            return

        claims = decode_token(token, "access")
        if claims is None:
            await self._reject(scope, receive, send, "Invalid or expired token")
            return

        try:
            valid = await run_in_threadpool(_session_is_valid, claims["sid"], claims["sub"])
        except SQLAlchemyError:
            logger.exception("Session check failed")
            response = build_response(status_code=500, message="Database error")
            await response(scope, receive, send)
            return
        if not valid:
            await self._reject(scope, receive, send, "Session expired or signed out")
            return

        with request_context(claims["sub"], claims["sid"]):
            await self.app(scope, receive, send)

    @staticmethod
    async def _reject(scope: Scope, receive: Receive, send: Send, message: str) -> None:
        response = build_response(status_code=401, message=message)
        response.headers["WWW-Authenticate"] = "Bearer"
        await response(scope, receive, send)
