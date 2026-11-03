from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.job.expected_answer import ExpectedAnswerMixin, expected_answer_constraints
from app.models.resume_criteria.models import ResumeCriteria


class JobResumeCriteria(ExpectedAnswerMixin, AuditMixin, Base):
    """What a job version expects for one criterion of its resume criteria group
    (see ExpectedAnswerMixin for which fields each type uses)."""

    __tablename__ = "job_resume_criteria"
    __table_args__ = (
        UniqueConstraint("job_id", "resume_criteria_id", name="uq_job_resume_criteria"),
        *expected_answer_constraints("job_resume"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Deleting a job version removes its settings.
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    # RESTRICT: a criterion a job uses can't be deleted.
    resume_criteria_id: Mapped[int] = mapped_column(ForeignKey("resume_criteria.id", ondelete="RESTRICT"), index=True)

    resume_criteria: Mapped[ResumeCriteria] = relationship()
