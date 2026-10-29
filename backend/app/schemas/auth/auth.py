from pydantic import BaseModel, Field

from app.core.schemas import EmployeeId
from app.schemas.role_access.role import RoleOut
from app.schemas.user.user import Password, UserOut


class SignInRequest(BaseModel):
    employee_id: EmployeeId
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=2048)


class TokenPairOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds until the access token expires
    refresh_expires_in: int  # seconds until the refresh token (session) expires


class SelfPasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password


class CurrentUserOut(UserOut):
    roles: list[RoleOut]
