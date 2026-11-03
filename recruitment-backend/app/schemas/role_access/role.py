from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.schemas import AuditOut

RoleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class RoleCreate(BaseModel):
    role: RoleName


class RoleUpdate(BaseModel):
    role: RoleName


class RoleOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
