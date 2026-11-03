from typing import Annotated

from fastapi import Depends, Path, Query

from app.core.router import StandardAPIRouter
from app.core.rbac import ActionCode, ResourceCode
from app.routes.dependencies import get_role_service, require_permission
from app.schemas.role_access.permission import (
    AuthorizationCheck,
    AuthorizationResult,
    PermissionOut,
    PermissionUpdate,
)
from app.services.role_access.role_service import RoleService

router = StandardAPIRouter(prefix="/permissions", tags=["Permissions"])

PermissionIdPath = Annotated[int, Path(gt=0)]


@router.get(
    "",
    response_model=list[PermissionOut],
    message="Permissions fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.PERMISSION))],
)
def list_all_permissions(
    role_id: int | None = Query(None, gt=0),
    service: RoleService = Depends(get_role_service),
):
    return service.list_all_permissions(role_id)


@router.post(
    "/check",
    response_model=AuthorizationResult,
    message="Authorization checked",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.PERMISSION))],
)
def check_authorization(payload: AuthorizationCheck, service: RoleService = Depends(get_role_service)):
    authorised = service.is_user_authorised(payload.employee_id, payload.action_id, payload.resource_id)
    return AuthorizationResult(**payload.model_dump(), authorised=authorised)


@router.patch(
    "/{permission_id}",
    response_model=PermissionOut,
    message="Permission updated successfully",
    dependencies=[Depends(require_permission(ActionCode.UPDATE, ResourceCode.PERMISSION))],
)
def update_permission(
    permission_id: PermissionIdPath,
    payload: PermissionUpdate,
    service: RoleService = Depends(get_role_service),
):
    return service.update_permission(
        permission_id,
        role_id=payload.role_id,
        action_id=payload.action_id,
        resource_id=payload.resource_id,
    )


@router.delete(
    "/{permission_id}",
    message="Permission deleted successfully",
    dependencies=[Depends(require_permission(ActionCode.DELETE, ResourceCode.PERMISSION))],
)
def delete_permission(permission_id: PermissionIdPath, service: RoleService = Depends(get_role_service)):
    service.delete_permission(permission_id)
