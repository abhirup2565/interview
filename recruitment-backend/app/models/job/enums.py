from enum import StrEnum


class JobStatusCode(StrEnum):
    """Codes of the rows in job_statuses. They must match seed/job/01_job_statuses.sql."""

    DRAFT = "DRAFT"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    PUBLISHED = "PUBLISHED"
    ON_HOLD = "ON_HOLD"
    CANCELLED = "CANCELLED"
    ARCHIVED = "ARCHIVED"  # replaced by a newer published version


class WorkMode(StrEnum):
    REMOTE = "REMOTE"
    ONSITE = "ONSITE"
    HYBRID = "HYBRID"
