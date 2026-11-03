from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

from app.core.schemas import AuditOut
from app.schemas.role_access.common import Code

Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]


class ResourceCreate(BaseModel):
    resource_code: Code
    resource_description: Description | None = None


class ResourceUpdate(BaseModel):
    resource_code: Code | None = None
    resource_description: Description | None = None

    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set:
            raise ValueError("Provide resource_code and/or resource_description")
        if "resource_code" in self.model_fields_set and self.resource_code is None:
            raise ValueError("resource_code cannot be null")
        return self


class ResourceOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    resource_code: str
    resource_description: str | None
