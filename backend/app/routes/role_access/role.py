from typing import Annotated

from fastapi import Depends, Path, status

from app.core.router import StandardAPIRouter
from app.core.rbac import ActionCode, ResourceCode
from app.routes.dependencies import get_role_service, require_permission
from app.schemas.role_access.permission import PermissionCreate, PermissionOut
from app.schemas.role_access.role import RoleCreate, RoleOut, RoleUpdate
from app.services.role_access.role_service import RoleService

router = StandardAPIRouter(prefix="/roles", tags=["Roles"])

RoleIdPath = Annotated[int, Path(gt=0)]


@router.get(
    "",
    response_model=list[RoleOut],
    message="Roles fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.ROLE))],
)
def list_roles(service: RoleService = Depends(get_role_service)):
    return service.list_roles()


@router.get(
    "/{role_id}",
    response_model=RoleOut,
    message="Role fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.ROLE))],
)
def get_role(role_id: RoleIdPath, service: RoleService = Depends(get_role_service)):
    return service.get_role(role_id)


@router.post(
    "",
    response_model=RoleOut,
    status_code=status.HTTP_201_CREATED,
    message="Role created successfully",
    dependencies=[Depends(require_permission(ActionCode.CREATE, ResourceCode.ROLE))],
)
def create_role(payload: RoleCreate, service: RoleService = Depends(get_role_service)):
    return service.create_role(payload.role)


@router.patch(
    "/{role_id}",
    response_model=RoleOut,
    message="Role updated successfully",
    dependencies=[Depends(require_permission(ActionCode.UPDATE, ResourceCode.ROLE))],
)
def update_role(role_id: RoleIdPath, payload: RoleUpdate, service: RoleService = Depends(get_role_service)):
    return service.update_role(role_id, payload.role)


@router.delete(
    "/{role_id}",
    message="Role deleted successfully",
    dependencies=[Depends(require_permission(ActionCode.DELETE, ResourceCode.ROLE))],
)
def delete_role(role_id: RoleIdPath, service: RoleService = Depends(get_role_service)):
    service.delete_role(role_id)


# ---------- Permissions of a role ----------

@router.get(
    "/{role_id}/permissions",
    response_model=list[PermissionOut],
    message="Permissions fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.PERMISSION))],
)
def list_permissions(role_id: RoleIdPath, service: RoleService = Depends(get_role_service)):
    return service.list_permissions(role_id)


@router.post(
    "/{role_id}/permissions",
    response_model=PermissionOut,
    status_code=status.HTTP_201_CREATED,
    message="Permission created successfully",
    dependencies=[Depends(require_permission(ActionCode.CREATE, ResourceCode.PERMISSION))],
)
def create_permission(
    role_id: RoleIdPath,
    payload: PermissionCreate,
    service: RoleService = Depends(get_role_service),
):
    return service.create_permission(role_id, payload.action_id, payload.resource_id)
