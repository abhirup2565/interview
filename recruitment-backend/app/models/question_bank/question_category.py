from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.audit_mixin import AuditMixin
from app.core.database import Base


class QuestionCategory(AuditMixin, Base):
    """A heading for questions, e.g. Experience or Location."""

    __tablename__ = "question_categories"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(100), unique=True)
