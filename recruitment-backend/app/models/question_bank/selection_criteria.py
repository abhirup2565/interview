from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.audit_mixin import AuditMixin
from app.core.db_types import enum_column_type
from app.core.database import Base
from app.models.question_bank.enums import SelectionCriteriaType


class SelectionCriteria(AuditMixin, Base):
    """A reusable criterion candidates are judged on, e.g. "Years of Python".
    Each job picks criteria and sets its own expected answer for them."""

    __tablename__ = "selection_criteria"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    question: Mapped[str] = mapped_column(String(500))
    type: Mapped[SelectionCriteriaType] = mapped_column(enum_column_type(SelectionCriteriaType))
