from typing import Annotated

from pydantic import BaseModel, StringConstraints, model_validator

from app.core.schemas import AuditOut, EmployeeId
from app.models.authorisation import Authoriser

Department = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class AuthoriserCreate(BaseModel):
    employee_id: EmployeeId
    department: Department


class AuthoriserUpdate(BaseModel):
    department: Department | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def at_least_one_field(self):
        if self.department is None and self.is_active is None:
            raise ValueError("Provide department and/or is_active")
        return self


class AuthoriserOut(AuditOut):
    id: int
    employee_id: str
    name: str
    department: str
    is_active: bool

    @classmethod
    def build(cls, authoriser: Authoriser) -> "AuthoriserOut":
        return cls(
            id=authoriser.id,
            employee_id=authoriser.employee_id,
            name=authoriser.user.name,
            department=authoriser.department,
            is_active=authoriser.is_active,
            created_by=authoriser.created_by,
            created_at=authoriser.created_at,
            modified_by=authoriser.modified_by,
            modified_at=authoriser.modified_at,
        )
