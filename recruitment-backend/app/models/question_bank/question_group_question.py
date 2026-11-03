from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.question_bank.question import Question


class QuestionGroupQuestion(AuditMixin, Base):
    """One question in a question group, in display order."""

    __tablename__ = "question_group_questions"
    __table_args__ = (
        UniqueConstraint("question_group_id", "question_id", name="uq_question_group_question"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Deleting a group removes its question list (not the questions).
    question_group_id: Mapped[int] = mapped_column(ForeignKey("question_groups.id", ondelete="CASCADE"))
    # RESTRICT: a question used by a group can't be deleted.
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="RESTRICT"), index=True)
    sort_order: Mapped[int] = mapped_column(default=0)

    question: Mapped[Question] = relationship()
