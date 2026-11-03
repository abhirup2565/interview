from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.question_bank.question_category import QuestionCategory


class Question(AuditMixin, Base):
    """A question in the question bank. Groups of questions are attached to jobs."""

    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    question: Mapped[str] = mapped_column(String(500))
    # RESTRICT: a category that still has questions can't be deleted.
    question_category_id: Mapped[int] = mapped_column(
        ForeignKey("question_categories.id", ondelete="RESTRICT"), index=True
    )

    category: Mapped[QuestionCategory] = relationship()
