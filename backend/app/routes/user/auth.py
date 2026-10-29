from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import BadRequestException, ForbiddenException, UnauthorizedException
from app.core.router import StandardAPIRouter
from app.core.security import create_access_token
from app.routes.dependencies import get_current_user
from app.services.role_access.role_service import RoleService
from app.models.user.user import User
from app.schemas.user.user import CurrentUserOut, LoginRequest, SelfPasswordChange, TokenOut, UserOut
from app.services.user.user_service import UserService

router = StandardAPIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=TokenOut, message="Login successful")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = UserService(db).authenticate(payload.employee_id, payload.password)
    if user is None:
        raise UnauthorizedException("Invalid employee ID or password")
    if not user.is_active:
        raise ForbiddenException("User account is inactive")
    return TokenOut(
        access_token=create_access_token(user.employee_id),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/me", response_model=CurrentUserOut, message="Current user fetched successfully")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    mappings = RoleService(db).get_user_roles(user.employee_id)
    return {
        **UserOut.model_validate(user).model_dump(),
        "roles": [mapping.role for mapping in mappings],
    }


@router.put("/me/password", message="Password changed successfully")
def change_own_password(
    payload: SelfPasswordChange,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = UserService(db, actor_id=user.employee_id)
    if service.authenticate(user.employee_id, payload.current_password) is None:
        raise BadRequestException("Current password is incorrect")
    if payload.new_password == payload.current_password:
        raise BadRequestException("New password must be different from the current password")
    service.change_password(user.employee_id, payload.new_password)
