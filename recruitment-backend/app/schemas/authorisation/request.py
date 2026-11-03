from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, PositiveInt, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.schemas import AuditOut
from app.models.authorisation import AuthorisationRequest, AuthorisationStatus, AuthorisationStepStatus
from app.models.user.user import User
from app.schemas.authorisation.template import approver_label
from app.schemas.role_access.common import Code

Comment = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
RequiredComment = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
EntityId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class RequestCreate(BaseModel):
    template_code: Code
    entity_type: Code  # e.g. "JOB"
    entity_id: EntityId


class ApproveBody(BaseModel):
    # The step the approver is looking at; fails if someone decided it first.
    step_no: PositiveInt
    comment: Comment | None = None


class RejectBody(BaseModel):
    step_no: PositiveInt
    comment: RequiredComment


class CancelBody(BaseModel):
    reason: Comment | None = None


class RequestStepOut(BaseModel):
    step_no: int
    is_group: bool
    approver_label: str
    status: AuthorisationStepStatus
    decided_by: str | None
    decided_by_name: str | None
    decided_at: datetime | None
    comment: str | None


class RequestOut(AuditOut):
    id: int
    template_code: str
    entity_type: str
    entity_id: str
    status: AuthorisationStatus
    current_step_no: int | None
    completed_at: datetime | None
    requested_by: str | None
    requested_by_name: str | None
    steps: list[RequestStepOut]
    # Whether the signed-in user can approve or reject the current step now.
    can_decide: bool


def user_names(db: Session, employee_ids: set[str]) -> dict[str, str]:
    """Names for a set of employee ids, in one query."""
    ids = {employee_id for employee_id in employee_ids if employee_id}
    if not ids:
        return {}
    return dict(db.execute(select(User.employee_id, User.name).where(User.employee_id.in_(ids))).all())


def build_request_outs(
    db: Session, requests: list[AuthorisationRequest], can_decide: dict[int, bool]
) -> list[RequestOut]:
    names = user_names(
        db,
        {request.created_by for request in requests}
        | {step.decided_by for request in requests for step in request.steps},
    )
    return [
        RequestOut(
            id=request.id,
            template_code=request.template.code,
            entity_type=request.entity_type,
            entity_id=request.entity_id,
            status=request.status,
            current_step_no=request.current_step_no,
            completed_at=request.completed_at,
            requested_by=request.created_by,
            requested_by_name=names.get(request.created_by or ""),
            steps=[
                RequestStepOut(
                    step_no=step.step_no,
                    is_group=step.is_group,
                    approver_label=approver_label(step),
                    status=step.status,
                    decided_by=step.decided_by,
                    decided_by_name=names.get(step.decided_by or ""),
                    decided_at=step.decided_at,
                    comment=step.comment,
                )
                for step in request.steps
            ],
            can_decide=can_decide.get(request.id, False),
            created_by=request.created_by,
            created_at=request.created_at,
            modified_by=request.modified_by,
            modified_at=request.modified_at,
        )
        for request in requests
    ]
