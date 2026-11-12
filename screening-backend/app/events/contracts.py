"""The message format shared with other services (e.g. the notification service).

Every event travels in an EventEnvelope. Payloads hold plain data only (ids,
codes, comments), never database objects. Bump `version` when a payload
changes in a way existing readers wouldn't understand.
"""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

EVENT_SOURCE = "hr-recruitment"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class EventEnvelope(BaseModel):
    # Unique per event: receivers use it to ignore duplicates (delivery is at least once).
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: str  # e.g. "authorisation.approval_requested"
    version: int = 1
    occurred_at: datetime = Field(default_factory=_utc_now)
    source: str = EVENT_SOURCE
    payload: dict[str, Any]
    # W3C trace context ({"traceparent": "00-<trace id>-<span id>-01"}) of the request that
    # recorded the event. Whoever handles the event continues that trace, so one trace shows
    # the request *and* what its events caused, even in another service.
    trace_context: dict[str, str] | None = None
