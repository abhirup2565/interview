from pydantic import BaseModel, ConfigDict, PositiveInt, model_validator

from app.core.schemas import AuditOut
from app.models.question_bank import SelectionCriteriaType
from app.models.resume_criteria import ResumeCriteria, ResumeCriteriaGroup
from app.schemas.authorisation.group import Description
from app.schemas.question_bank.question_bank import CategoryName, QuestionText, require_some
from app.schemas.role_access.common import Code


class ResumeCategoryCreate(BaseModel):
    category: CategoryName


class ResumeCategoryOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category: str


class ResumeCriteriaCreate(BaseModel):
    question: QuestionText
    type: SelectionCriteriaType
    resume_criteria_category_id: PositiveInt


class ResumeCriteriaUpdate(BaseModel):
    question: QuestionText | None = None
    type: SelectionCriteriaType | None = None
    resume_criteria_category_id: PositiveInt | None = None

    @model_validator(mode="after")
    def check_fields(self):
        require_some(self, "question", "type", "resume_criteria_category_id")
        return self


class ResumeCriteriaOut(AuditOut):
    id: int
    question: str
    type: SelectionCriteriaType
    resume_criteria_category_id: int
    category: str

    @classmethod
    def build(cls, row: ResumeCriteria) -> "ResumeCriteriaOut":
        return cls(
            id=row.id,
            question=row.question,
            type=row.type,
            resume_criteria_category_id=row.resume_criteria_category_id,
            category=row.category.category,
            created_by=row.created_by,
            created_at=row.created_at,
            modified_by=row.modified_by,
            modified_at=row.modified_at,
        )


class ResumeGroupCreate(BaseModel):
    code: Code
    description: Description | None = None


class ResumeGroupUpdate(BaseModel):
    code: Code | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def check_fields(self):
        require_some(self, "code")
        return self


class ResumeGroupItemAdd(BaseModel):
    resume_criteria_id: PositiveInt


class ResumeGroupOrder(BaseModel):
    resume_criteria_ids: list[PositiveInt]


class ResumeGroupItemOut(BaseModel):
    resume_criteria_id: int
    question: str
    category: str
    type: SelectionCriteriaType
    sort_order: int


class ResumeGroupOut(AuditOut):
    id: int
    code: str
    description: str | None
    criteria: list[ResumeGroupItemOut]

    @classmethod
    def build(cls, group: ResumeCriteriaGroup) -> "ResumeGroupOut":
        return cls(
            id=group.id,
            code=group.code,
            description=group.description,
            criteria=[
                ResumeGroupItemOut(
                    resume_criteria_id=item.resume_criteria_id,
                    question=item.criteria.question,
                    category=item.criteria.category.category,
                    type=item.criteria.type,
                    sort_order=item.sort_order,
                )
                for item in group.items
            ],
            created_by=group.created_by,
            created_at=group.created_at,
            modified_by=group.modified_by,
            modified_at=group.modified_at,
        )
