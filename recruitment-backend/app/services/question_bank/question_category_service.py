from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import transaction
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.question_bank import Question, QuestionCategory


def clean_text(value: str, label: str) -> str:
    value = (value or "").strip()
    if not value:
        raise BadRequestException(f"{label} can't be empty")
    return value


class QuestionCategoryService:
    def __init__(self, db: Session):
        self.db = db

    def list_categories(self) -> list[QuestionCategory]:
        return list(self.db.scalars(select(QuestionCategory).order_by(QuestionCategory.category)))

    def get_category(self, category_id: int) -> QuestionCategory:
        category = self.db.get(QuestionCategory, category_id)
        if category is None:
            raise NotFoundException(f"Question category {category_id} not found")
        return category

    def create_category(self, category: str) -> QuestionCategory:
        name = clean_text(category, "Category")
        self._ensure_free(name)
        row = QuestionCategory(category=name)
        row.set_audit_mixin_on_create()
        with transaction(self.db):
            self.db.add(row)
        return row

    def update_category(self, category_id: int, category: str) -> QuestionCategory:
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
            select(func.count()).select_from(Question).where(Question.question_category_id == category_id)
        )
        if count:
            raise ConflictException(f"Category {row.category} can't be deleted: it has {count} question(s)")
        with transaction(self.db):
            self.db.delete(row)

    def _ensure_free(self, name: str, exclude_id: int | None = None) -> None:
        query = select(QuestionCategory.id).where(QuestionCategory.category == name)
        if exclude_id is not None:
            query = query.where(QuestionCategory.id != exclude_id)
        if self.db.scalar(query) is not None:
            raise ConflictException(f"Category {name} already exists")
