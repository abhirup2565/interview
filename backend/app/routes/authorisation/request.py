"""Approval requests: start, view, approve, reject, cancel.

Access:
- start / list everything: RBAC on AUTHORISATION_REQUEST (CREATE / READ)
- view one: the requester and the approvers of its steps, or READ
- approve / reject: any signed-in user; the service allows only the current step's approvers
- cancel: the requester, or UPDATE
"""

from typing import Annotated

from fastapi import Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenException
from app.core.rbac import ActionCode, ResourceCode
from app.core.router import StandardAPIRouter
from app.models.authorisation import AuthorisationRequest, AuthorisationStatus
from app.models.user.user import User
from app.routes.dependencies import get_current_user, require_permission, user_has_permission
from app.schemas.authorisation.request import (
    ApproveBody,
    CancelBody,
    RejectBody,
    RequestCreate,
    RequestOut,
    build_request_outs,
)
from app.schemas.role_access.common import Code
from app.services.authorisation import AuthorisationRequestService

router = StandardAPIRouter(
    prefix="/authorisation-requests",
    tags=["Authorisation: requests"],
    dependencies=[Depends(get_current_user)],  # every route needs a signed-in user
)

IdPath = Annotated[int, Path(gt=0)]
RESOURCE = ResourceCode.AUTHORISATION_REQUEST


def get_service(db: Session = Depends(get_db)) -> AuthorisationRequestService:
    return AuthorisationRequestService(db)


def to_out(
    service: AuthorisationRequestService, requests: list[AuthorisationRequest], viewer: User
) -> list[RequestOut]:
    can_decide = {request.id: service.can_decide(request, viewer.employee_id) for request in requests}
    return build_request_outs(service.db, requests, can_decide)


def is_involved(service: AuthorisationRequestService, request: AuthorisationRequest, employee_id: str) -> bool:
    """The requester, someone who decided a step, or someone who can approve one of its steps."""
    if request.created_by == employee_id:
        return True
    return any(
        step.decided_by == employee_id or employee_id in service.approvers_for_step(step) for step in request.steps
    )


def check_can_view(db: Session, service: AuthorisationRequestService, request: AuthorisationRequest, user: User) -> None:
    if not is_involved(service, request, user.employee_id) and not user_has_permission(
        db, user, ActionCode.READ, RESOURCE
    ):
        raise ForbiddenException("You can't view this approval request")


# ---------- Starting and listing ----------

@router.post(
    "",
    response_model=RequestOut,
    status_code=status.HTTP_201_CREATED,
    message="Approval requested successfully",
)
def start_request(
    payload: RequestCreate,
    user: User = Depends(require_permission(ActionCode.CREATE, RESOURCE)),
    service: AuthorisationRequestService = Depends(get_service),
):
    request = service.start_request(payload.template_code, payload.entity_type, payload.entity_id)
    return to_out(service, [request], user)[0]


@router.get("", response_model=list[RequestOut], message="Approval requests fetched successfully")
def list_requests(
    status_filter: AuthorisationStatus | None = Query(None, alias="status"),
    entity_type: Code | None = Query(None),
    entity_id: str | None = Query(None, max_length=50),
    requested_by: str | None = Query(None, max_length=50),
    user: User = Depends(require_permission(ActionCode.READ, RESOURCE)),
    service: AuthorisationRequestService = Depends(get_service),
):
    requests = service.list_requests(
        status=status_filter, entity_type=entity_type, entity_id=entity_id, requested_by=requested_by
    )
    return to_out(service, requests, user)


@router.get("/inbox", response_model=list[RequestOut], message="Requests waiting for your decision")
def inbox(user: User = Depends(get_current_user), service: AuthorisationRequestService = Depends(get_service)):
    return to_out(service, service.pending_for(user.employee_id), user)


@router.get("/mine", response_model=list[RequestOut], message="Your approval requests")
def my_requests(user: User = Depends(get_current_user), service: AuthorisationRequestService = Depends(get_service)):
    return to_out(service, service.list_requests(requested_by=user.employee_id), user)


@router.get("/latest", response_model=RequestOut | None, message="Latest approval request fetched")
def latest_for_entity(
    entity_type: Code = Query(...),
    entity_id: str = Query(..., min_length=1, max_length=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: AuthorisationRequestService = Depends(get_service),
):
    """The most recent request for a record (data is null if it never had one)."""
    request = service.latest_for_entity(entity_type, entity_id)
    if request is None:
        return None
    check_can_view(db, service, request, user)
    return to_out(service, [request], user)[0]


# ---------- One request ----------

@router.get("/{request_id}", response_model=RequestOut, message="Approval request fetched successfully")
def get_request(
    request_id: IdPath,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: AuthorisationRequestService = Depends(get_service),
):
    request = service.get_request(request_id)
    check_can_view(db, service, request, user)
    return to_out(service, [request], user)[0]


@router.post("/{request_id}/approve", response_model=RequestOut, message="Step approved")
def approve(
    request_id: IdPath,
    payload: ApproveBody,
    user: User = Depends(get_current_user),
    service: AuthorisationRequestService = Depends(get_service),
):
    request = service.approve(request_id, payload.step_no, payload.comment)
    return to_out(service, [request], user)[0]


@router.post("/{request_id}/reject", response_model=RequestOut, message="Request rejected")
def reject(
    request_id: IdPath,
    payload: RejectBody,
    user: User = Depends(get_current_user),
    service: AuthorisationRequestService = Depends(get_service),
):
    request = service.reject(request_id, payload.step_no, payload.comment)
    return to_out(service, [request], user)[0]


@router.post("/{request_id}/cancel", response_model=RequestOut, message="Request cancelled")
def cancel(
    request_id: IdPath,
    payload: CancelBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: AuthorisationRequestService = Depends(get_service),
):
    request = service.get_request(request_id)
    if request.created_by != user.employee_id and not user_has_permission(db, user, ActionCode.UPDATE, RESOURCE):
        raise ForbiddenException("Only the requester or someone with UPDATE permission can cancel this request")
    request = service.cancel_request(request_id, payload.reason)
    return to_out(service, [request], user)[0]
