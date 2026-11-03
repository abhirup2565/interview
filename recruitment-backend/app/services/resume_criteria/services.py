"""Resume shortlisting criteria: categories, criteria and ordered groups."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.job import Job, JobResumeCriteria
from app.models.question_bank import SelectionCriteriaType
from app.models.resume_criteria import (
    ResumeCriteria,
    ResumeCriteriaCategory,
    ResumeCriteriaGroup,
    ResumeCriteriaGroupItem,
)
from app.services.authorisation.authoriser_group_service import normalize_code
from app.services.question_bank.question_category_service import clean_text

UNSET: Any = object()


class ResumeCriteriaCategoryService:
    def __init__(self, db: Session):
        self.db = db

    def list_categories(self) -> list[ResumeCriteriaCategory]:
        return list(self.db.scalars(select(ResumeCriteriaCategory).order_by(ResumeCriteriaCategory.category)))

    def get_category(self, category_id: int) -> ResumeCriteriaCategory:
        row = self.db.get(ResumeCriteriaCategory, category_id)
        if row is None:
            raise NotFoundException(f"Resume criteria category {category_id} not found")
        return row

    def create_category(self, category: str) -> ResumeCriteriaCategory:
        name = clean_text(category, "Category")
        self._ensure_free(name)
        row = ResumeCriteriaCategory(category=name)
        row.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(row)
        return row

    def update_category(self, category_id: int, category: str) -> ResumeCriteriaCategory:
        row = self.get_category(category_id)
        name = clean_text(category, "Category")
        self._ensure_free(name, exclude_id=category_id)
        with transaction(self.db):
            row.category = name
            row.set_audit_mixin_on_update()
        return row

    def delete_category(self, category_id: int) -> None:
        row = self.get_category(category_id)
        count = self.db.scalar(
            select(func.count())
            .select_from(ResumeCriteria)
            .where(ResumeCriteria.resume_criteria_category_id == category_id)
        )
        if count:
            raise ConflictException(f"Category {row.category} can't be deleted: it has {count} criteria")
        with transaction(self.db):
            self.db.delete(row)

    def _ensure_free(self, name: str, exclude_id: int | None = None) -> None:
        query = select(ResumeCriteriaCategory.id).where(ResumeCriteriaCategory.category == name)
        if exclude_id is not None:
            query = query.where(ResumeCriteriaCategory.id != exclude_id)
        if self.db.scalar(query) is not None:
            raise ConflictException(f"Category {name} already exists")


class ResumeCriteriaService:
    def __init__(self, db: Session):
        self.db = db
        self.categories = ResumeCriteriaCategoryService(db)

    def list_criteria(
        self,
        category_id: int | None = None,
        type: SelectionCriteriaType | None = None,
        search: str | None = None,
    ) -> list[ResumeCriteria]:
        query = select(ResumeCriteria).order_by(ResumeCriteria.id)
        if category_id is not None:
            query = query.where(ResumeCriteria.resume_criteria_category_id == category_id)
        if type is not None:
            query = query.where(ResumeCriteria.type == type)
        if search and search.strip():
            query = query.where(ResumeCriteria.question.contains(search.strip()))
        return list(self.db.scalars(query))

    def get_criteria(self, criteria_id: int) -> ResumeCriteria:
        row = self.db.get(ResumeCriteria, criteria_id)
        if row is None:
            raise NotFoundException(f"Resume criterion {criteria_id} not found")
        return row

    def create_criteria(
        self, question: str, type: SelectionCriteriaType, resume_criteria_category_id: int
    ) -> ResumeCriteria:
        self.categories.get_category(resume_criteria_category_id)
        row = ResumeCriteria(
            question=clean_text(question, "Criterion"),
            type=SelectionCriteriaType(type),
            resume_criteria_category_id=resume_criteria_category_id,
        )
        row.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(row)
        return row

    def update_criteria(
        self,
        criteria_id: int,
        question: str | None = None,
        type: SelectionCriteriaType | None = None,
        resume_criteria_category_id: int | None = None,
    ) -> ResumeCriteria:
        """The type can't change once a job uses the criterion: its expected answers depend on it."""
        row = self.get_criteria(criteria_id)
        if type is not None and SelectionCriteriaType(type) != row.type:
            used = self._job_count(criteria_id)
            if used:
                raise ConflictException(f"The type can't change: {used} job version(s) use this criterion")
        if resume_criteria_category_id is not None:
            self.categories.get_category(resume_criteria_category_id)
        with transaction(self.db):
            if question is not None:
                row.question = clean_text(question, "Criterion")
            if type is not None:
                row.type = SelectionCriteriaType(type)
            if resume_criteria_category_id is not None:
                row.resume_criteria_category_id = resume_criteria_category_id
            row.set_audit_mixin_on_update()
        self.db.refresh(row)
        return row

    def delete_criteria(self, criteria_id: int) -> None:
        """Blocked while the criterion is in a group or a job uses it."""
        row = self.get_criteria(criteria_id)
        groups = list(
            self.db.scalars(
                select(ResumeCriteriaGroup.code)
                .join(ResumeCriteriaGroupItem, ResumeCriteriaGroupItem.resume_criteria_group_id == ResumeCriteriaGroup.id)
                .where(ResumeCriteriaGroupItem.resume_criteria_id == criteria_id)
                .order_by(ResumeCriteriaGroup.code)
            )
        )
        if groups:
            raise ConflictException(f"Criterion {row.id} can't be deleted: used in group {', '.join(groups)}")
        used = self._job_count(criteria_id)
        if used:
            raise ConflictException(f"Criterion {row.id} can't be deleted: used by {used} job version(s)")
        with transaction(self.db):
            self.db.delete(row)

    def _job_count(self, criteria_id: int) -> int:
        return self.db.scalar(
            select(func.count()).select_from(JobResumeCriteria).where(JobResumeCriteria.resume_criteria_id == criteria_id)
        ) or 0


