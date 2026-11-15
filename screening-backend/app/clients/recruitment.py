"""Calls the Recruitment service's /internal routes, as the Screening *service* (not as a person).

    Screening                                                    Recruitment
    service_token(): {iss: screening, sub: screening,
                      aud: hr-recruitment, type: service,  ──▶  GET /internal/v1/...
                      exp: now + 60 s}, signed with OUR        checks it with our public key,
                      private key (app/core/signing_key.py)    from our /.well-known/jwks.json

- A fresh token per call: it lives SERVICE_TOKEN_SECONDS (60 s), so a copied one is soon useless.
- Over the Docker network (http://backend:8000), never through the gateway: the gateway has no
  route to /internal.
- The call continues the current trace (traceparent header), so Tempo shows it under the
  screening's span, and Recruitment's span under it.
"""

import json
import logging
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from opentelemetry import propagate
from opentelemetry.trace import SpanKind

from app.core import telemetry
from app.core.config import settings
from app.core.signing_key import ALGORITHM, signing_key

logger = logging.getLogger(__name__)

SERVICE_TOKEN_TYPE = "service"


def service_token(now: datetime | None = None, audience: str | None = None) -> str:
    """A short-lived token saying "this is the Screening service", for one service only (`aud`:
    Recruitment unless another audience is given, e.g. comms_and_voice)."""
    now = now or datetime.now(timezone.utc)
    key = signing_key()
    claims = {
        "iss": settings.SERVICE_TOKEN_ISSUER,
        "sub": settings.SERVICE_TOKEN_ISSUER,
        "aud": audience or settings.RECRUITMENT_AUDIENCE,
        "type": SERVICE_TOKEN_TYPE,
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": now + timedelta(seconds=settings.SERVICE_TOKEN_SECONDS),
    }
    return jwt.encode(claims, key.private_key, algorithm=ALGORITHM, headers={"kid": key.kid})


class RecruitmentError(Exception):
    """A failed call. `status` is None when Recruitment couldn't be reached at all."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status

    @property
    def retryable(self) -> bool:
        """Worth trying again later: Recruitment down, overloaded or failing (not a 4xx answer)."""
        return self.status is None or self.status == 429 or self.status >= 500


class RecruitmentClient:
    peer = "recruitment"   # for spans and error messages
    audience = None        # the "aud" of our tokens: None = Recruitment's

    def __init__(self, base_url: str, timeout: float, opener: Callable[..., Any] = urllib.request.urlopen):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._open = opener  # tests pass a fake

    @classmethod
    def from_settings(cls) -> "RecruitmentClient":
        return cls(settings.RECRUITMENT_INTERNAL_URL, settings.RECRUITMENT_TIMEOUT_SECONDS)

    def screening_input(self, application_id: int) -> dict[str, Any]:
        """The application's job, resume criteria (with expected answers, weightages and the pass
        mark), the candidate's name and contacts (to redact), and the CV's storage key."""
        return self._get(f"/internal/v1/applications/{application_id}/screening-input")["data"]

    def call_input(self, application_id: int) -> dict[str, Any]:
        """The job's selection criteria (expected answers, weightages) and its questions: what a
        screening call's transcript is analysed against."""
        return self._get(f"/internal/v1/applications/{application_id}/call-input")["data"]

    def _get(self, path: str) -> dict[str, Any]:
        url = self.base_url + path
        with telemetry.tracer.start_as_current_span(
            f"GET {self.peer} " + path.rsplit("/", 1)[-1],
            kind=SpanKind.CLIENT,
            attributes={"http.request.method": "GET", "url.full": url, "peer.service": self.peer},
        ) as span:
            headers = {"Authorization": f"Bearer {service_token(audience=self.audience)}", "Accept": "application/json"}
            propagate.inject(headers)  # traceparent of this span
            request = urllib.request.Request(url, headers=headers, method="GET")
            try:
                with self._open(request, timeout=self.timeout) as response:
                    span.set_attribute("http.response.status_code", response.status)
                    return json.load(response)
            except urllib.error.HTTPError as exc:
                span.set_attribute("http.response.status_code", exc.code)
                message = _message(exc)
                raise RecruitmentError(f"{self.peer.capitalize()} answered {exc.code} for {path}: {message}", exc.code) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                raise RecruitmentError(f"{self.peer.capitalize()} could not be reached ({url}): {exc}") from exc


def _message(error: urllib.error.HTTPError) -> str:
    """The "message" of Recruitment's standard error body, if there is one."""
    try:
        return str(json.load(error).get("message") or error.reason)
    except Exception:
        return str(error.reason)
