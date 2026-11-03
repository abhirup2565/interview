"""Job events other services (e.g. notifications) receive, inside an EventEnvelope.
Keep changes backwards compatible, or bump the envelope version."""

from pydantic import BaseModel

AGGREGATE_TYPE = "JOB"


class JobEventType:
    STATUS_CHANGED = "job.status_changed"


class JobStatusChanged(BaseModel):
    job_id: int
    job_code: str
    version: int
    title: str
    from_status: str | None  # None when the version was just created
    to_status: str
    changed_by: str | None
    reason: str | None
