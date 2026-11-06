"""The Notification API: public paths, and sign-in with tokens issued by the Recruitment service."""

import uuid
from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import settings

API = "/api/v1"


def recruitment_token(token_type="access", minutes=15, key=None, **overrides):
    """A token shaped exactly like the ones Recruitment's app/core/security.py issues."""
    now = datetime.now(timezone.utc)
    claims = {"sub": "EMP002", "sid": uuid.uuid4().hex, "jti": uuid.uuid4().hex, "type": token_type,
              "iat": now, "exp": now + timedelta(minutes=minutes), **overrides}
    return jwt.encode(claims, key or settings.SECRET_KEY, algorithm="HS256")


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_health_and_metrics_need_no_token(client):
    health = client.get(f"{API}/health")
    assert health.status_code == 200
    assert health.json()["data"] == {"api": "up", "database": "up"}
    assert "http_requests_total" in client.get("/metrics").text


def test_protected_paths_need_a_token(client):
    response = client.get("/docs-not-public")
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_recruitments_access_tokens_are_accepted(client):
    # A valid token gets past sign-in; this path doesn't exist, hence 404.
    assert client.get(f"{API}/no-such-path", headers=bearer(recruitment_token())).status_code == 404


def test_bad_tokens_are_refused(client):
    for token in (
        recruitment_token(token_type="refresh"),                      # a refresh token isn't an access token
        recruitment_token(minutes=-1),                                 # expired
        recruitment_token(key="another-key-0123456789-abcdefghijklmnop"),  # not signed by Recruitment
        "not-a-jwt",
    ):
        response = client.get(f"{API}/inbound-emails", headers=bearer(token))
        assert response.status_code == 401, token
        assert response.json()["message"] == "Invalid or expired token"


# ---------- Inbound emails ----------

from app.documents import LocalDocumentStorage  # noqa: E402
from app.intake.service import MailIntakeService  # noqa: E402
from tests.mail_builder import build_mail  # noqa: E402


def test_inbound_emails_need_the_permission(client):
    no_permission = client.get(f"{API}/inbound-emails", headers=bearer(recruitment_token()))
    assert no_permission.status_code == 403
    allowed = client.get(f"{API}/inbound-emails", headers=bearer(recruitment_token(perms=["INBOUND_EMAIL:READ"])))
    assert allowed.status_code == 200


def test_listing_and_filtering_inbound_emails(client, db, tmp_path):
    intake = MailIntakeService(db, LocalDocumentStorage(tmp_path), 5 * 1024 * 1024)
    good = intake.receive(build_mail(message_id="<good@x>"))
    intake.receive(build_mail(message_id="<bad@x>", attachments=(), sender="Ravi <ravi@example.com>"))
    headers = bearer(recruitment_token(perms=["INBOUND_EMAIL:READ"]))

    everything = client.get(f"{API}/inbound-emails", headers=headers).json()
    assert everything["total_records"] == 2
    rejected = client.get(f"{API}/inbound-emails", params={"status": "REJECTED"}, headers=headers).json()
    assert [r["from_address"] for r in rejected["data"]] == ["ravi@example.com"]
    assert rejected["data"][0]["reason"] == "no PDF resume is attached"
    assert client.get(f"{API}/inbound-emails", params={"search": "ravi"}, headers=headers).json()["total_records"] == 1

    one = client.get(f"{API}/inbound-emails/{good.id}", headers=headers).json()["data"]
    assert (one["status"], one["job_code"], one["cv_filename"]) == ("FORWARDED", "JOB-2026-0011", "Asha_Rao_CV.pdf")
    assert "cv_key" not in one
    assert client.get(f"{API}/inbound-emails/999", headers=headers).status_code == 404
