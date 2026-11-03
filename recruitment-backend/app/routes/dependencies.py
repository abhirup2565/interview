"""Route dependencies: who is calling, and are they allowed to do this?

The bearer token itself is checked by AuthMiddleware (app/core/auth_middleware.py),
which puts the employee_id from the token in a context var.
"""

from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.context import get_current_employee_id
from app.core.database import get_db
from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.core.rbac import ActionCode, ResourceCode
from app.models.user.user import User
from app.services.role_access.role_service import RoleService
from app.services.user.user_service import UserService

# Only used so Swagger shows the "Authorize" button and lock icons.
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    _: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    employee_id = get_current_employee_id()
    if employee_id is None:
        raise UnauthorizedException("Not authenticated")
    user = UserService(db).find_user(employee_id)
    if user is None or not user.is_active:
        raise UnauthorizedException("User is inactive or does not exist")
    return user


def user_has_permission(db: Session, user: User, action: ActionCode, resource: ResourceCode) -> bool:
    """Whether the user's roles grant `action` on `resource`."""
    service = RoleService(db)
    action_row = service.actions.get_by_code(action)
    resource_row = service.resources.get_by_code(resource)
    return (
        action_row is not None
        and resource_row is not None
        and service.is_user_authorised(user.employee_id, action_row.id, resource_row.id)
    )


def require_permission(action: ActionCode, resource: ResourceCode) -> Callable[..., User]:
    """Dependency that allows the request only if the current user's roles
    grant `action` on `resource`. Returns the current user."""

    def checker(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        if not user_has_permission(db, user, action, resource):
            raise ForbiddenException(f"You do not have permission to {action} {resource}")
        return user

    return checker


def get_role_service(db: Session = Depends(get_db)) -> RoleService:
    return RoleService(db)
