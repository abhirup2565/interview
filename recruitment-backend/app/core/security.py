"""JWT access and refresh tokens, signed with this service's private key (RS256).

Both tokens carry the session id (`sid`). The session row is what gets revoked
on sign-out, so a token is only accepted while its session is active.

Other services check access tokens with the public key from /.well-known/jwks.json
(app/core/signing_key.py); refresh tokens are only ever read here.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import jwt

from app.core.config import settings
from app.core.signing_key import ALGORITHM, signing_key

TokenType = Literal["access", "refresh"]


def _encode(claims: dict[str, Any]) -> str:
    key = signing_key()
    return jwt.encode(
        {**claims, "iss": settings.JWT_ISSUER},
        key.private_key,
        algorithm=ALGORITHM,
        headers={"kid": key.kid},  # which public key checks it
    )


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
            signing_key().public_key,
            algorithms=[ALGORITHM],  # only RS256: a token can't choose a weaker algorithm
            issuer=settings.JWT_ISSUER,
            options={"require": ["exp", "iat", "iss", "sub", "sid", "jti", "type"]},
        )
    except jwt.PyJWTError:
        return None
    if claims.get("type") != expected_type:
        return None
    for key in ("sub", "sid", "jti"):
        if not isinstance(claims.get(key), str) or not claims[key]:
            return None
    return claims
