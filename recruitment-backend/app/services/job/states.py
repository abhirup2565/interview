"""Job lifecycle, using the state pattern.

Each status has a state class. A state overrides only the actions it allows;
every other action raises. JobService locks the job, then asks its state:

    state_for(job).submit(ctx)

    DRAFT ──submit──► PENDING_APPROVAL ──approved──► APPROVED ──publish──► PUBLISHED ⇄ ON_HOLD
      ▲                    │ rejected / withdrawn                              │
      └────────────────────┘                     (older live version ──► ARCHIVED)
    Any open status ──cancel──► CANCELLED.  APPROVED/PUBLISHED/ON_HOLD ──new version──► a new DRAFT.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from opentelemetry import trace
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit_mixin import utc_now
from app.core.context import get_current_employee_id
from app.core.exceptions import BadRequestException
from app.core.metrics import JOB_STATUS_CHANGES
from app.core.telemetry import set_span_attributes
from app.events import record_event
from app.models.authorisation import AuthorisationStatus
from app.models.job import Job, JobAuthorisationHistory, JobStatus, JobStatusCode
from app.services.authorisation.authorisation_request_service import AuthorisationRequestService
from app.services.job.events import AGGREGATE_TYPE, JobEventType, JobStatusChanged
from app.services.job.job_status_service import JobStatusService

ENTITY_TYPE = "JOB"  # entity_type of the job's approval requests

logger = logging.getLogger(__name__)


@dataclass
class JobContext:
    """What a state needs to act on one locked job."""

    db: Session
    job: Job
    requests: AuthorisationRequestService
    statuses: JobStatusService
    # Builds the next version of a job (supplied by JobService).
    copy_to_new_version: Callable[[Job], Job] | None = field(repr=False, default=None)

    def change_status(self, to: JobStatusCode, reason: str | None = None, job: Job | None = None) -> None:
        """Move a job (this one by default) to another status and record the event."""
        job = job or self.job
        before = job.status.code if job.status is not None else None
        status: JobStatus = self.statuses.get_by_code(to)
        job.job_status_id = status.id
        job.status = status
        job.set_audit_mixin_on_update()
        record_job_event(self.db, job, before, reason)

    def current_history(self) -> JobAuthorisationHistory | None:
        """The history row of the job's latest approval request."""
        if self.job.authorisation_request_id is None:
            return None
        return self.db.scalar(
            select(JobAuthorisationHistory).where(
                JobAuthorisationHistory.authorisation_request_id == self.job.authorisation_request_id
            )
        )

    def close_history(
        self, outcome: AuthorisationStatus, comment: str | None = None, completed_at: datetime | None = None
    ) -> None:
        history = self.current_history()
        if history is not None and history.outcome == AuthorisationStatus.PENDING:
            history.outcome = outcome
            history.outcome_comment = comment[:1000] if comment else None
            history.completed_at = completed_at or utc_now()
            history.set_audit_mixin_on_update()


def record_job_event(db: Session, job: Job, before: str | None, reason: str | None = None) -> None:
    record_event(
        db,
        JobEventType.STATUS_CHANGED,
        AGGREGATE_TYPE,
        job.id,
        JobStatusChanged(
            job_id=job.id,
            job_code=job.job_code,
            version=job.version,
            title=job.title,
            from_status=before,
            to_status=job.status.code,
            changed_by=get_current_employee_id(),
            reason=reason,
        ),
    )
    JOB_STATUS_CHANGES.labels(before or "NEW", job.status.code).inc()
    # Trace: the job on the current span (e.g. job.publish), and the change as a span event
    # (a timestamped mark inside the span).
    set_span_attributes(**{"job.id": job.id, "job.code": job.job_code, "job.version": job.version})
    trace.get_current_span().add_event(
        "job.status_changed", {"from_status": before or "NEW", "to_status": job.status.code}
    )
    # Written inside the transaction: if it rolls back, the change didn't happen (the error is logged too).
    logger.info(
        "Job %s v%s: %s -> %s",
        job.job_code,
        job.version,
        before or "new",
        job.status.code,
        extra={"event": "job_status_changed", "job_code": job.job_code, "job_version": job.version,
               "from_status": before, "to_status": job.status.code},
    )


# ---------- States ----------


# Actions a user can take (the on_request_* hooks come from the approval observer).
USER_ACTIONS = ("edit", "submit", "withdraw", "publish", "hold", "resume", "cancel", "create_new_version")


