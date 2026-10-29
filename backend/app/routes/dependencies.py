"""Auth dependencies: who is calling, and are they allowed to do this?"""

from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.core.security import decode_access_token
from app.core.rbac import ActionCode, ResourceCode
from app.services.role_access.role_service import RoleService
from app.models.user.user import User
from app.services.user.user_service import UserService

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise UnauthorizedException("Not authenticated")
    employee_id = decode_access_token(credentials.credentials)
    if employee_id is None:
        raise UnauthorizedException("Invalid or expired token")
    user = UserService(db).find_user(employee_id)
    # Checked on every request, so a revoked user is locked out immediately.
    if user is None or not user.is_active:
        raise UnauthorizedException("User is inactive or does not exist")
    return user


def require_permission(action: ActionCode, resource: ResourceCode) -> Callable[..., User]:
    """Dependency that allows the request only if the current user's roles
    grant `action` on `resource`. Returns the current user."""

    def checker(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        service = RoleService(db)
        action_row = service.actions.get_by_code(action)
        resource_row = service.resources.get_by_code(resource)
        allowed = (
            action_row is not None
            and resource_row is not None
            and service.is_user_authorised(user.employee_id, action_row.id, resource_row.id)
        )
        if not allowed:
            raise ForbiddenException(f"You do not have permission to {action} {resource}")
        return user

    return checker


def get_role_service(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> RoleService:
    """RoleService that records the current user in the audit columns."""
    return RoleService(db, actor_id=user.employee_id)
