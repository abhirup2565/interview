"""Checks access tokens issued by the Recruitment service.

This service never creates tokens and holds no secret. Recruitment signs tokens with its private
key (RS256) and publishes the matching public key(s) as a JWK Set at
AUTH_JWKS_URL (http://backend:8000/.well-known/jwks.json in Docker). A token is accepted when:

- its header's `kid` names a key from that set, and the signature checks out with it;
- it's RS256 (nothing else is accepted, so a token can't pick a weaker algorithm),
  from the expected issuer, of type "access", and not expired.

The key set is cached (RemoteKeySet below) and fetched again:
- when it's older than AUTH_JWKS_CACHE_SECONDS, or
- when a token names a kid we don't know (Recruitment may have a new key),
but at most once every AUTH_JWKS_MIN_REFRESH_SECONDS, so made-up kids can't make us hammer
Recruitment. If Recruitment can't be reached, the keys we already have stay in use.

Unlike Recruitment, this service can't see the sessions table, so a signed-out session's token
stays usable here until it expires (15 minutes).
"""

import asyncio
import json
import logging
import threading
import time
import urllib.request
from collections.abc import Callable
from typing import Any

import jwt

from app.core.config import settings
from app.core.metrics import JWKS_FETCHES

logger = logging.getLogger(__name__)

ALGORITHM = "RS256"


def _fetch_url(url: str, timeout: float) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 (our own setting)
        return json.load(response)


class RemoteKeySet:
    """Recruitment's public keys by kid, fetched from its JWKS URL and cached."""

    def __init__(
        self,
        url: str,
        max_age: float,
        min_refresh_interval: float,
        timeout: float = 3.0,
        fetch: Callable[[], dict[str, Any]] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.url = url
        self.max_age = max_age
        self.min_refresh_interval = min_refresh_interval
        self._fetch = fetch or (lambda: _fetch_url(url, timeout))
        self._clock = clock
        self._keys: dict[str, Any] = {}
        self._fetched_at: float | None = None    # last successful fetch
        self._attempted_at: float | None = None  # last try, successful or not
        self._lock = threading.Lock()

    def get(self, kid: str) -> Any | None:
        return self._keys.get(kid)

    def should_refresh(self, kid: str) -> bool:
        """Fetch again? Only if the set is stale or lacks this kid, and we haven't just tried."""
        now = self._clock()
        if self._attempted_at is not None and now - self._attempted_at < self.min_refresh_interval:
            return False
        stale = self._fetched_at is None or now - self._fetched_at >= self.max_age
        return stale or kid not in self._keys

    def refresh(self) -> None:
        """Fetch the key set (blocking: call it in a thread). Failures keep the old keys."""
        with self._lock:
            self._attempted_at = self._clock()
            try:
                document = self._fetch()
                keys = {}
                for jwk in document.get("keys", []):
                    if jwk.get("kty") == "RSA" and jwk.get("kid") and jwk.get("alg", ALGORITHM) == ALGORITHM:
                        keys[jwk["kid"]] = jwt.PyJWK(jwk, algorithm=ALGORITHM).key
            except Exception as exc:  # network, bad JSON, bad key: keep what we have
                JWKS_FETCHES.labels("failed").inc()
                logger.warning(
                    "Could not fetch the token keys from %s: %s", self.url, exc,
                    extra={"event": "jwks_fetch_failed", "keys_cached": len(self._keys)},
                )
                return
            self._keys, self._fetched_at = keys, self._clock()
            JWKS_FETCHES.labels("ok").inc()
            logger.info("Fetched %d token key(s) from %s", len(keys), self.url, extra={"event": "jwks_fetched", "kids": sorted(keys)})


_key_set = RemoteKeySet(
    settings.AUTH_JWKS_URL,
    max_age=settings.AUTH_JWKS_CACHE_SECONDS,
    min_refresh_interval=settings.AUTH_JWKS_MIN_REFRESH_SECONDS,
)


def set_key_set(key_set: RemoteKeySet) -> None:
    """Replace the key set (tests use one with a fake fetch)."""
    global _key_set
    _key_set = key_set


async def decode_access_token(token: str) -> dict[str, Any] | None:
    """The claims of a valid, unexpired access token, else None."""
    try:
        kid = jwt.get_unverified_header(token).get("kid")
    except jwt.PyJWTError:
        return None
    if not isinstance(kid, str) or not kid:
        return None

    key_set = _key_set
    if key_set.should_refresh(kid):
        await asyncio.to_thread(key_set.refresh)  # the fetch blocks; keep it off the event loop
    key = key_set.get(kid)
    if key is None:
        return None

    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=[ALGORITHM],
            issuer=settings.AUTH_ISSUER,
            options={"require": ["exp", "iat", "iss", "sub", "sid", "jti", "type"]},
        )
    except jwt.PyJWTError:
        return None
    if claims.get("type") != "access":
        return None
    for claim in ("sub", "sid"):
        if not isinstance(claims.get(claim), str) or not claims[claim]:
            return None
    return claims
