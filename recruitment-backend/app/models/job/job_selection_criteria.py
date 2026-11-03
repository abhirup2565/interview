from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.job.expected_answer import ExpectedAnswerMixin, expected_answer_constraints
from app.models.question_bank.selection_criteria import SelectionCriteria


class JobSelectionCriteria(ExpectedAnswerMixin, AuditMixin, Base):
    """A criterion chosen for one job version, with the answer the job expects
    (see ExpectedAnswerMixin for which fields each type uses). The service also
    checks that a job's weightages add up to 100."""

    __tablename__ = "job_selection_criteria"
    __table_args__ = (
        UniqueConstraint("job_id", "selection_criteria_id", name="uq_job_selection_criteria"),
        *expected_answer_constraints("job_criteria"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Deleting a job version removes its criteria.
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    # RESTRICT: a criterion used by a job can't be deleted.
    selection_criteria_id: Mapped[int] = mapped_column(
        ForeignKey("selection_criteria.id", ondelete="RESTRICT"), index=True
    )

    selection_criteria: Mapped[SelectionCriteria] = relationship()
