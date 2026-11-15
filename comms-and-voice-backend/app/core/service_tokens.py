"""(Copied from Recruitment; here the caller is Screening, reading call transcripts, and the
audience is "comms_and_voice".)

Service tokens: how another service (Screening) proves who it is when it calls this
service's /internal routes.

    Screening                                   Recruitment
    signs {iss: "screening", sub: "screening",   GET /internal/v1/...  Authorization: Bearer <token>
           aud: "hr-recruitment", type: "service",  1. iss → the JWKS URL in SERVICE_TOKEN_ISSUERS
           exp: now + 60 s}                         2. kid → that service's public key (cached)
    with ITS OWN private key (RS256)               3. signature, RS256 only, aud, expiry, lifetime

It's the mirror of what Notification does with Recruitment's tokens: nobody shares a secret,
each service only publishes its public key. Being on the Docker network is not enough to get
in: a caller needs a private key whose public half Recruitment was told to trust.

A service token:
- names this service as its audience ("aud"), so a token meant for another service is refused;
- lives at most MAX_LIFETIME_SECONDS (callers make a fresh one per call or minute);
- is accepted only on /internal routes, and employee tokens are not accepted there
  (app/core/auth_middleware.py).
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
from app.core.metrics import SERVICE_KEY_FETCHES, SERVICE_TOKENS

logger = logging.getLogger(__name__)

ALGORITHM = "RS256"
SERVICE_TOKEN_TYPE = "service"
MAX_LIFETIME_SECONDS = 300  # a longer-lived token is refused, even if it hasn't expired yet
SERVICE_ACTOR_PREFIX = "service:"  # the "employee id" recorded for a service, e.g. service:screening


def _fetch_url(url: str, timeout: float) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 (our own setting)
        return json.load(response)


class RemoteKeySet:
    """One service's public keys by kid, fetched from its JWKS URL and cached.

    Fetched again when older than max_age, or when a token names an unknown kid (the service may
    have a new key), but at most once every min_refresh_interval, so made-up kids can't make us
    hammer the other service. If it can't be reached, the keys we already have stay in use.
    (The same class as in the Notification service, which checks Recruitment's tokens.)"""

    def __init__(
        self,
        issuer: str,
        url: str,
        max_age: float,
        min_refresh_interval: float,
        timeout: float = 3.0,
        fetch: Callable[[], dict[str, Any]] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.issuer = issuer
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
                SERVICE_KEY_FETCHES.labels(self.issuer, "failed").inc()
                logger.warning(
                    "Could not fetch %s's token keys from %s: %s", self.issuer, self.url, exc,
                    extra={"event": "service_jwks_fetch_failed", "issuer": self.issuer, "keys_cached": len(self._keys)},
                )
                return
            self._keys, self._fetched_at = keys, self._clock()
            SERVICE_KEY_FETCHES.labels(self.issuer, "ok").inc()
            logger.info(
                "Fetched %d token key(s) of %s from %s", len(keys), self.issuer, self.url,
                extra={"event": "service_jwks_fetched", "issuer": self.issuer, "kids": sorted(keys)},
            )


class ServiceTokenVerifier:
    """Checks service tokens against the key set of the service that claims to have signed them."""

    def __init__(self, key_sets: dict[str, RemoteKeySet], audience: str):
        self.key_sets = key_sets
        self.audience = audience

    @classmethod
    def from_settings(cls) -> "ServiceTokenVerifier":
        return cls(
            {
                issuer: RemoteKeySet(
                    issuer, url,
                    max_age=settings.SERVICE_JWKS_CACHE_SECONDS,
                    min_refresh_interval=settings.SERVICE_JWKS_MIN_REFRESH_SECONDS,
                )
                for issuer, url in settings.SERVICE_TOKEN_ISSUERS.items()
            },
            audience=settings.JWT_ISSUER,
        )

    async def verify(self, token: str) -> dict[str, Any] | None:
        """The claims of a valid service token, else None (and why, in the debug log)."""
        claims, reason = await self._check(token)
        SERVICE_TOKENS.labels("accepted" if claims else "refused").inc()
        if claims is None:
            logger.info("Service token refused: %s", reason, extra={"event": "service_token_refused", "reason": reason})
        return claims

    async def _check(self, token: str) -> tuple[dict[str, Any] | None, str]:
        try:
            kid = jwt.get_unverified_header(token).get("kid")
            # Only to pick the key set; everything is checked again below, with the signature.
            issuer = jwt.decode(token, options={"verify_signature": False}).get("iss")
        except jwt.PyJWTError:
            return None, "not a JWT"
        key_set = self.key_sets.get(issuer) if isinstance(issuer, str) else None
        if key_set is None:
            return None, f"issuer {issuer!r} is not trusted"
        if not isinstance(kid, str) or not kid:
            return None, "no kid"

        if key_set.should_refresh(kid):
            await asyncio.to_thread(key_set.refresh)  # the fetch blocks; keep it off the event loop
        key = key_set.get(kid)
        if key is None:
            return None, f"unknown key {kid} for {issuer}"

        try:
            claims = jwt.decode(
                token,
                key,
                algorithms=[ALGORITHM],  # only RS256: a token can't choose a weaker algorithm
                issuer=issuer,
                audience=self.audience,
                options={"require": ["exp", "iat", "iss", "sub", "aud", "jti", "type"]},
            )
        except jwt.PyJWTError as exc:
            return None, type(exc).__name__  # e.g. ExpiredSignatureError, InvalidAudienceError
        if claims.get("type") != SERVICE_TOKEN_TYPE:
            return None, "not a service token"
        if claims.get("sub") != issuer:
            return None, "sub must be the issuing service"
        if claims["exp"] - claims["iat"] > MAX_LIFETIME_SECONDS:
            return None, "lives too long"
        return claims, "ok"


_verifier: ServiceTokenVerifier | None = None


def get_verifier() -> ServiceTokenVerifier:
    global _verifier
    if _verifier is None:
        _verifier = ServiceTokenVerifier.from_settings()
    return _verifier


def set_verifier(verifier: ServiceTokenVerifier | None) -> None:
    """Replace the verifier (tests use one with fake key sets); None rebuilds it from settings."""
    global _verifier
    _verifier = verifier


async def verify_service_token(token: str) -> dict[str, Any] | None:
    return await get_verifier().verify(token)
