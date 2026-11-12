"""The client for Recruitment's /internal routes: what it sends, and how it reports failures."""

import io
import json
import urllib.error

import jwt
import pytest

from app.clients.recruitment import RecruitmentClient, RecruitmentError
from app.core.signing_key import signing_key


class FakeResponse(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Recorder:
    """Stands in for urllib's urlopen: records the request, answers or raises."""

    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.requests = answer, error, []

    def __call__(self, request, timeout):
        self.requests.append((request, timeout))
        if self.error:
            raise self.error
        return FakeResponse(json.dumps(self.answer).encode())


def http_error(status, body=b'{"message": "Application 9 not found"}'):
    return urllib.error.HTTPError("http://backend:8000/x", status, "Error", {}, io.BytesIO(body))


def test_it_calls_the_internal_route_with_a_fresh_service_token():
    opener = Recorder({"success": True, "data": {"application_id": 7, "criteria": []}})
    client = RecruitmentClient("http://backend:8000/", timeout=4, opener=opener)

    assert client.screening_input(7) == {"application_id": 7, "criteria": []}

    [(request, timeout)] = opener.requests
    assert request.full_url == "http://backend:8000/internal/v1/applications/7/screening-input"
    assert timeout == 4
    token = request.get_header("Authorization").removeprefix("Bearer ")
    claims = jwt.decode(token, signing_key().public_key, algorithms=["RS256"], audience="hr-recruitment")
    assert (claims["iss"], claims["sub"], claims["type"]) == ("screening", "screening", "service")

    client.screening_input(7)
    second = opener.requests[1][0].get_header("Authorization")
    assert second != request.get_header("Authorization")  # a new token (new jti) every call


@pytest.mark.parametrize("error, status, retryable", [
    (http_error(404), 404, False),                                         # no such application: retrying won't help
    (http_error(401, b'{"message": "Invalid or expired service token"}'), 401, False),
    (http_error(503, b"<html>"), 503, True),                               # Recruitment down behind something
    (urllib.error.URLError("connection refused"), None, True),             # not reachable at all
    (TimeoutError("timed out"), None, True),
])
def test_failures_say_whether_to_try_again(error, status, retryable):
    client = RecruitmentClient("http://backend:8000", timeout=1, opener=Recorder(error=error))
    with pytest.raises(RecruitmentError) as caught:
        client.screening_input(9)
    assert (caught.value.status, caught.value.retryable) == (status, retryable)
    if status == 404:
        assert "Application 9 not found" in str(caught.value)
