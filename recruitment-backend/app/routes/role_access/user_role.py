from typing import Annotated

from fastapi import Depends, Path, Query, status

from app.core.router import StandardAPIRouter
from app.core.rbac import ActionCode, ResourceCode
from app.routes.dependencies import get_role_service, require_permission
from app.schemas.role_access.user_role import RoleMemberCreate, RoleMemberOut, UserRoleOut, UserRolesSet
from app.services.role_access.role_service import RoleService

router = StandardAPIRouter(prefix="/users", tags=["User Roles"])

EmployeeIdPath = Annotated[str, Path(min_length=1, max_length=50)]


@router.get(
    "/{employee_id}/roles",
    response_model=list[UserRoleOut],
    message="User roles fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.USER_ROLE))],
)
def get_user_roles(employee_id: EmployeeIdPath, service: RoleService = Depends(get_role_service)):
    return service.get_user_roles(employee_id)


@router.put(
    "/{employee_id}/roles",
    response_model=list[UserRoleOut],
    message="User roles updated successfully",
    dependencies=[Depends(require_permission(ActionCode.UPDATE, ResourceCode.USER_ROLE))],
)
def set_user_roles(
    employee_id: EmployeeIdPath,
    payload: UserRolesSet,
    service: RoleService = Depends(get_role_service),
):
    return service.set_user_roles(employee_id, payload.role_ids)


@router.delete(
    "/{employee_id}/roles/{role_id}",
    message="User role revoked successfully",
    dependencies=[Depends(require_permission(ActionCode.DELETE, ResourceCode.USER_ROLE))],
)
def revoke_user_role(
    employee_id: EmployeeIdPath,
    role_id: Annotated[int, Path(gt=0)],
    service: RoleService = Depends(get_role_service),
):
    service.revoke_user_role(employee_id, role_id)


# ---------- Role members: every assignment in one list ----------

members_router = StandardAPIRouter(prefix="/role-members", tags=["User Roles"])


@members_router.get(
    "",
    response_model=list[RoleMemberOut],
    message="Role members fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.USER_ROLE))],
)
def list_role_members(
    role_id: int | None = Query(None, gt=0),
    service: RoleService = Depends(get_role_service),
):
    return [RoleMemberOut.build(mapping, name) for mapping, name in service.list_role_members(role_id)]


@members_router.post(
    "",
    response_model=RoleMemberOut,
    status_code=status.HTTP_201_CREATED,
    message="Role assigned successfully",
    dependencies=[Depends(require_permission(ActionCode.UPDATE, ResourceCode.USER_ROLE))],
)
def assign_role(payload: RoleMemberCreate, service: RoleService = Depends(get_role_service)):
    mapping, name = service.assign_role(payload.employee_id, payload.role_id)
    return RoleMemberOut.build(mapping, name)
