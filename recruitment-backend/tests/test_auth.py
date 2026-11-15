import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select

from app.core.config import settings
from app.core.signing_key import signing_key, thumbprint
from app.models.auth.user_session import UserSession
from app.services.user.user_service import UserService
from tests.conftest import ADMIN_ID

API = "/api/v1"


def signin(client, employee_id, password):
    return client.post(f"{API}/auth/signin", json={"employee_id": employee_id, "password": password})


def tokens_for(client, employee_id, password):
    response = signin(client, employee_id, password)
    assert response.status_code == 200, response.json()
    return response.json()["data"]


def bearer(access_token):
    return {"Authorization": f"Bearer {access_token}"}


def refresh(client, refresh_token):
    return client.post(f"{API}/auth/refresh", json={"refresh_token": refresh_token})


# ---------- Sign-in ----------

def test_signin_returns_access_and_refresh_tokens(client, db):
    UserService(db).create_user("Ann", "E1", "ann-pass-1")
    data = tokens_for(client, "E1", "ann-pass-1")

    assert data["token_type"] == "bearer"
    assert data["expires_in"] == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    assert 0 < data["refresh_expires_in"] <= settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400

    access = jwt.decode(data["access_token"], signing_key().public_key, algorithms=["RS256"])
    refresh_claims = jwt.decode(data["refresh_token"], signing_key().public_key, algorithms=["RS256"])
    assert access["sub"] == refresh_claims["sub"] == "E1"
    assert access["type"] == "access" and refresh_claims["type"] == "refresh"
    assert access["sid"] == refresh_claims["sid"]

    session = db.scalar(select(UserSession).where(UserSession.session_id == access["sid"]))
    assert session.is_active and session.created_by == "E1"

    me = client.get(f"{API}/auth/me", headers=bearer(data["access_token"]))
    assert me.status_code == 200 and me.json()["data"]["employee_id"] == "E1"


def test_signin_rejects_bad_credentials_and_inactive_user(client, db):
    users = UserService(db)
    users.create_user("Ben", "E2", "ben-pass-1")
    assert signin(client, "E2", "wrong-pass").status_code == 401
    assert signin(client, "NOPE", "whatever").status_code == 401
    users.revoke_user("E2")
    assert signin(client, "E2", "ben-pass-1").status_code == 403


# ---------- Middleware ----------

def test_protected_api_needs_bearer_token(client):
    for headers in ({}, {"Authorization": "Basic abc"}, bearer("not-a-jwt")):
        response = client.get(f"{API}/auth/me", headers=headers)
        assert response.status_code == 401
        assert set(response.json()) == {"status_code", "message", "data"}
        assert response.headers["www-authenticate"] == "Bearer"


def test_public_paths_work_without_token(client):
    assert client.get(f"{API}/health").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/docs").status_code == 200
    # signin/refresh are reachable (they fail on the body, not on the missing token)
    assert client.post(f"{API}/auth/signin", json={}).status_code == 422
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": "x"}).status_code == 401
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": "x"}).json()["message"] == (
        "Invalid or expired refresh token"
    )


def test_refresh_token_is_not_accepted_as_access_token(client, db):
    UserService(db).create_user("Cal", "E3", "cal-pass-1")
    data = tokens_for(client, "E3", "cal-pass-1")
    assert client.get(f"{API}/auth/me", headers=bearer(data["refresh_token"])).status_code == 401