class ResumeCriteriaGroupService:
    """Named, ordered sets of resume criteria that jobs use."""

    def __init__(self, db: Session):
        self.db = db
        self.criteria = ResumeCriteriaService(db)

    def list_groups(self) -> list[ResumeCriteriaGroup]:
        return list(self.db.scalars(select(ResumeCriteriaGroup).order_by(ResumeCriteriaGroup.code)))

    def get_group(self, group_id: int) -> ResumeCriteriaGroup:
        group = self.db.get(ResumeCriteriaGroup, group_id)
        if group is None:
            raise NotFoundException(f"Resume criteria group {group_id} not found")
        return group

    def criteria_ids(self, group_id: int) -> list[int]:
        """The group's criteria, in order."""
        return list(
            self.db.scalars(
                select(ResumeCriteriaGroupItem.resume_criteria_id)
                .where(ResumeCriteriaGroupItem.resume_criteria_group_id == group_id)
                .order_by(ResumeCriteriaGroupItem.sort_order, ResumeCriteriaGroupItem.id)
            )
        )

    def create_group(self, code: str, description: str | None = None) -> ResumeCriteriaGroup:
        code = self._code(code)
        self._ensure_code_free(code)
        group = ResumeCriteriaGroup(code=code, description=description)
        group.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(group)
        return group

    def update_group(
        self, group_id: int, code: str | None = None, description: str | None = UNSET
    ) -> ResumeCriteriaGroup:
        group = self.get_group(group_id)
        if code is not None:
            code = self._code(code)
            if code != group.code:
                self._ensure_code_free(code, exclude_id=group_id)
        with transaction(self.db):
            if code is not None:
                group.code = code
            if description is not UNSET:
                group.description = description
            group.set_audit_mixin_on_update()
        return group

    def delete_group(self, group_id: int) -> None:
        group = self.get_group(group_id)
        jobs = self.db.scalar(select(func.count()).select_from(Job).where(Job.resume_criteria_group_id == group_id))
        if jobs:
            raise ConflictException(f"Resume criteria group {group.code} can't be deleted: used by {jobs} job version(s)")
        with transaction(self.db):
            self.db.delete(group)

    # ---------- Criteria in a group ----------

    def add_criteria(self, group_id: int, criteria_id: int) -> ResumeCriteriaGroupItem:
        """Add a criterion at the end of the group."""
        group = self.get_group(group_id)
        self.criteria.get_criteria(criteria_id)
        if criteria_id in self.criteria_ids(group_id):
            raise ConflictException(f"Criterion {criteria_id} is already in {group.code}")
        last = self.db.scalar(
            select(func.max(ResumeCriteriaGroupItem.sort_order)).where(
                ResumeCriteriaGroupItem.resume_criteria_group_id == group_id
            )
        )
        item = ResumeCriteriaGroupItem(
            resume_criteria_group_id=group_id, resume_criteria_id=criteria_id, sort_order=(last or 0) + 1
        )
        item.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(item)
        self.db.refresh(group)
        return item

    def remove_criteria(self, group_id: int, criteria_id: int) -> None:
        group = self.get_group(group_id)
        item = next((i for i in group.items if i.resume_criteria_id == criteria_id), None)
        if item is None:
            raise NotFoundException(f"Criterion {criteria_id} is not in {group.code}")
        with transaction(self.db):
            self.db.delete(item)
        self.db.refresh(group)

    def reorder(self, group_id: int, criteria_ids: list[int]) -> ResumeCriteriaGroup:
        """Set the order; the list must hold each of the group's criteria exactly once."""
        group = self.get_group(group_id)
        current = {item.resume_criteria_id: item for item in group.items}
        if len(criteria_ids) != len(set(criteria_ids)) or set(criteria_ids) != set(current):
            raise BadRequestException(f"List every criterion of {group.code} exactly once")
        with transaction(self.db):
            for position, criteria_id in enumerate(criteria_ids, start=1):
                item = current[criteria_id]
                if item.sort_order != position:
                    item.sort_order = position
                    item.set_audit_mixin_on_update()
        self.db.refresh(group)
        return group

    @staticmethod
    def _code(code: str) -> str:
        code = normalize_code(code or "")
        if not code:
            raise BadRequestException("Code can't be empty")
        return code

    def _ensure_code_free(self, code: str, exclude_id: int | None = None) -> None:
        query = select(ResumeCriteriaGroup.id).where(ResumeCriteriaGroup.code == code)
        if exclude_id is not None:
            query = query.where(ResumeCriteriaGroup.id != exclude_id)
        if self.db.scalar(query) is not None:
            raise ConflictException(f"Resume criteria group {code} already exists")
