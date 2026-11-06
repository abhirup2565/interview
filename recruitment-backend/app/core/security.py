"""JWT access and refresh tokens.

Both tokens carry the session id (`sid`). The session row is what gets revoked
on sign-out, so a token is only accepted while its session is active.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import jwt

from app.core.config import settings

TokenType = Literal["access", "refresh"]


def _encode(claims: dict[str, Any]) -> str:
    return jwt.encode(claims, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_access_token(employee_id: str, session_id: str, permissions: list[str] | None = None) -> str:
    """`permissions`: the user's permissions on other services' resources, e.g.
    ["INBOUND_EMAIL:READ"] (see TOKEN_RESOURCES in app/core/rbac.py). Those services check them
    in the token, since they can't read this database."""
    now = datetime.now(timezone.utc)
    claims = {
        "sub": employee_id,
        "sid": session_id,
        "jti": uuid.uuid4().hex,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    if permissions:
        claims["perms"] = sorted(permissions)
    return _encode(claims)


def create_refresh_token(employee_id: str, session_id: str, jti: str, expires_at: datetime) -> str:
    """`expires_at` is the session's expiry (naive UTC), so rotating the
    refresh token never extends the session."""
    return _encode(
        {
            "sub": employee_id,
            "sid": session_id,
            "jti": jti,
            "type": "refresh",
            "iat": datetime.now(timezone.utc),
            "exp": expires_at.replace(tzinfo=timezone.utc),
        }
    )


def decode_token(token: str, expected_type: TokenType) -> dict[str, Any] | None:
    """Return the claims of a valid, unexpired token of the expected type, else None."""
    try:
        claims = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "iat", "sub", "sid", "jti", "type"]},
        )
    except jwt.PyJWTError:
        return None
    if claims.get("type") != expected_type:
        return None
    for key in ("sub", "sid", "jti"):
        if not isinstance(claims.get(key), str) or not claims[key]:
            return None
    return claims