def test_expired_access_token_is_rejected(client, db):
    UserService(db).create_user("Dee", "E4", "dee-pass-1")
    data = tokens_for(client, "E4", "dee-pass-1")
    claims = jwt.decode(data["access_token"], signing_key().public_key, algorithms=["RS256"])
    claims["exp"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    expired = jwt.encode(claims, signing_key().private_key, algorithm="RS256", headers={"kid": signing_key().kid})
    response = client.get(f"{API}/auth/me", headers=bearer(expired))
    assert response.status_code == 401 and response.json()["message"] == "Invalid or expired token"


# ---------- Refresh ----------

def test_refresh_rotates_tokens(client, db):
    UserService(db).create_user("Eva", "E5", "eva-pass-1")
    first = tokens_for(client, "E5", "eva-pass-1")

    response = refresh(client, first["refresh_token"])
    assert response.status_code == 200
    second = response.json()["data"]
    assert second["refresh_token"] != first["refresh_token"]
    assert client.get(f"{API}/auth/me", headers=bearer(second["access_token"])).status_code == 200
    # Same session, so the old access token keeps working until it expires.
    assert client.get(f"{API}/auth/me", headers=bearer(first["access_token"])).status_code == 200


def test_reusing_old_refresh_token_revokes_session(client, db):
    UserService(db).create_user("Fay", "E6", "fay-pass-1")
    first = tokens_for(client, "E6", "fay-pass-1")
    second = refresh(client, first["refresh_token"]).json()["data"]

    reused = refresh(client, first["refresh_token"])
    assert reused.status_code == 401
    assert reused.json()["message"] == "Refresh token was already used; please sign in again"

    # The whole session is gone, including the newest tokens.
    assert refresh(client, second["refresh_token"]).status_code == 401
    assert client.get(f"{API}/auth/me", headers=bearer(second["access_token"])).status_code == 401


# ---------- Sign-out ----------

def test_signout_revokes_access_and_refresh_tokens(client, db):
    UserService(db).create_user("Gus", "E7", "gus-pass-1")
    data = tokens_for(client, "E7", "gus-pass-1")
    other_device = tokens_for(client, "E7", "gus-pass-1")

    out = client.post(f"{API}/auth/signout", headers=bearer(data["access_token"]))
    assert out.status_code == 200 and out.json()["message"] == "Signed out successfully"

    after = client.get(f"{API}/auth/me", headers=bearer(data["access_token"]))
    assert after.status_code == 401 and after.json()["message"] == "Session expired or signed out"
    assert refresh(client, data["refresh_token"]).status_code == 401

    # Other sessions of the same user are untouched.
    assert client.get(f"{API}/auth/me", headers=bearer(other_device["access_token"])).status_code == 200

    session = db.scalar(select(UserSession).where(UserSession.employee_id == "E7").order_by(UserSession.id))
    db.refresh(session)
    assert session.is_active is False and session.revoked_at is not None and session.modified_by == "E7"


def test_revoking_user_ends_their_sessions(client, db, admin_headers):
    UserService(db).create_user("Hal", "E8", "hal-pass-1")
    data = tokens_for(client, "E8", "hal-pass-1")

    assert client.post(f"{API}/users/E8/revoke", headers=admin_headers).status_code == 200
    assert client.get(f"{API}/auth/me", headers=bearer(data["access_token"])).status_code == 401
    assert refresh(client, data["refresh_token"]).status_code == 401


def test_password_change_signs_out_other_sessions(client, db, admin_headers):
    UserService(db).create_user("Ivy", "E9", "ivy-pass-1")
    current = tokens_for(client, "E9", "ivy-pass-1")
    other = tokens_for(client, "E9", "ivy-pass-1")

    changed = client.put(
        f"{API}/auth/me/password",
        json={"current_password": "ivy-pass-1", "new_password": "ivy-pass-2"},
        headers=bearer(current["access_token"]),
    )
    assert changed.status_code == 200
    assert client.get(f"{API}/auth/me", headers=bearer(current["access_token"])).status_code == 200
    assert client.get(f"{API}/auth/me", headers=bearer(other["access_token"])).status_code == 401

    # An admin reset ends every session, including the one that was kept.
    reset = client.put(f"{API}/users/E9/password", json={"new_password": "ivy-pass-3"}, headers=admin_headers)
    assert reset.status_code == 200
    assert client.get(f"{API}/auth/me", headers=bearer(current["access_token"])).status_code == 401


# ---------- Audit from the token ----------

def test_audit_uses_employee_id_from_token(client, admin_headers):
    created = client.post(f"{API}/roles", json={"role": "AUDITED"}, headers=admin_headers).json()["data"]
    assert created["created_by"] == ADMIN_ID

    updated = client.patch(
        f"{API}/roles/{created['id']}", json={"role": "AUDITED_2"}, headers=admin_headers
    ).json()["data"]
    assert updated["modified_by"] == ADMIN_ID


# ---------- Permissions for other services ----------

def test_access_tokens_carry_permissions_on_other_services_resources(client, db, admin_headers):
    access = admin_headers["Authorization"].removeprefix("Bearer ")
    claims = jwt.decode(access, signing_key().public_key, algorithms=["RS256"])
    # ADMIN has CRUD on COMMS (comms_and_voice's), INBOUND_EMAIL (Notification's) and SCREENING
    # (Screening's); this service's own resources (JOB, USER, ...) are not listed: it checks those
    # in its database.
    assert claims["perms"] == [
        "COMMS:CREATE", "COMMS:DELETE", "COMMS:READ", "COMMS:UPDATE",
        "INBOUND_EMAIL:CREATE", "INBOUND_EMAIL:DELETE", "INBOUND_EMAIL:READ", "INBOUND_EMAIL:UPDATE",
        "SCREENING:CREATE", "SCREENING:DELETE", "SCREENING:READ", "SCREENING:UPDATE",
    ]

    UserService(db).create_user("No Roles", "E9", "nine-pass-1")
    plain = tokens_for(client, "E9", "nine-pass-1")["access_token"]
    assert "perms" not in jwt.decode(plain, signing_key().public_key, algorithms=["RS256"])


# ---------- RS256 and the public key (JWKS) ----------

def test_jwks_publishes_the_public_key_that_checks_tokens(client, db):
    response = client.get("/.well-known/jwks.json")  # no token needed
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=300"
    (jwk,) = response.json()["keys"]
    assert (jwk["kty"], jwk["alg"], jwk["use"]) == ("RSA", "RS256", "sig")
    assert "d" not in jwk and "p" not in jwk  # the public half only

    UserService(db).create_user("Kay", "E20", "kay-pass-1")
    access = tokens_for(client, "E20", "kay-pass-1")["access_token"]
    assert jwt.get_unverified_header(access) == {"alg": "RS256", "kid": jwk["kid"], "typ": "JWT"}
    public_key = jwt.PyJWK(jwk).key
    assert thumbprint(public_key) == jwk["kid"]
    claims = jwt.decode(access, public_key, algorithms=["RS256"], issuer=settings.JWT_ISSUER)
    assert claims["sub"] == "E20"


def _hs256_by_hand(claims, secret: bytes) -> str:
    """PyJWT refuses to make this token (good), so build it by hand, as an attacker would."""
    def part(data: bytes) -> bytes:
        return base64.urlsafe_b64encode(data).rstrip(b"=")

    signing_input = part(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()) + b"." + part(json.dumps(claims).encode())
    return (signing_input + b"." + part(hmac.new(secret, signing_input, hashlib.sha256).digest())).decode()


def test_tokens_not_signed_by_our_private_key_are_rejected(client, db):
    UserService(db).create_user("Lou", "E21", "lou-pass-1")
    access = tokens_for(client, "E21", "lou-pass-1")["access_token"]
    claims = jwt.decode(access, signing_key().public_key, algorithms=["RS256"])
    public_pem = signing_key().public_key.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = {
        # "algorithm confusion": HS256 with the (public!) key as the secret
        "hs256 with public key": _hs256_by_hand(claims, public_pem),
        "another private key": jwt.encode(claims, other_key, algorithm="RS256", headers={"kid": signing_key().kid}),
        "another issuer": jwt.encode(
            {**claims, "iss": "someone-else"}, signing_key().private_key, algorithm="RS256"
        ),
    }
    for name, token in forged.items():
        assert client.get(f"{API}/auth/me", headers=bearer(token)).status_code == 401, name

