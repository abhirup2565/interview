from typing import Annotated

from pydantic import BaseModel, PositiveInt, StringConstraints, model_validator

from app.core.schemas import AuditOut
from app.models.authorisation import AuthoriserGroup
from app.schemas.role_access.common import Code

Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]


class GroupCreate(BaseModel):
    code: Code
    description: Description | None = None


class GroupUpdate(BaseModel):
    code: Code | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set:
            raise ValueError("Provide code and/or description")
        if "code" in self.model_fields_set and self.code is None:
            raise ValueError("code cannot be null")
        return self


class GroupMemberAdd(BaseModel):
    authoriser_id: PositiveInt


class GroupMemberOut(BaseModel):
    authoriser_id: int
    employee_id: str
    name: str
    department: str
    # Approving needs both the authoriser and their user account to be active.
    is_active: bool


class GroupOut(AuditOut):
    id: int
    code: str
    description: str | None
    members: list[GroupMemberOut]
    active_member_count: int

    @classmethod
    def build(cls, group: AuthoriserGroup) -> "GroupOut":
        members = [
            GroupMemberOut(
                authoriser_id=member.authoriser.id,
                employee_id=member.authoriser.employee_id,
                name=member.authoriser.user.name,
                department=member.authoriser.department,
                is_active=member.authoriser.is_active and member.authoriser.user.is_active,
            )
            for member in group.members
        ]
        return cls(
            id=group.id,
            code=group.code,
            description=group.description,
            members=members,
            active_member_count=sum(member.is_active for member in members),
            created_by=group.created_by,
            created_at=group.created_at,
            modified_by=group.modified_by,
            modified_at=group.modified_at,
        )
