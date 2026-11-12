"""The key pair this service signs its *service tokens* with (RS256), when it calls
Recruitment's /internal routes (app/clients/recruitment.py). Copied from Recruitment.

- The **private key** stays here, in a PEM file (JWT_PRIVATE_KEY_PATH, default keys/jwt_private.pem,
  git-ignored). Only this service can make its tokens.
- The **public key** is published as a JWK Set at /.well-known/jwks.json. Other services fetch it
  and check tokens with it; it can verify a signature but not make one.
- Its **key id** (`kid`) is the key's RFC 7638 thumbprint, so it's derived from the key itself:
  a new key gets a new kid without any setting. Every token names its kid in the header, so a
  service knows which public key to check it with (that's what makes changing keys possible).

Make a key once (it refuses to overwrite one):  python -m app.core.signing_key
"""

import base64
import hashlib
import json
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from app.core.config import settings

ALGORITHM = "RS256"
KEY_SIZE = 2048


class SigningKeyMissing(RuntimeError):
    pass


@dataclass(frozen=True)
class SigningKey:
    private_key: rsa.RSAPrivateKey
    public_key: rsa.RSAPublicKey
    kid: str

    def public_jwk(self) -> dict[str, Any]:
        jwk = RSAAlgorithm.to_jwk(self.public_key, as_dict=True)
        return {**jwk, "kid": self.kid, "use": "sig", "alg": ALGORITHM}


def thumbprint(public_key: rsa.RSAPublicKey) -> str:
    """RFC 7638: SHA-256 of the key's required members (e, kty, n), sorted, no spaces."""
    jwk = RSAAlgorithm.to_jwk(public_key, as_dict=True)
    canonical = json.dumps({k: jwk[k] for k in ("e", "kty", "n")}, separators=(",", ":"), sort_keys=True)
    return base64.urlsafe_b64encode(hashlib.sha256(canonical.encode()).digest()).rstrip(b"=").decode()


def load_signing_key(path: Path) -> SigningKey:
    if not path.is_file():
        raise SigningKeyMissing(
            f"No token signing key at {path}. Create one with:  python -m app.core.signing_key"
        )
    private_key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(private_key, rsa.RSAPrivateKey):
        raise SigningKeyMissing(f"{path} is not an RSA private key")
    public_key = private_key.public_key()
    return SigningKey(private_key, public_key, thumbprint(public_key))


@lru_cache
def signing_key() -> SigningKey:
    """The service's key, read once (restart to pick up a new file)."""
    return load_signing_key(settings.JWT_PRIVATE_KEY_PATH)


def jwks() -> dict[str, Any]:
    """The JWK Set other services fetch. Only the current key for now; while changing keys,
    the old public key would be listed too, until tokens signed with it have expired."""
    return {"keys": [signing_key().public_jwk()]}


def generate_key_file(path: Path) -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=KEY_SIZE)
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "xb") as file:  # "x": fails if the file exists, so a key is never replaced by accident
        file.write(pem)
    path.chmod(0o600)


if __name__ == "__main__":
    target = settings.JWT_PRIVATE_KEY_PATH
    try:
        generate_key_file(target)
    except FileExistsError:
        sys.exit(f"{target} already exists; not replacing it (Recruitment would refuse our service tokens until it fetched the new public key).")
    print(f"Created {target} (kid {load_signing_key(target).kid}). Keep it secret; it is git-ignored.")
