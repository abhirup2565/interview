from pydantic import BaseModel, ConfigDict, PositiveInt, model_validator

from app.core.schemas import AuditOut, EmployeeId


class PermissionCreate(BaseModel):
    action_id: PositiveInt
    resource_id: PositiveInt


class PermissionUpdate(BaseModel):
    role_id: PositiveInt | None = None
    action_id: PositiveInt | None = None
    resource_id: PositiveInt | None = None

    @model_validator(mode="after")
    def at_least_one_field(self):
        if self.role_id is None and self.action_id is None and self.resource_id is None:
            raise ValueError("Provide at least one of role_id, action_id or resource_id")
        return self


class PermissionOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role_id: int
    action_id: int
    resource_id: int


class AuthorizationCheck(BaseModel):
    employee_id: EmployeeId
    action_id: PositiveInt
    resource_id: PositiveInt


class AuthorizationResult(AuthorizationCheck):
    authorised: bool
