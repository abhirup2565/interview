from typing import Annotated

from pydantic import BaseModel, ConfigDict, PositiveInt, StringConstraints, model_validator

from app.core.schemas import AuditOut
from app.models.question_bank import Question, QuestionGroup, SelectionCriteriaType
from app.schemas.authorisation.group import Description
from app.schemas.role_access.common import Code

CategoryName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
QuestionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


def require_some(model: BaseModel, *non_null: str) -> None:
    """For PATCH bodies: at least one field, and the listed ones can't be null."""
    if not model.model_fields_set:
        raise ValueError("Provide at least one field to change")
    for name in non_null:
        if name in model.model_fields_set and getattr(model, name) is None:
            raise ValueError(f"{name} cannot be null")


# ---------- Categories ----------

class CategoryCreate(BaseModel):
    category: CategoryName


class CategoryOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category: str


# ---------- Questions ----------

class QuestionCreate(BaseModel):
    question: QuestionText
    question_category_id: PositiveInt


class QuestionUpdate(BaseModel):
    question: QuestionText | None = None
    question_category_id: PositiveInt | None = None

    @model_validator(mode="after")
    def check_fields(self):
        require_some(self, "question", "question_category_id")
        return self


class QuestionOut(AuditOut):
    id: int
    question: str
    question_category_id: int
    category: str

    @classmethod
    def build(cls, question: Question) -> "QuestionOut":
        return cls(
            id=question.id,
            question=question.question,
            question_category_id=question.question_category_id,
            category=question.category.category,
            created_by=question.created_by,
            created_at=question.created_at,
            modified_by=question.modified_by,
            modified_at=question.modified_at,
        )


# ---------- Groups ----------

class GroupCreate(BaseModel):
    code: Code
    description: Description | None = None


class GroupUpdate(BaseModel):
    code: Code | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def check_fields(self):
        require_some(self, "code")
        return self


class GroupQuestionAdd(BaseModel):
    question_id: PositiveInt


class GroupQuestionOrder(BaseModel):
    question_ids: list[PositiveInt]


class GroupQuestionOut(BaseModel):
    question_id: int
    question: str
    category: str
    sort_order: int


class QuestionGroupOut(AuditOut):
    id: int
    code: str
    description: str | None
    questions: list[GroupQuestionOut]

    @classmethod
    def build(cls, group: QuestionGroup) -> "QuestionGroupOut":
        return cls(
            id=group.id,
            code=group.code,
            description=group.description,
            questions=[
                GroupQuestionOut(
                    question_id=link.question_id,
                    question=link.question.question,
                    category=link.question.category.category,
                    sort_order=link.sort_order,
                )
                for link in group.questions
            ],
            created_by=group.created_by,
            created_at=group.created_at,
            modified_by=group.modified_by,
            modified_at=group.modified_at,
        )


# ---------- Selection criteria ----------

class CriteriaCreate(BaseModel):
    question: QuestionText
    type: SelectionCriteriaType


class CriteriaUpdate(BaseModel):
    question: QuestionText | None = None
    type: SelectionCriteriaType | None = None

    @model_validator(mode="after")
    def check_fields(self):
        require_some(self, "question", "type")
        return self


class CriteriaOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question: str
    type: SelectionCriteriaType
