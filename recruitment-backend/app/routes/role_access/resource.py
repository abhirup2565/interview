from typing import Annotated

from fastapi import Depends, Path, status

from app.core.router import StandardAPIRouter
from app.core.rbac import ActionCode, ResourceCode
from app.routes.dependencies import get_role_service, require_permission
from app.schemas.role_access.resource import ResourceCreate, ResourceOut, ResourceUpdate
from app.services.role_access.role_service import RoleService

router = StandardAPIRouter(prefix="/resources", tags=["Resources"])

ResourceIdPath = Annotated[int, Path(gt=0)]


@router.get(
    "",
    response_model=list[ResourceOut],
    message="Resources fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.RESOURCE))],
)
def list_resources(service: RoleService = Depends(get_role_service)):
    return service.resources.list_all()


@router.get(
    "/{resource_id}",
    response_model=ResourceOut,
    message="Resource fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.RESOURCE))],
)
def get_resource(resource_id: ResourceIdPath, service: RoleService = Depends(get_role_service)):
    return service.resources.get_resource(resource_id)


@router.post(
    "",
    response_model=ResourceOut,
    status_code=status.HTTP_201_CREATED,
    message="Resource created successfully",
    dependencies=[Depends(require_permission(ActionCode.CREATE, ResourceCode.RESOURCE))],
)
def create_resource(payload: ResourceCreate, service: RoleService = Depends(get_role_service)):
    return service.create_resource(payload.resource_code, payload.resource_description)


@router.patch(
    "/{resource_id}",
    response_model=ResourceOut,
    message="Resource updated successfully",
    dependencies=[Depends(require_permission(ActionCode.UPDATE, ResourceCode.RESOURCE))],
)
def update_resource(
    resource_id: ResourceIdPath,
    payload: ResourceUpdate,
    service: RoleService = Depends(get_role_service),
):
    changes = payload.model_dump(exclude_unset=True)
    return service.update_resource(resource_id, **changes)


@router.delete(
    "/{resource_id}",
    message="Resource deleted successfully",
    dependencies=[Depends(require_permission(ActionCode.DELETE, ResourceCode.RESOURCE))],
)
def delete_resource(resource_id: ResourceIdPath, service: RoleService = Depends(get_role_service)):
    service.delete_resource(resource_id)
