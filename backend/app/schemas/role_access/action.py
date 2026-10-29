from pydantic import BaseModel, ConfigDict

from app.core.schemas import AuditOut
from app.schemas.role_access.common import Code


class ActionCreate(BaseModel):
    action_code: Code


class ActionUpdate(BaseModel):
    action_code: Code


class ActionOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action_code: str
