"""Tokens shaped exactly like the ones Recruitment's app/core/security.py issues, signed with a
throwaway key whose public half this service gets from a fake JWKS."""

import uuid
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from app.core import security
from app.core.config import settings

RECRUITMENT_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
TEST_KID = "test-key-1"


def jwks_for(private_key: rsa.RSAPrivateKey, kid: str) -> dict:
    jwk = RSAAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    return {"keys": [{**jwk, "kid": kid, "use": "sig", "alg": "RS256"}]}


def use_test_recruitment_keys() -> None:
    security.set_key_set(
        security.RemoteKeySet("test://jwks", max_age=300, min_refresh_interval=30, fetch=lambda: jwks_for(RECRUITMENT_KEY, TEST_KID))
    )


def recruitment_token(token_type="access", minutes=15, key=None, kid=TEST_KID, **overrides):
    now = datetime.now(timezone.utc)
    claims = {"sub": "EMP002", "sid": uuid.uuid4().hex, "jti": uuid.uuid4().hex, "type": token_type,
              "iss": settings.AUTH_ISSUER, "iat": now, "exp": now + timedelta(minutes=minutes), **overrides}
    return jwt.encode(claims, key or RECRUITMENT_KEY, algorithm="RS256", headers={"kid": kid})
