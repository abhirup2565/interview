from sqlalchemy import ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.question_bank.question import Question


class JobQuestionAnswer(AuditMixin, Base):
    """The job's answer to one question of its question group.
    (The service checks the question is in the job's group.)"""

    __tablename__ = "job_question_answers"
    __table_args__ = (UniqueConstraint("job_id", "question_id", name="uq_job_question_answer"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Deleting a job version removes its answers.
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    # RESTRICT: an answered question can't be deleted.
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="RESTRICT"), index=True)
    answer: Mapped[str] = mapped_column(Text)

    question: Mapped[Question] = relationship()
