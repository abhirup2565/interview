from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import ConflictException, NotFoundException
from app.models.job import JobSelectionCriteria
from app.models.question_bank import SelectionCriteria, SelectionCriteriaType
from app.services.question_bank.question_category_service import clean_text


class SelectionCriteriaService:
    def __init__(self, db: Session):
        self.db = db

    def list_criteria(self, type: SelectionCriteriaType | None = None) -> list[SelectionCriteria]:
        query = select(SelectionCriteria).order_by(SelectionCriteria.id)
        if type is not None:
            query = query.where(SelectionCriteria.type == type)
        return list(self.db.scalars(query))

    def get_criteria(self, criteria_id: int) -> SelectionCriteria:
        row = self.db.get(SelectionCriteria, criteria_id)
        if row is None:
            raise NotFoundException(f"Selection criteria {criteria_id} not found")
        return row

    def create_criteria(self, question: str, type: SelectionCriteriaType) -> SelectionCriteria:
        row = SelectionCriteria(question=clean_text(question, "Question"), type=SelectionCriteriaType(type))
        row.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(row)
        return row

    def update_criteria(
        self, criteria_id: int, question: str | None = None, type: SelectionCriteriaType | None = None
    ) -> SelectionCriteria:
        """The type can't change once a job uses the criterion: its expected answers depend on it."""
        row = self.get_criteria(criteria_id)
        if type is not None and SelectionCriteriaType(type) != row.type:
            used = self._job_count(criteria_id)
            if used:
                raise ConflictException(f"The type can't change: {used} job version(s) use this criterion")
        with transaction(self.db):
            if question is not None:
                row.question = clean_text(question, "Question")
            if type is not None:
                row.type = SelectionCriteriaType(type)
            row.set_audit_mixin_on_update()
        return row

    def delete_criteria(self, criteria_id: int) -> None:
        row = self.get_criteria(criteria_id)
        used = self._job_count(criteria_id)
        if used:
            raise ConflictException(f"Criterion {row.id} can't be deleted: used by {used} job version(s)")
        with transaction(self.db):
            self.db.delete(row)

    def _job_count(self, criteria_id: int) -> int:
        return self.db.scalar(
            select(func.count())
            .select_from(JobSelectionCriteria)
            .where(JobSelectionCriteria.selection_criteria_id == criteria_id)
        ) or 0
