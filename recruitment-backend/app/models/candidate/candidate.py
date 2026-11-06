from enum import StrEnum

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.core.db_types import enum_column_type


class CandidateSource(StrEnum):
    EMAIL = "EMAIL"  # created from an application mail (the only way, for now)


class Candidate(AuditMixin, Base):
    """A person who applied. One per email address: applying to another job, or again,
    reuses the same candidate (and updates the name and phone to the latest mail's)."""

    __tablename__ = "candidates"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    phone: Mapped[str] = mapped_column(String(20))
    source: Mapped[CandidateSource] = mapped_column(
        enum_column_type(CandidateSource, name="ck_candidate_source"), default=CandidateSource.EMAIL
    )

    applications: Mapped[list["Application"]] = relationship(  # noqa: F821
        back_populates="candidate", order_by="Application.received_at.desc()"
    )

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"
