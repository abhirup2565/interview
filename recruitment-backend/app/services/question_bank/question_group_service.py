from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.job import Job
from app.models.question_bank import QuestionGroup, QuestionGroupQuestion
from app.services.authorisation.authoriser_group_service import normalize_code
from app.services.question_bank.question_service import QuestionService

UNSET: Any = object()


class QuestionGroupService:
    """Named, ordered sets of questions that jobs use."""

    def __init__(self, db: Session):
        self.db = db
        self.questions = QuestionService(db)

    def list_groups(self) -> list[QuestionGroup]:
        return list(self.db.scalars(select(QuestionGroup).order_by(QuestionGroup.code)))

    def get_group(self, group_id: int) -> QuestionGroup:
        group = self.db.get(QuestionGroup, group_id)
        if group is None:
            raise NotFoundException(f"Question group {group_id} not found")
        return group

    def question_ids(self, group_id: int) -> set[int]:
        return set(
            self.db.scalars(
                select(QuestionGroupQuestion.question_id).where(QuestionGroupQuestion.question_group_id == group_id)
            )
        )

    def create_group(self, code: str, description: str | None = None) -> QuestionGroup:
        code = self._code(code)
        self._ensure_code_free(code)
        group = QuestionGroup(code=code, description=description)
        group.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(group)
        return group

    def update_group(self, group_id: int, code: str | None = None, description: str | None = UNSET) -> QuestionGroup:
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
        """Delete the group and its question list. Blocked while a job uses it."""
        group = self.get_group(group_id)
        jobs = self.db.scalar(select(func.count()).select_from(Job).where(Job.question_group_id == group_id))
        if jobs:
            raise ConflictException(f"Question group {group.code} can't be deleted: used by {jobs} job version(s)")
        with transaction(self.db):
            self.db.delete(group)

    # ---------- Questions in a group ----------

    def add_question(self, group_id: int, question_id: int) -> QuestionGroupQuestion:
        """Add a question at the end of the group."""
        group = self.get_group(group_id)
        self.questions.get_question(question_id)
        if question_id in self.question_ids(group_id):
            raise ConflictException(f"Question {question_id} is already in {group.code}")
        last = self.db.scalar(
            select(func.max(QuestionGroupQuestion.sort_order)).where(QuestionGroupQuestion.question_group_id == group_id)
        )
        link = QuestionGroupQuestion(question_group_id=group_id, question_id=question_id, sort_order=(last or 0) + 1)
        link.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(link)
        self.db.refresh(group)
        return link

    def remove_question(self, group_id: int, question_id: int) -> None:
        group = self.get_group(group_id)
        link = next((q for q in group.questions if q.question_id == question_id), None)
        if link is None:
            raise NotFoundException(f"Question {question_id} is not in {group.code}")
        with transaction(self.db):
            self.db.delete(link)
        self.db.refresh(group)

    def reorder(self, group_id: int, question_ids: list[int]) -> QuestionGroup:
        """Set the order of the group's questions; the list must hold each of them exactly once."""
        group = self.get_group(group_id)
        current = {link.question_id: link for link in group.questions}
        if len(question_ids) != len(set(question_ids)) or set(question_ids) != set(current):
            raise BadRequestException(f"List every question of {group.code} exactly once")
        with transaction(self.db):
            for position, question_id in enumerate(question_ids, start=1):
                link = current[question_id]
                if link.sort_order != position:
                    link.sort_order = position
                    link.set_audit_mixin_on_update()
        self.db.refresh(group)
        return group

    # ---------- Helpers ----------

    @staticmethod
    def _code(code: str) -> str:
        code = normalize_code(code or "")
        if not code:
            raise BadRequestException("Code can't be empty")
        return code

    def _ensure_code_free(self, code: str, exclude_id: int | None = None) -> None:
        query = select(QuestionGroup.id).where(QuestionGroup.code == code)
        if exclude_id is not None:
            query = query.where(QuestionGroup.id != exclude_id)
        if self.db.scalar(query) is not None:
            raise ConflictException(f"Question group {code} already exists")
