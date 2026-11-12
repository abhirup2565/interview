"""Requires a valid access token (issued by the Recruitment service) on every request except
PUBLIC_PATHS, and stores who is calling for the rest of the request (logs, audit fields)."""

import logging

from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import settings
from app.core.context import request_context
from app.core.response import build_response
from app.core.security import decode_access_token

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


class AuthMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] == "OPTIONS" or is_public_path(scope["path"]):
            await self.app(scope, receive, send)
            return
        token = _bearer_token(scope)
        claims = await decode_access_token(token) if token else None
        if claims is None:
            response = build_response(status_code=401, message="Not authenticated" if token is None else "Invalid or expired token")
            response.headers["WWW-Authenticate"] = "Bearer"
            await response(scope, receive, send)
            return
        # The user's permissions on this service's resources travel in the token ("perms"),
        # managed on Recruitment's role screens. Routes check them with require_permission().
        scope.setdefault("state", {})["permissions"] = frozenset(claims.get("perms") or ())
        with request_context(claims["sub"], claims["sid"]):
            await self.app(scope, receive, send)
