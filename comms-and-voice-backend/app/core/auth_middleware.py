"""Who may call what.

- **People (HR)**: an access token issued by the Recruitment service, on every route except the
  public ones and /internal. Their permissions on this service's resources (COMMS) travel in the
  token's "perms"; routes check them with require_permission().
- **Candidates**: no account. The call link's token *is* the key, so /api/v1/call/... is public
  here and each route checks the token itself (single use, expiring). WebSockets (the call's
  audio) don't pass through this middleware: their route checks the link's token too.
- **Other services (Screening)**: /internal/... only, with a service token signed by the calling
  service (app/core/service_tokens.py). People's tokens are refused there, and service tokens
  everywhere else.
"""

import logging

from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import settings
from app.core.context import request_context
from app.core.response import build_response
from app.core.security import decode_access_token
from app.core.service_tokens import SERVICE_ACTOR_PREFIX, verify_service_token

logger = logging.getLogger(__name__)

PUBLIC_PATHS: frozenset[str] = frozenset(
    {
        f"{settings.API_PREFIX}/health",
        "/docs",
        "/docs/oauth2-redirect",
        "/redoc",
        "/openapi.json",
        "/metrics",  # read by Prometheus; never routed by the API gateway
        "/.well-known/jwks.json",  # our public key, for Recruitment to check our service tokens
    }
)
# The candidate's call link: /api/v1/call/<token> (its routes check the token).
PUBLIC_PREFIXES: tuple[str, ...] = (f"{settings.API_PREFIX}/call/",)
INTERNAL_PREFIX = "/internal/"


def is_public_path(path: str) -> bool:
    return path in PUBLIC_PATHS or path.rstrip("/") in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)


def _bearer_token(scope: Scope) -> str | None:
    for name, value in scope.get("headers", []):
        if name == b"authorization":
            scheme, _, token = value.decode("latin-1").partition(" ")
            if scheme.lower() == "bearer" and token.strip():
                return token.strip()
            return None
    return None


async def _reject(scope: Scope, receive: Receive, send: Send, message: str) -> None:
    response = build_response(status_code=401, message=message)
    response.headers["WWW-Authenticate"] = "Bearer"
    await response(scope, receive, send)


class AuthMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] == "OPTIONS" or is_public_path(scope["path"]):
            await self.app(scope, receive, send)
            return
        token = _bearer_token(scope)

        if scope["path"].startswith(INTERNAL_PREFIX):
            service = await verify_service_token(token) if token else None
            if service is None:
                await _reject(scope, receive, send, "Invalid or expired service token")
                return
            with request_context(SERVICE_ACTOR_PREFIX + service["sub"]):
                await self.app(scope, receive, send)
            return

        claims = await decode_access_token(token) if token else None
        if claims is None:
            await _reject(scope, receive, send, "Not authenticated" if token is None else "Invalid or expired token")
            return
        scope.setdefault("state", {})["permissions"] = frozenset(claims.get("perms") or ())
        with request_context(claims["sub"], claims["sid"]):
            await self.app(scope, receive, send)
