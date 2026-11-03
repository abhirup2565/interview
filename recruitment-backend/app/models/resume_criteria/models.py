"""Resume shortlisting criteria: what a candidate's resume is checked against.

Criteria have a category and a type (WEIGHTED / RANGE / YES_NO, as selection
criteria) and are organised into ordered groups. A job picks a group and sets
its expected answer for each criterion in it (JobResumeCriteria).
"""

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.db_types import enum_column_type
from app.core.database import Base
from app.models.question_bank.enums import SelectionCriteriaType


class ResumeCriteriaCategory(AuditMixin, Base):
    """A heading for resume criteria, e.g. Education or Skills."""

    __tablename__ = "resume_criteria_categories"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(100), unique=True)


class ResumeCriteria(AuditMixin, Base):
    __tablename__ = "resume_criteria"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    question: Mapped[str] = mapped_column(String(500))
    type: Mapped[SelectionCriteriaType] = mapped_column(
        enum_column_type(SelectionCriteriaType, name="ck_resume_criteria_type")
    )
    # RESTRICT: a category that still has criteria can't be deleted.
    resume_criteria_category_id: Mapped[int] = mapped_column(
        ForeignKey("resume_criteria_categories.id", ondelete="RESTRICT"), index=True
    )

    category: Mapped[ResumeCriteriaCategory] = relationship()


class ResumeCriteriaGroupItem(AuditMixin, Base):
    """One criterion in a group, in display order."""

    __tablename__ = "resume_criteria_group_items"
    __table_args__ = (
        UniqueConstraint("resume_criteria_group_id", "resume_criteria_id", name="uq_resume_criteria_group_item"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Deleting a group removes its list (not the criteria).
    resume_criteria_group_id: Mapped[int] = mapped_column(
        ForeignKey("resume_criteria_groups.id", ondelete="CASCADE")
    )
    # RESTRICT: a criterion used by a group can't be deleted.
    resume_criteria_id: Mapped[int] = mapped_column(ForeignKey("resume_criteria.id", ondelete="RESTRICT"), index=True)
    sort_order: Mapped[int] = mapped_column(default=0)

    criteria: Mapped[ResumeCriteria] = relationship()


class ResumeCriteriaGroup(AuditMixin, Base):
    """A named, ordered set of resume criteria, e.g. BACKEND_RESUME, that a job can use."""

    __tablename__ = "resume_criteria_groups"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(String(255), default=None)

    items: Mapped[list[ResumeCriteriaGroupItem]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by=(ResumeCriteriaGroupItem.sort_order, ResumeCriteriaGroupItem.id),
    )
