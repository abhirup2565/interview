"""A screening call's analysis: what the candidate said in the call, against the job.

    call_analyses   one per call invitation (all its calls together: a candidate may have come
                    back to the same link): status, score, retry bookkeeping
    call_answers    one per selection criterion (scored by scoring.py, like a CV) and one per
                    question of the job's question group (the answer and a quote, no points)

The transcript itself stays in comms_and_voice: only the candidate's quotes backing each answer
are kept here. As with CV screenings, the job's criteria and expected answers are copied in, so
the result keeps showing what the call was judged against.
"""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Numeric, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.core.db_types import enum_column_type
from app.models.screening import CriterionOutcome, CriterionType


class CallAnalysisStatus(StrEnum):
    PENDING = "PENDING"              # waiting for the analyser (new, or retrying after an error)
    DONE = "DONE"                    # analysed and scored
    NO_TRANSCRIPT = "NO_TRANSCRIPT"  # the candidate said nothing: nothing to analyse
    NO_CRITERIA = "NO_CRITERIA"      # the job has neither selection criteria nor questions
    FAILED = "FAILED"                # gave up after the retries (or an error retrying can't fix)


class AnswerKind(StrEnum):
    CRITERION = "CRITERION"  # a selection criterion: scored
    QUESTION = "QUESTION"    # a question of the question group: the answer only


class CallAnalysis(AuditMixin, Base):
    __tablename__ = "call_analyses"
    __table_args__ = (CheckConstraint("score IS NULL OR score BETWEEN 0 AND 100", name="ck_call_analysis_score"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # comms_and_voice's invitation; Recruitment's application and job.
    invitation_id: Mapped[int] = mapped_column(unique=True)
    application_id: Mapped[int] = mapped_column(index=True)
    job_code: Mapped[str] = mapped_column(String(20), index=True)
    call_ids: Mapped[str] = mapped_column(String(255))  # comms_and_voice's call ids, e.g. "3,5"
    # False when the candidate stopped early and the link expired: the transcript has only part
    # of the answers, so unanswered criteria come out "not found".
    complete: Mapped[bool] = mapped_column(Boolean)
    end_reason: Mapped[str] = mapped_column(String(20))  # of the last call

    status: Mapped[CallAnalysisStatus] = mapped_column(
        enum_column_type(CallAnalysisStatus, name="ck_call_analysis_status"), index=True
    )
    # Out of 100, over all the job's selection criteria. Criteria a call can't settle (e.g. an
    # interview score) are "not found": a call score is one input for HR, not a verdict.
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), default=None)
    model: Mapped[str | None] = mapped_column(String(100), default=None)
    reason: Mapped[str | None] = mapped_column(String(500), default=None)  # why there's no score
    traceparent: Mapped[str | None] = mapped_column(String(100), default=None)

    attempts: Mapped[int] = mapped_column(SmallInteger, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime, default=None, index=True)
    last_error: Mapped[str | None] = mapped_column(String(1000), default=None)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    answers: Mapped[list["CallAnswer"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", passive_deletes=True, order_by="CallAnswer.id",
    )


class CallAnswer(AuditMixin, Base):
    """One criterion or question of one call analysis."""

    __tablename__ = "call_answers"
    __table_args__ = (
        UniqueConstraint("analysis_id", "kind", "item_id", name="uq_call_answer_item"),
        CheckConstraint("weightage IS NULL OR weightage BETWEEN 1 AND 100", name="ck_call_answer_weightage"),
        CheckConstraint("points IS NULL OR points BETWEEN 0 AND 100", name="ck_call_answer_points"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("call_analyses.id", ondelete="CASCADE"), index=True)
    kind: Mapped[AnswerKind] = mapped_column(enum_column_type(AnswerKind, name="ck_call_answer_kind"))
    item_id: Mapped[int] = mapped_column()  # selection_criteria_id or question_id
    question: Mapped[str] = mapped_column(String(500))

    # CRITERION only: what the job expected (copied from Recruitment's call input) and the outcome.
    type: Mapped[CriterionType | None] = mapped_column(enum_column_type(CriterionType, name="ck_call_answer_type"), default=None)
    expected_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    expected_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    expected_yes_no: Mapped[bool | None] = mapped_column(Boolean, default=None)
    expected_answer: Mapped[str | None] = mapped_column(String(255), default=None)
    weightage: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    outcome: Mapped[CriterionOutcome | None] = mapped_column(
        enum_column_type(CriterionOutcome, name="ck_call_answer_outcome"), default=None
    )
    points: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), default=None)
    note: Mapped[str | None] = mapped_column(String(255), default=None)

    # What the candidate said (both kinds)
    answer: Mapped[str | None] = mapped_column(String(255), default=None)  # a short summary, e.g. "7 years"
    evidence: Mapped[str | None] = mapped_column(Text, default=None)       # the candidate's exact words

    analysis: Mapped[CallAnalysis] = relationship(back_populates="answers")
