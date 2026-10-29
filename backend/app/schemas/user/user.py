from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.schemas import AuditOut, EmployeeId
from app.schemas.role_access.role import RoleOut

Password = Annotated[str, Field(min_length=8, max_length=128)]
UserName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]


class UserCreate(BaseModel):
    name: UserName
    employee_id: EmployeeId
    password: Password


class PasswordChange(BaseModel):
    new_password: Password


class SelfPasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password


class UserOut(AuditOut):
    """Public user data. The password is never included."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    employee_id: str
    is_active: bool


class UserNameOut(BaseModel):
    employee_id: str
    name: str


class CurrentUserOut(UserOut):
    roles: list[RoleOut]


class LoginRequest(BaseModel):
    employee_id: EmployeeId
    password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
