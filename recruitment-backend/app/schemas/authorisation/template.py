from typing import Annotated

from pydantic import BaseModel, Field, PositiveInt, model_validator

from app.core.schemas import AuditOut
from app.models.authorisation import AuthorisationTemplate
from app.schemas.authorisation.group import Description
from app.schemas.role_access.common import Code


def approver_label(step) -> str:
    """"HR_MANAGERS" for a group step, "Asha (EMP010)" for a single approver.
    Works for template steps and request steps."""
    if step.is_group:
        return step.authoriser_group.code
    return f"{step.authoriser.user.name} ({step.authoriser.employee_id})"


class TemplateCreate(BaseModel):
    code: Code
    description: Description | None = None


class TemplateUpdate(BaseModel):
    code: Code | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set:
            raise ValueError("Provide code and/or description")
        if "code" in self.model_fields_set and self.code is None:
            raise ValueError("code cannot be null")
        return self


class StepTarget(BaseModel):
    """Who approves: a group (any one member) or one authoriser."""

    is_group: bool
    authoriser_group_id: PositiveInt | None = None
    authoriser_id: PositiveInt | None = None

    @model_validator(mode="after")
    def exactly_one_target(self):
        if self.is_group and (self.authoriser_group_id is None or self.authoriser_id is not None):
            raise ValueError("A group step needs authoriser_group_id and no authoriser_id")
        if not self.is_group and (self.authoriser_id is None or self.authoriser_group_id is not None):
            raise ValueError("A single-approver step needs authoriser_id and no authoriser_group_id")
        return self


class StepCreate(StepTarget):
    # 1-based place in the chain; default: at the end.
    position: PositiveInt | None = None


class StepOrder(BaseModel):
    step_ids: Annotated[list[PositiveInt], Field(min_length=1, max_length=100)]


class TemplateStepOut(BaseModel):
    id: int
    step_no: int
    is_group: bool
    authoriser_group_id: int | None
    authoriser_group_code: str | None
    authoriser_id: int | None
    authoriser_name: str | None
    approver_label: str


class TemplateOut(AuditOut):
    id: int
    code: str
    description: str | None
    steps: list[TemplateStepOut]

    @classmethod
    def build(cls, template: AuthorisationTemplate) -> "TemplateOut":
        steps = [
            TemplateStepOut(
                id=step.id,
                step_no=step.step_no,
                is_group=step.is_group,
                authoriser_group_id=step.authoriser_group_id,
                authoriser_group_code=step.authoriser_group.code if step.is_group else None,
                authoriser_id=step.authoriser_id,
                authoriser_name=None if step.is_group else step.authoriser.user.name,
                approver_label=approver_label(step),
            )
            for step in template.steps
        ]
        return cls(
            id=template.id,
            code=template.code,
            description=template.description,
            steps=steps,
            created_by=template.created_by,
            created_at=template.created_at,
            modified_by=template.modified_by,
            modified_at=template.modified_at,
        )
