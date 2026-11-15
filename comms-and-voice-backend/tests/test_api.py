"""The API: who may call each route, and what each returns."""

import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import jwt
import pytest
from fastapi import Depends
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import select

from app.calls.invitations import InvitationService
from app.core import service_tokens
from app.core.config import settings
from app.core.database import get_db
from app.core.signing_key import signing_key
from app.events import EventEnvelope
from app.main import app
from app.models.calls import Call, CallTurn
from app.models.events import OutboxEvent
from app.routes.calls.calls import get_service
from tests.fakes import NOW, FakeRecruitment
from tests.tokens import recruitment_token

API = "/api/v1"
SCREENING_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def bearer(perms):
    return {"Authorization": f"Bearer {recruitment_token(perms=perms)}"}


@pytest.fixture
def fake_recruitment():
    fake = FakeRecruitment()

    def service(db=Depends(get_db)):
        return InvitationService(db, fake)

    app.dependency_overrides[get_service] = service
    yield fake
    app.dependency_overrides.pop(get_service, None)


@pytest.fixture
def trust_screening():
    def jwks():
        jwk = RSAAlgorithm.to_jwk(SCREENING_KEY.public_key(), as_dict=True)
        return {"keys": [{**jwk, "kid": "s1", "use": "sig", "alg": "RS256"}]}

    service_tokens.set_verifier(service_tokens.ServiceTokenVerifier(
        {"screening": service_tokens.RemoteKeySet("screening", "test://s", 300, 30, fetch=jwks)},
        audience=settings.JWT_ISSUER,
    ))
    yield
    service_tokens.set_verifier(None)


def screening_token(aud="comms_and_voice", key=SCREENING_KEY):
    now = datetime.now(timezone.utc)
    return jwt.encode({"iss": "screening", "sub": "screening", "aud": aud, "type": "service", "jti": uuid.uuid4().hex,
                       "iat": now, "exp": now + timedelta(seconds=60)}, key, algorithm="RS256", headers={"kid": "s1"})


# ---------- Public parts ----------

def test_health_metrics_and_our_public_key(client):
    assert client.get(f"{API}/health").status_code == 200
    assert "call_invitation_events_total" in client.get("/metrics").text
    [key] = client.get("/.well-known/jwks.json").json()["keys"]
    assert (key["kid"], key["alg"]) == (signing_key().kid, "RS256") and "d" not in key


# ---------- Invitations (HR) ----------

def test_inviting_needs_comms_create(client, fake_recruitment):
    assert client.post(f"{API}/invitations", json={"application_id": 10}).status_code == 401
    assert client.post(f"{API}/invitations", json={"application_id": 10}, headers=bearer(["COMMS:READ"])).status_code == 403

    response = client.post(f"{API}/invitations", json={"application_id": 10}, headers=bearer(["COMMS:CREATE"]))
    assert response.status_code == 201, response.json()
    data = response.json()["data"]
    assert (data["application_id"], data["status"], data["created_by"], data["calls"]) == (10, "INVITED", "EMP002", [])
    assert not {"token", "token_hash", "link"} & set(data)  # the link reaches only the candidate's mailbox

    again = client.post(f"{API}/invitations", json={"application_id": 10}, headers=bearer(["COMMS:CREATE"]))
    assert again.status_code == 409


def test_listing_and_cancelling(client, fake_recruitment):
    created = client.post(f"{API}/invitations", json={"application_id": 10}, headers=bearer(["COMMS:CREATE"])).json()["data"]

    assert client.get(f"{API}/invitations", headers=bearer([])).status_code == 403
    listed = client.get(f"{API}/invitations", params={"application_id": 10}, headers=bearer(["COMMS:READ"])).json()
    assert (listed["total_records"], listed["data"][0]["id"]) == (1, created["id"])

    cancel = f"{API}/invitations/{created['id']}/cancel"
    assert client.post(cancel, headers=bearer(["COMMS:READ"])).status_code == 403
    assert client.post(cancel, headers=bearer(["COMMS:UPDATE"])).json()["data"]["status"] == "CANCELLED"


