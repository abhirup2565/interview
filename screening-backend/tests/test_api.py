"""The API's public parts (health, metrics, our public key) and that everything else needs a
token from Recruitment."""

import jwt

from app.clients.recruitment import service_token
from app.core.signing_key import signing_key
from tests.tokens import recruitment_token


def test_health_needs_no_token(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["data"] == {"api": "up", "database": "up"}


def test_metrics_need_no_token(client):
    response = client.get("/metrics")
    assert response.status_code == 200 and "outbox_deliveries_total" in response.text


def test_the_database_gauges_fit_in_the_registry(db):
    """The collectors that count rows (outbox_events, screenings) are registered at start-up. With
    tables present they report metrics, whose names mustn't clash with the counters'."""
    from prometheus_client import CollectorRegistry, REGISTRY

    from app.core.metrics import OutboxCollector, ScreeningCollector

    registry = CollectorRegistry(auto_describe=True)  # like the default REGISTRY: checks names on register
    for collector in list(REGISTRY._collector_to_names):  # every metric the app defines...
        if not isinstance(collector, (OutboxCollector, ScreeningCollector)):  # ...but the gauges, added below
            registry.register(collector)
    registry.register(OutboxCollector())   # raises "Duplicated timeseries" on a clash
    registry.register(ScreeningCollector())
    assert registry.get_sample_value("screenings", {"status": "PENDING"}) == 0


def test_the_public_key_is_served_and_checks_our_service_tokens(client):
    response = client.get("/.well-known/jwks.json")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=300"
    [key] = response.json()["keys"]
    assert (key["kty"], key["alg"], key["use"], key["kid"]) == ("RSA", "RS256", "sig", signing_key().kid)
    assert "d" not in key  # the private part is never published

    # What Recruitment does with it: the key from the JWKS verifies our token.
    token = service_token()
    public = jwt.PyJWK(key).key
    claims = jwt.decode(token, public, algorithms=["RS256"], audience="hr-recruitment", issuer="screening")
    assert jwt.get_unverified_header(token)["kid"] == key["kid"]
    assert (claims["sub"], claims["type"], claims["exp"] - claims["iat"]) == ("screening", "service", 60)


def test_other_paths_need_a_recruitment_token(client):
    assert client.get("/api/v1/anything").status_code == 401
    assert client.get("/api/v1/anything", headers={"Authorization": f"Bearer {recruitment_token()}"}).status_code == 404


def test_our_own_service_tokens_are_not_accepted_as_sign_in(client):
    """A service token is for Recruitment's /internal routes, not a person's sign-in here."""
    assert client.get("/api/v1/anything", headers={"Authorization": f"Bearer {service_token()}"}).status_code == 401
