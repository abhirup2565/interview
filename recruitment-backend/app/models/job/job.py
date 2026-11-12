from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, SmallInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.db_types import enum_column_type
from app.core.database import Base
from app.models.authorisation.authorisation_request import AuthorisationRequest
from app.models.authorisation.authorisation_template import AuthorisationTemplate
from app.models.job.enums import WorkMode
from app.models.job.job_authorisation_history import JobAuthorisationHistory
from app.models.job.job_question_answer import JobQuestionAnswer
from app.models.job.job_resume_criteria import JobResumeCriteria
from app.models.job.job_selection_criteria import JobSelectionCriteria
from app.models.job.job_status import JobStatus
from app.models.question_bank.question_group import QuestionGroup
from app.models.resume_criteria.models import ResumeCriteriaGroup


class Job(AuditMixin, Base):
    """One version of a job opening.

    Every version of a job shares `job_code`. Changing an approved job creates the
    next version, which goes through approval again; older versions stay as they were."""

    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("job_code", "version", name="uq_job_code_version"),
        CheckConstraint("version > 0", name="ck_job_version"),
        CheckConstraint("salary_min >= 0 AND salary_min <= salary_max", name="ck_job_salary"),
        CheckConstraint("vacancy > 0", name="ck_job_vacancy"),
        CheckConstraint("working_days BETWEEN 1 AND 7", name="ck_job_working_days"),
        # An on-site or hybrid job needs a location.
        CheckConstraint(
            "work_mode = 'REMOTE' OR (location IS NOT NULL AND location <> '')", name="ck_job_location"
        ),
        CheckConstraint(
            "resume_pass_mark IS NULL OR resume_pass_mark BETWEEN 1 AND 100", name="ck_job_resume_pass_mark"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_code: Mapped[str] = mapped_column(String(30), index=True)  # e.g. JOB-2026-0001
    version: Mapped[int] = mapped_column(default=1)
    title: Mapped[str] = mapped_column(String(150))
    jd_path: Mapped[str | None] = mapped_column(String(500), default=None)  # stored job description file
    salary_min: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    salary_max: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # RESTRICT on every lookup below: a row a job uses can't be deleted.
    job_status_id: Mapped[int] = mapped_column(ForeignKey("job_statuses.id", ondelete="RESTRICT"), index=True)
    vacancy: Mapped[int] = mapped_column()
    question_group_id: Mapped[int | None] = mapped_column(
        ForeignKey("question_groups.id", ondelete="RESTRICT"), default=None, index=True
    )
    # Resume shortlisting criteria; the job's expected answers are in job_resume_criteria.
    resume_criteria_group_id: Mapped[int | None] = mapped_column(
        ForeignKey("resume_criteria_groups.id", ondelete="RESTRICT"), default=None, index=True
    )
    # The resume score (out of 100) a CV needs to be suggested as PASS. Required, with the
    # resume criteria, before the job is sent for approval.
    resume_pass_mark: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    working_days: Mapped[int] = mapped_column(SmallInteger)  # per week
    work_mode: Mapped[WorkMode] = mapped_column(enum_column_type(WorkMode))
    location: Mapped[str | None] = mapped_column(String(150), default=None)
    # The approval chain this job must pass before it can be published.
    authorisation_template_id: Mapped[int] = mapped_column(
        ForeignKey("authorisation_templates.id", ondelete="RESTRICT"), index=True
    )
    # The latest approval run for this version; null until it is first submitted.
    # Every attempt is kept in job_authorisation_history.
    authorisation_request_id: Mapped[int | None] = mapped_column(
        ForeignKey("authorisation_requests.id", ondelete="RESTRICT"), default=None, unique=True
    )

    status: Mapped[JobStatus] = relationship()
    question_group: Mapped[QuestionGroup | None] = relationship()
    resume_criteria_group: Mapped[ResumeCriteriaGroup | None] = relationship()
    authorisation_template: Mapped[AuthorisationTemplate] = relationship()
    authorisation_request: Mapped[AuthorisationRequest | None] = relationship()
    selection_criteria: Mapped[list[JobSelectionCriteria]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by=JobSelectionCriteria.id
    )
    resume_criteria: Mapped[list[JobResumeCriteria]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by=JobResumeCriteria.id
    )
    # Not collected in the job flow any more (answers will come from elsewhere); kept for that later work.
    question_answers: Mapped[list[JobQuestionAnswer]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by=JobQuestionAnswer.id
    )
    authorisation_history: Mapped[list[JobAuthorisationHistory]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by=JobAuthorisationHistory.id
    )
