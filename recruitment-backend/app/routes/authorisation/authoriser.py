from typing import Annotated

from fastapi import Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import ActionCode, ResourceCode
from app.core.router import StandardAPIRouter
from app.routes.dependencies import require_permission
from app.schemas.authorisation.authoriser import AuthoriserCreate, AuthoriserOut, AuthoriserUpdate
from app.services.authorisation import AuthoriserService

router = StandardAPIRouter(prefix="/authorisers", tags=["Authorisation: authorisers"])

IdPath = Annotated[int, Path(gt=0)]


def get_service(db: Session = Depends(get_db)) -> AuthoriserService:
    return AuthoriserService(db)


def allow(action: ActionCode):
    return [Depends(require_permission(action, ResourceCode.AUTHORISER))]


@router.get("", response_model=list[AuthoriserOut], message="Authorisers fetched successfully", dependencies=allow(ActionCode.READ))
def list_authorisers(active_only: bool = Query(False), service: AuthoriserService = Depends(get_service)):
    return [AuthoriserOut.build(item) for item in service.list_authorisers(active_only)]


@router.get("/{authoriser_id}", response_model=AuthoriserOut, message="Authoriser fetched successfully", dependencies=allow(ActionCode.READ))
def get_authoriser(authoriser_id: IdPath, service: AuthoriserService = Depends(get_service)):
    return AuthoriserOut.build(service.get_authoriser(authoriser_id))


@router.post(
    "",
    response_model=AuthoriserOut,
    status_code=status.HTTP_201_CREATED,
    message="Authoriser created successfully",
    dependencies=allow(ActionCode.CREATE),
)
def create_authoriser(payload: AuthoriserCreate, service: AuthoriserService = Depends(get_service)):
    return AuthoriserOut.build(service.create_authoriser(payload.employee_id, payload.department))


@router.patch("/{authoriser_id}", response_model=AuthoriserOut, message="Authoriser updated successfully", dependencies=allow(ActionCode.UPDATE))
def update_authoriser(authoriser_id: IdPath, payload: AuthoriserUpdate, service: AuthoriserService = Depends(get_service)):
    return AuthoriserOut.build(
        service.update_authoriser(authoriser_id, department=payload.department, is_active=payload.is_active)
    )


@router.delete("/{authoriser_id}", message="Authoriser deleted successfully", dependencies=allow(ActionCode.DELETE))
def delete_authoriser(authoriser_id: IdPath, service: AuthoriserService = Depends(get_service)):
    service.delete_authoriser(authoriser_id)
