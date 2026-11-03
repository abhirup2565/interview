from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.schemas import AuditOut


class CandidateBase(BaseModel):
    full_name: str = Field(min_length=1, max_length=150)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=20)
    position_applied: str | None = Field(default=None, max_length=150)


class CandidateCreate(CandidateBase):
    pass


class CandidateUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=20)
    position_applied: str | None = Field(default=None, max_length=150)


class CandidateOut(CandidateBase, AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
