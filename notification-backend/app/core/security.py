"""Checks access tokens issued by the Recruitment service.

This service never creates tokens. It accepts a token when its signature (made with the
shared SECRET_KEY), type and expiry are valid. Unlike Recruitment, it can't see the sessions
table, so a signed-out session's token stays usable until it expires (15 minutes). The API
gateway step adds a shared revocation list.
"""

from typing import Any

import jwt

from app.core.config import settings


def decode_access_token(token: str) -> dict[str, Any] | None:
    """The claims of a valid, unexpired access token, else None."""
    try:
        claims = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "iat", "sub", "sid", "jti", "type"]},
        )
    except jwt.PyJWTError:
        return None
    if claims.get("type") != "access":
        return None
    for key in ("sub", "sid"):
        if not isinstance(claims.get(key), str) or not claims[key]:
            return None
    return claims
