from typing import Annotated

from fastapi import Depends, Path, status

from app.core.router import StandardAPIRouter
from app.core.rbac import ActionCode, ResourceCode
from app.routes.dependencies import get_role_service, require_permission
from app.schemas.role_access.action import ActionCreate, ActionOut, ActionUpdate
from app.services.role_access.role_service import RoleService

router = StandardAPIRouter(prefix="/actions", tags=["Actions"])

ActionIdPath = Annotated[int, Path(gt=0)]


@router.get(
    "",
    response_model=list[ActionOut],
    message="Actions fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.ACTION))],
)
def list_actions(service: RoleService = Depends(get_role_service)):
    return service.actions.list_all()


@router.get(
    "/{action_id}",
    response_model=ActionOut,
    message="Action fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.ACTION))],
)
def get_action(action_id: ActionIdPath, service: RoleService = Depends(get_role_service)):
    return service.actions.get_action(action_id)


@router.post(
    "",
    response_model=ActionOut,
    status_code=status.HTTP_201_CREATED,
    message="Action created successfully",
    dependencies=[Depends(require_permission(ActionCode.CREATE, ResourceCode.ACTION))],
)
def create_action(payload: ActionCreate, service: RoleService = Depends(get_role_service)):
    return service.create_action(payload.action_code)


@router.patch(
    "/{action_id}",
    response_model=ActionOut,
    message="Action updated successfully",
    dependencies=[Depends(require_permission(ActionCode.UPDATE, ResourceCode.ACTION))],
)
def update_action(
    action_id: ActionIdPath, payload: ActionUpdate, service: RoleService = Depends(get_role_service)
):
    return service.update_action(action_id, payload.action_code)


@router.delete(
    "/{action_id}",
    message="Action deleted successfully",
    dependencies=[Depends(require_permission(ActionCode.DELETE, ResourceCode.ACTION))],
)
def delete_action(action_id: ActionIdPath, service: RoleService = Depends(get_role_service)):
    service.delete_action(action_id)
