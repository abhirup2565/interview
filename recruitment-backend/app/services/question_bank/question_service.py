from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import ConflictException, NotFoundException
from app.models.job import JobQuestionAnswer
from app.models.question_bank import Question, QuestionGroup, QuestionGroupQuestion
from app.services.question_bank.question_category_service import QuestionCategoryService, clean_text


class QuestionService:
    def __init__(self, db: Session):
        self.db = db
        self.categories = QuestionCategoryService(db)

    def list_questions(self, category_id: int | None = None, search: str | None = None) -> list[Question]:
        query = select(Question).order_by(Question.id)
        if category_id is not None:
            query = query.where(Question.question_category_id == category_id)
        if search and search.strip():
            query = query.where(Question.question.contains(search.strip()))
        return list(self.db.scalars(query))

    def get_question(self, question_id: int) -> Question:
        question = self.db.get(Question, question_id)
        if question is None:
            raise NotFoundException(f"Question {question_id} not found")
        return question

    def create_question(self, question: str, question_category_id: int) -> Question:
        self.categories.get_category(question_category_id)
        row = Question(question=clean_text(question, "Question"), question_category_id=question_category_id)
        row.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(row)
        return row

    def update_question(
        self, question_id: int, question: str | None = None, question_category_id: int | None = None
    ) -> Question:
        row = self.get_question(question_id)
        if question_category_id is not None:
            self.categories.get_category(question_category_id)
        with transaction(self.db):
            if question is not None:
                row.question = clean_text(question, "Question")
            if question_category_id is not None:
                row.question_category_id = question_category_id
            row.set_audit_mixin_on_update()
        self.db.refresh(row)
        return row

    def delete_question(self, question_id: int) -> None:
        """Blocked while the question is in a group or a job has answered it."""
        row = self.get_question(question_id)
        groups = list(
            self.db.scalars(
                select(QuestionGroup.code)
                .join(QuestionGroupQuestion, QuestionGroupQuestion.question_group_id == QuestionGroup.id)
                .where(QuestionGroupQuestion.question_id == question_id)
                .order_by(QuestionGroup.code)
            )
        )
        if groups:
            raise ConflictException(f"Question {row.id} can't be deleted: used in group {', '.join(groups)}")
        answers = self.db.scalar(
            select(func.count()).select_from(JobQuestionAnswer).where(JobQuestionAnswer.question_id == question_id)
        )
        if answers:
            raise ConflictException(f"Question {row.id} can't be deleted: answered by {answers} job(s)")
        with transaction(self.db):
            self.db.delete(row)