class JobState:
    """Base state: every action is refused. Subclasses override what they allow."""

    code: JobStatusCode
    is_editable = False

    def allowed_actions(self) -> list[str]:
        """The user actions this state allows: the ones its class overrides."""
        return [name for name in USER_ACTIONS if getattr(type(self), name) is not getattr(JobState, name)]

    def _refuse(self, action: str):
        label = self.code.value.replace("_", " ").lower()
        raise BadRequestException(f"Can't {action} a job that is {label}")

    def edit(self, ctx: JobContext) -> None:
        """Guard for changing fields, criteria, answers or the JD."""
        self._refuse("edit")

    def submit(self, ctx: JobContext) -> None:
        self._refuse("submit")

    def on_request_approved(self, ctx: JobContext, completed_at: datetime | None) -> None:
        self._refuse("approve")

    def on_request_rejected(
        self, ctx: JobContext, outcome: AuthorisationStatus, comment: str | None, completed_at: datetime | None
    ) -> None:
        self._refuse("reject")

    def withdraw(self, ctx: JobContext, reason: str | None) -> None:
        self._refuse("withdraw")

    def publish(self, ctx: JobContext) -> None:
        self._refuse("publish")

    def hold(self, ctx: JobContext, reason: str | None) -> None:
        self._refuse("hold")

    def resume(self, ctx: JobContext) -> None:
        self._refuse("resume")

    def cancel(self, ctx: JobContext, reason: str | None) -> None:
        self._refuse("cancel")

    def create_new_version(self, ctx: JobContext) -> Job:
        self._refuse("create a new version of")


class _Cancellable(JobState):
    def cancel(self, ctx: JobContext, reason: str | None) -> None:
        ctx.change_status(JobStatusCode.CANCELLED, reason)


class _Versionable(_Cancellable):
    """An approved job: changing it means making the next version."""

    def create_new_version(self, ctx: JobContext) -> Job:
        if ctx.copy_to_new_version is None:
            raise RuntimeError("JobContext.copy_to_new_version is not set")
        return ctx.copy_to_new_version(ctx.job)


class DraftState(_Cancellable):
    code = JobStatusCode.DRAFT
    is_editable = True

    def edit(self, ctx: JobContext) -> None:
        return None

    def submit(self, ctx: JobContext) -> None:
        job = ctx.job
        request = ctx.requests.add_request(job.authorisation_template.code, ENTITY_TYPE, job.id)
        job.authorisation_request_id = request.id
        history = JobAuthorisationHistory(job_id=job.id, authorisation_request_id=request.id)
        history.set_audit_mixin_on_create()
        ctx.db.add(history)
        ctx.change_status(JobStatusCode.PENDING_APPROVAL)


class PendingApprovalState(JobState):
    code = JobStatusCode.PENDING_APPROVAL

    def on_request_approved(self, ctx: JobContext, completed_at: datetime | None) -> None:
        ctx.close_history(AuthorisationStatus.APPROVED, completed_at=completed_at)
        ctx.change_status(JobStatusCode.APPROVED)

    def on_request_rejected(
        self, ctx: JobContext, outcome: AuthorisationStatus, comment: str | None, completed_at: datetime | None
    ) -> None:
        # Back to draft: HR fixes the job and submits again.
        ctx.close_history(outcome, comment, completed_at)
        ctx.change_status(JobStatusCode.DRAFT, comment)

    def withdraw(self, ctx: JobContext, reason: str | None) -> None:
        self._cancel_request(ctx, reason)
        ctx.change_status(JobStatusCode.DRAFT, reason)

    def cancel(self, ctx: JobContext, reason: str | None) -> None:
        self._cancel_request(ctx, reason)
        ctx.change_status(JobStatusCode.CANCELLED, reason)

    @staticmethod
    def _cancel_request(ctx: JobContext, reason: str | None) -> None:
        # Closing the history here means the request_cancelled event finds nothing to do.
        request = ctx.requests.add_cancellation(ctx.job.authorisation_request_id, reason)
        ctx.close_history(AuthorisationStatus.CANCELLED, reason, request.completed_at)


class ApprovedState(_Versionable):
    code = JobStatusCode.APPROVED

    def publish(self, ctx: JobContext) -> None:
        # Only one version is live: the one it replaces is archived.
        live = ctx.db.scalars(
            select(Job)
            .join(JobStatus, JobStatus.id == Job.job_status_id)
            .where(
                Job.job_code == ctx.job.job_code,
                Job.id != ctx.job.id,
                JobStatus.code.in_([JobStatusCode.PUBLISHED.value, JobStatusCode.ON_HOLD.value]),
            )
            .with_for_update()
        ).all()
        for older in live:
            ctx.change_status(JobStatusCode.ARCHIVED, f"Replaced by version {ctx.job.version}", job=older)
        ctx.change_status(JobStatusCode.PUBLISHED)


class PublishedState(_Versionable):
    code = JobStatusCode.PUBLISHED

    def hold(self, ctx: JobContext, reason: str | None) -> None:
        ctx.change_status(JobStatusCode.ON_HOLD, reason)


class OnHoldState(_Versionable):
    code = JobStatusCode.ON_HOLD

    def resume(self, ctx: JobContext) -> None:
        ctx.change_status(JobStatusCode.PUBLISHED)


class CancelledState(JobState):
    code = JobStatusCode.CANCELLED


class ArchivedState(JobState):
    code = JobStatusCode.ARCHIVED


_STATES: dict[str, JobState] = {
    state.code.value: state
    for state in (
        DraftState(),
        PendingApprovalState(),
        ApprovedState(),
        PublishedState(),
        OnHoldState(),
        CancelledState(),
        ArchivedState(),
    )
}


def state_for(job: Job) -> JobState:
    """The state object for the job's current status (states hold no data, so they are shared)."""
    try:
        return _STATES[job.status.code]
    except KeyError:
        raise BadRequestException(f"Unknown job status {job.status.code}") from None
