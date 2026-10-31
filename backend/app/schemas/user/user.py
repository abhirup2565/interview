from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.schemas import AuditOut, EmployeeId

Password = Annotated[str, Field(min_length=8, max_length=128)]
UserName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]


class UserCreate(BaseModel):
    name: UserName
    employee_id: EmployeeId
    password: Password


class UserUpdate(BaseModel):
    name: UserName | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def at_least_one_field(self):
        if self.name is None and self.is_active is None:
            raise ValueError("Provide name and/or is_active")
        return self


class PasswordChange(BaseModel):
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
