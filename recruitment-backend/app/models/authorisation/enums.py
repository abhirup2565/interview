from enum import StrEnum


class AuthorisationStatus(StrEnum):
    """Overall state of one approval run."""

    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class AuthorisationStepStatus(StrEnum):
    """State of one step in an approval run."""

    WAITING = "WAITING"  # a later step; not open for decisions yet
    PENDING = "PENDING"  # the current step
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"  # the run was cancelled or rejected before this step
