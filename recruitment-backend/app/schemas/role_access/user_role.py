from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from app.core.schemas import AuditOut, EmployeeId
from app.schemas.role_access.role import RoleOut


class UserRolesSet(BaseModel):
    role_ids: list[PositiveInt] = Field(max_length=100)


class UserRoleOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: str
    role_id: int
    is_active: bool
    role: RoleOut


class RoleMemberCreate(BaseModel):
    employee_id: EmployeeId
    role_id: PositiveInt


class RoleMemberOut(AuditOut):
    """An active user-role assignment, with names for display."""

    id: int
    employee_id: str
    user_name: str
    role_id: int
    role_name: str

    @classmethod
    def build(cls, mapping, user_name: str) -> "RoleMemberOut":
        return cls(
            id=mapping.id,
            employee_id=mapping.employee_id,
            user_name=user_name,
            role_id=mapping.role_id,
            role_name=mapping.role.role,
            created_by=mapping.created_by,
            created_at=mapping.created_at,
            modified_by=mapping.modified_by,
            modified_at=mapping.modified_at,
        )