# ---------- The candidate's link (public) ----------

def test_the_link_needs_no_sign_in_and_shows_only_the_job(client, fake_recruitment, db):
    client.post(f"{API}/invitations", json={"application_id": 10}, headers=bearer(["COMMS:CREATE"]))
    db.rollback()
    [event] = [EventEnvelope.model_validate(e.payload).payload for e in db.scalars(select(OutboxEvent))]
    token = urlparse(event["link"]).path.rsplit("/", 1)[-1]

    data = client.get(f"{API}/call/{token}").json()["data"]
    assert (data["state"], data["job_title"]) == ("OPEN", "Senior Backend Engineer")
    assert client.get(f"{API}/call/not-a-real-token-123456").json()["data"]["state"] == "NOT_FOUND"


# ---------- Calls and the transcript ----------

@pytest.fixture
def call_with_turns(db, fake_recruitment):
    invitation = InvitationService(db, fake_recruitment).invite(10)
    call = Call(invitation_id=invitation.id, application_id=10, started_at=NOW, model="models/gemini-3.8-live",
                created_at=NOW)
    call.turns = [CallTurn(seq=1, speaker="BOT", text="How many years of experience do you have?", spoken_at=NOW),
                  CallTurn(seq=2, speaker="CANDIDATE", text="About seven years.", spoken_at=NOW)]
    db.add(call)
    db.commit()
    return call


def test_hr_reads_a_calls_transcript(client, call_with_turns):
    assert client.get(f"{API}/calls/{call_with_turns.id}", headers=bearer([])).status_code == 403
    data = client.get(f"{API}/calls/{call_with_turns.id}", headers=bearer(["COMMS:READ"])).json()["data"]
    assert [(t["seq"], t["speaker"], t["text"]) for t in data["turns"]] == [
        (1, "BOT", "How many years of experience do you have?"), (2, "CANDIDATE", "About seven years.")]


def test_screening_reads_the_transcript_with_its_service_token(client, call_with_turns, trust_screening):
    url = f"/internal/v1/calls/{call_with_turns.id}/transcript"
    response = client.get(url, headers={"Authorization": f"Bearer {screening_token()}"})
    assert response.status_code == 200, response.json()
    assert len(response.json()["data"]["turns"]) == 2


def test_the_internal_route_refuses_everything_else(client, call_with_turns, trust_screening):
    url = f"/internal/v1/calls/{call_with_turns.id}/transcript"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=bearer(["COMMS:READ"])).status_code == 401           # a person's token
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert client.get(url, headers={"Authorization": f"Bearer {screening_token(key=other)}"}).status_code == 401
    # A token meant for Recruitment isn't accepted here.
    assert client.get(url, headers={"Authorization": f"Bearer {screening_token(aud='hr-recruitment')}"}).status_code == 401
    # ...and a service token isn't a person's sign-in.
    assert client.get(f"{API}/calls/{call_with_turns.id}", headers={"Authorization": f"Bearer {screening_token()}"}).status_code == 401


def test_the_database_gauges_fit_in_the_registry(db):
    """The row-counting collectors (outbox_events, call_invitations) report metrics once their tables
    exist; their names mustn't clash with the counters' (a clash stops the API from starting)."""
    from prometheus_client import REGISTRY, CollectorRegistry

    from app.core.metrics import InvitationCollector, OutboxCollector

    registry = CollectorRegistry(auto_describe=True)  # like the default REGISTRY: checks names on register
    for collector in list(REGISTRY._collector_to_names):
        if not isinstance(collector, (OutboxCollector, InvitationCollector)):
            registry.register(collector)
    registry.register(OutboxCollector())
    registry.register(InvitationCollector())
    assert registry.get_sample_value("call_invitations", {"status": "INVITED"}) == 0
