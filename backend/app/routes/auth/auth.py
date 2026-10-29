from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.context import get_current_session_id
from app.core.database import get_db
from app.core.exceptions import BadRequestException
from app.core.router import StandardAPIRouter
from app.models.user.user import User
from app.routes.dependencies import get_current_user
from app.schemas.auth.auth import (
    CurrentUserOut,
    RefreshRequest,
    SelfPasswordChange,
    SignInRequest,
    TokenPairOut,
)
from app.schemas.user.user import UserOut
from app.services.auth.auth_service import AuthService
from app.services.role_access.role_service import RoleService
from app.services.user.user_service import UserService

router = StandardAPIRouter(prefix="/auth", tags=["Auth"])


# Public: listed in PUBLIC_PATHS in app/core/auth_middleware.py
@router.post("/signin", response_model=TokenPairOut, message="Signed in successfully")
def sign_in(payload: SignInRequest, db: Session = Depends(get_db)):
    return AuthService(db).sign_in(payload.employee_id, payload.password)


# Public: listed in PUBLIC_PATHS in app/core/auth_middleware.py
@router.post("/refresh", response_model=TokenPairOut, message="Token refreshed successfully")
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    return AuthService(db).refresh(payload.refresh_token)


@router.post("/signout", message="Signed out successfully")
def sign_out(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    AuthService(db).sign_out(get_current_session_id())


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
    service = UserService(db)
    if service.authenticate(user.employee_id, payload.current_password) is None:
        raise BadRequestException("Current password is incorrect")
    if payload.new_password == payload.current_password:
        raise BadRequestException("New password must be different from the current password")
    # Keep this session signed in; sign out everywhere else.
    service.change_password(user.employee_id, payload.new_password, keep_session_id=get_current_session_id())
