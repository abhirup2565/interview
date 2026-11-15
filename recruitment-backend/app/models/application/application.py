from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, SmallInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.candidate.candidate import Candidate
from app.models.job.job import Job


class ApplicationStatusCode(StrEnum):
    """Codes of the rows in application_statuses (seed/application/01_application_statuses.sql).
    Only RECEIVED for now; screening, shortlisting and HR decisions add more (with a state pattern
    like the job's)."""

    RECEIVED = "RECEIVED"


class ApplicationStatus(AuditMixin, Base):
    """Lookup of application states. Rows are seeded; code matches ApplicationStatusCode."""

    __tablename__ = "application_statuses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(50))


class Application(AuditMixin, Base):
    """A candidate applying to one job.

    One per candidate and job *code*: applying again (even to a newer version of the job) is a
    duplicate. `job_id` is the published version that was live when the mail arrived."""

    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("candidate_id", "job_code", name="uq_application_candidate_job"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # RESTRICT: a candidate or job with applications can't be deleted.
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="RESTRICT"), index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="RESTRICT"), index=True)
    job_code: Mapped[str] = mapped_column(String(20), index=True)
    application_status_id: Mapped[int] = mapped_column(ForeignKey("application_statuses.id", ondelete="RESTRICT"))

    # The resume, stored by the Notification service in the shared documents folder.
    cv_key: Mapped[str] = mapped_column(String(255))
    cv_filename: Mapped[str] = mapped_column(String(255))
    # The Notification service's record of the mail it came from (one application per mail).
    inbound_email_id: Mapped[int] = mapped_column(unique=True)
    received_at: Mapped[datetime] = mapped_column(DateTime)

    # The CV screening's outcome, from the Screening service (screening.completed). A summary, to
    # sort and filter by here; the per-criterion detail stays in Screening's API. Empty until the
    # first screening is done. A suggestion only: nothing changes the application's status.
    screening_status: Mapped[str | None] = mapped_column(String(20), default=None)  # DONE, UNREADABLE, NO_CRITERIA, FAILED
    screening_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), default=None, index=True)  # out of 100
    screening_pass_mark: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    screening_suggestion: Mapped[str | None] = mapped_column(String(10), default=None)  # PASS / BELOW
    screened_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)  # when Screening finished it

    # The screening call's analysis, from the Screening service (call_analysis.completed). The
    # same idea: a summary here; the answers, quotes and transcript stay in Screening and
    # comms_and_voice. Empty until a call has been analysed.
    call_status: Mapped[str | None] = mapped_column(String(20), default=None)  # DONE, NO_TRANSCRIPT, NO_CRITERIA, FAILED
    call_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), default=None, index=True)  # out of 100
    call_complete: Mapped[bool | None] = mapped_column(Boolean, default=None)  # False: the candidate stopped early
    call_analysed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    candidate: Mapped[Candidate] = relationship(back_populates="applications")
    job: Mapped[Job] = relationship()
    status: Mapped[ApplicationStatus] = relationship()
