from typing import Annotated

from fastapi import Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import BadRequestException
from app.core.response import APIResult
from app.core.router import StandardAPIRouter
from app.core.rbac import ActionCode, ResourceCode
from app.routes.dependencies import require_permission
from app.models.user.user import User
from app.schemas.user.user import PasswordChange, UserCreate, UserNameOut, UserOut, UserUpdate
from app.services.user.user_service import UserService

router = StandardAPIRouter(prefix="/users", tags=["Users"])

EmployeeIdPath = Annotated[str, Path(min_length=1, max_length=50)]


def get_user_service(db: Session = Depends(get_db)) -> UserService:
    return UserService(db)


@router.post(
    "",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    message="User created successfully",
    dependencies=[Depends(require_permission(ActionCode.CREATE, ResourceCode.USER))],
)
def create_user(payload: UserCreate, service: UserService = Depends(get_user_service)):
    return service.create_user(payload.name, payload.employee_id, payload.password)


@router.get(
    "",
    response_model=list[UserOut],
    message="Users fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.USER))],
)
def list_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=100, description="Matches name or employee ID"),
    service: UserService = Depends(get_user_service),
):
    items, total = service.list_users(skip, limit, search.strip() if search else None)
    return APIResult(data=items, total_records=total)


@router.get(
    "/{employee_id}",
    response_model=UserOut,
    message="User fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.USER))],
)
def get_user(employee_id: EmployeeIdPath, service: UserService = Depends(get_user_service)):
    return service.get_user(employee_id)


@router.get(
    "/{employee_id}/name",
    response_model=UserNameOut,
    message="User name fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.USER))],
)
def get_user_name(employee_id: EmployeeIdPath, service: UserService = Depends(get_user_service)):
    return UserNameOut(employee_id=employee_id, name=service.get_name(employee_id))


@router.patch(
    "/{employee_id}",
    response_model=UserOut,
    message="User updated successfully",
)
def update_user(
    employee_id: EmployeeIdPath,
    payload: UserUpdate,
    current_user: User = Depends(require_permission(ActionCode.UPDATE, ResourceCode.USER)),
    service: UserService = Depends(get_user_service),
):
    return service.update_user(
        employee_id,
        name=payload.name,
        is_active=payload.is_active,
        acting_employee_id=current_user.employee_id,
    )


@router.put(
    "/{employee_id}/password",
    message="Password changed successfully",
    dependencies=[Depends(require_permission(ActionCode.UPDATE, ResourceCode.USER))],
)
def change_password(
    employee_id: EmployeeIdPath,
    payload: PasswordChange,
    service: UserService = Depends(get_user_service),
):
    service.change_password(employee_id, payload.new_password)


@router.post(
    "/{employee_id}/revoke",
    response_model=UserOut,
    message="User revoked successfully",
)
def revoke_user(
    employee_id: EmployeeIdPath,
    current_user: User = Depends(require_permission(ActionCode.UPDATE, ResourceCode.USER)),
    service: UserService = Depends(get_user_service),
):
    if employee_id == current_user.employee_id:
        raise BadRequestException("You cannot revoke your own account")
    return service.revoke_user(employee_id)
