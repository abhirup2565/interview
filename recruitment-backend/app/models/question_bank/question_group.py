from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.question_bank.question_group_question import QuestionGroupQuestion


class QuestionGroup(AuditMixin, Base):
    """A named set of questions, e.g. BACKEND_SCREENING, that a job can use."""

    __tablename__ = "question_groups"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(String(255), default=None)

    questions: Mapped[list[QuestionGroupQuestion]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by=(QuestionGroupQuestion.sort_order, QuestionGroupQuestion.id),
    )
