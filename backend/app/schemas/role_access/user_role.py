from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from app.core.schemas import AuditOut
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
