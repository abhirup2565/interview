"""A CV screening: one application's CV checked against its job's resume criteria.

    screenings          one per application: status, score, suggestion, retry bookkeeping
    screening_results   one per criterion: what the job expected (as it was when screened),
                        what the CV showed, the quote from the CV, and the points

The criteria and expected answers are copied in, not looked up later: the result must keep
showing what the CV was judged against, even if it's reread long after. The job version is
fixed once published, but this service can't see Recruitment's tables anyway.
"""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Numeric, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.core.db_types import enum_column_type


class ScreeningStatus(StrEnum):
    PENDING = "PENDING"        # waiting for the screener (new, or retrying after an error)
    DONE = "DONE"              # scored
    UNREADABLE = "UNREADABLE"  # the PDF has no text (e.g. a scanned image): nothing to read
    NO_CRITERIA = "NO_CRITERIA"  # the job has no resume criteria: nothing to screen against
    FAILED = "FAILED"          # gave up after the retries (or an error retrying can't fix)


class Suggestion(StrEnum):
    """What the screening suggests to HR. A person decides; nothing changes on its own."""

    PASS = "PASS"    # score >= the job's resume pass mark
    BELOW = "BELOW"  # under it


class CriterionType(StrEnum):
    """As in Recruitment (SelectionCriteriaType)."""

    WEIGHTED = "WEIGHTED"
    RANGE = "RANGE"
    YES_NO = "YES_NO"


class CriterionOutcome(StrEnum):
    MET = "MET"                    # full points
    PARTLY_MET = "PARTLY_MET"      # half points (weighted: shown, but not the expected specifics)
    NOT_MET = "NOT_MET"            # the CV shows it isn't met (e.g. below the range)
    NOT_FOUND = "NOT_FOUND"        # the CV doesn't say: 0 points, for a person to check
    NOT_REQUIRED = "NOT_REQUIRED"  # a yes/no expecting "no": shown for information, no points


class Screening(AuditMixin, Base):
    __tablename__ = "screenings"
    __table_args__ = (
        CheckConstraint("score IS NULL OR score BETWEEN 0 AND 100", name="ck_screening_score"),
        CheckConstraint("pass_mark IS NULL OR pass_mark BETWEEN 1 AND 100", name="ck_screening_pass_mark"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Recruitment's ids. One screening per application; screening it again replaces the result.
    application_id: Mapped[int] = mapped_column(unique=True)
    job_id: Mapped[int] = mapped_column(index=True)
    job_code: Mapped[str] = mapped_column(String(20), index=True)

    status: Mapped[ScreeningStatus] = mapped_column(
        enum_column_type(ScreeningStatus, name="ck_screening_status"), index=True
    )
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), default=None)  # out of 100
    pass_mark: Mapped[int | None] = mapped_column(SmallInteger, default=None)   # the job's, as used
    # None when the job has no pass mark (versions from before pass marks): the score only.
    suggestion: Mapped[Suggestion | None] = mapped_column(
        enum_column_type(Suggestion, name="ck_screening_suggestion"), default=None
    )
    model: Mapped[str | None] = mapped_column(String(100), default=None)  # which AI model read the CV
    # For HR: why there's no score (UNREADABLE, NO_CRITERIA, FAILED). Never contains CV text.
    reason: Mapped[str | None] = mapped_column(String(500), default=None)
    # The trace of the application.received message (W3C traceparent), so the screening, which
    # runs later in the screener loop, still joins the trace that started with the mail.
    traceparent: Mapped[str | None] = mapped_column(String(100), default=None)

    # Retries (the screener loop): when to try again, how often it has failed, and the last error.
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime, default=None, index=True)
    last_error: Mapped[str | None] = mapped_column(String(1000), default=None)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    results: Mapped[list["ScreeningResult"]] = relationship(
        back_populates="screening", cascade="all, delete-orphan", passive_deletes=True,
        order_by="ScreeningResult.id",
    )


class ScreeningResult(AuditMixin, Base):
    """One criterion of one screening."""

    __tablename__ = "screening_results"
    __table_args__ = (
        UniqueConstraint("screening_id", "resume_criteria_id", name="uq_screening_result_criterion"),
        CheckConstraint("weightage IS NULL OR weightage BETWEEN 1 AND 100", name="ck_screening_result_weightage"),
        CheckConstraint("points BETWEEN 0 AND 100", name="ck_screening_result_points"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    screening_id: Mapped[int] = mapped_column(ForeignKey("screenings.id", ondelete="CASCADE"), index=True)

    # What the job expected (copied from Recruitment's screening input)
    resume_criteria_id: Mapped[int] = mapped_column()
    category: Mapped[str] = mapped_column(String(100))
    question: Mapped[str] = mapped_column(String(500))
    type: Mapped[CriterionType] = mapped_column(enum_column_type(CriterionType, name="ck_screening_result_type"))
    expected_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    expected_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    expected_yes_no: Mapped[bool | None] = mapped_column(Boolean, default=None)
    expected_answer: Mapped[str | None] = mapped_column(String(255), default=None)
    weightage: Mapped[int | None] = mapped_column(SmallInteger, default=None)

    # What the CV showed
    outcome: Mapped[CriterionOutcome] = mapped_column(
        enum_column_type(CriterionOutcome, name="ck_screening_result_outcome")
    )
    found: Mapped[str | None] = mapped_column(String(255), default=None)  # e.g. "6 years", "yes", "PyTorch in a role"
    evidence: Mapped[str | None] = mapped_column(Text, default=None)       # the quote from the CV
    note: Mapped[str | None] = mapped_column(String(255), default=None)    # e.g. "above range (12)"
    points: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(0))

    screening: Mapped[Screening] = relationship(back_populates="results")
