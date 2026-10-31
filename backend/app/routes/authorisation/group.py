from typing import Annotated

from fastapi import Depends, Path, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import ActionCode, ResourceCode
from app.core.router import StandardAPIRouter
from app.routes.dependencies import require_permission
from app.schemas.authorisation.group import GroupCreate, GroupMemberAdd, GroupOut, GroupUpdate
from app.services.authorisation import AuthoriserGroupService

router = StandardAPIRouter(prefix="/authoriser-groups", tags=["Authorisation: groups"])

IdPath = Annotated[int, Path(gt=0)]


def get_service(db: Session = Depends(get_db)) -> AuthoriserGroupService:
    return AuthoriserGroupService(db)


def allow(action: ActionCode):
    return [Depends(require_permission(action, ResourceCode.AUTHORISER_GROUP))]


@router.get("", response_model=list[GroupOut], message="Authoriser groups fetched successfully", dependencies=allow(ActionCode.READ))
def list_groups(service: AuthoriserGroupService = Depends(get_service)):
    return [GroupOut.build(group) for group in service.list_groups()]


@router.get("/{group_id}", response_model=GroupOut, message="Authoriser group fetched successfully", dependencies=allow(ActionCode.READ))
def get_group(group_id: IdPath, service: AuthoriserGroupService = Depends(get_service)):
    return GroupOut.build(service.get_group(group_id))


@router.post(
    "",
    response_model=GroupOut,
    status_code=status.HTTP_201_CREATED,
    message="Authoriser group created successfully",
    dependencies=allow(ActionCode.CREATE),
)
def create_group(payload: GroupCreate, service: AuthoriserGroupService = Depends(get_service)):
    return GroupOut.build(service.create_group(payload.code, payload.description))


@router.patch("/{group_id}", response_model=GroupOut, message="Authoriser group updated successfully", dependencies=allow(ActionCode.UPDATE))
def update_group(group_id: IdPath, payload: GroupUpdate, service: AuthoriserGroupService = Depends(get_service)):
    changes = payload.model_dump(exclude_unset=True)
    return GroupOut.build(service.update_group(group_id, **changes))


@router.delete("/{group_id}", message="Authoriser group deleted successfully", dependencies=allow(ActionCode.DELETE))
def delete_group(group_id: IdPath, service: AuthoriserGroupService = Depends(get_service)):
    service.delete_group(group_id)


# ---------- Members ----------

@router.post("/{group_id}/members", response_model=GroupOut, message="Member added successfully", dependencies=allow(ActionCode.UPDATE))
def add_member(group_id: IdPath, payload: GroupMemberAdd, service: AuthoriserGroupService = Depends(get_service)):
    service.add_member(group_id, payload.authoriser_id)
    return GroupOut.build(service.get_group(group_id))


@router.delete(
    "/{group_id}/members/{authoriser_id}",
    response_model=GroupOut,
    message="Member removed successfully",
    dependencies=allow(ActionCode.UPDATE),
)
def remove_member(group_id: IdPath, authoriser_id: IdPath, service: AuthoriserGroupService = Depends(get_service)):
    service.remove_member(group_id, authoriser_id)
    return GroupOut.build(service.get_group(group_id))
