from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.authorisation.authoriser_group_member import AuthoriserGroupMember


class AuthoriserGroup(AuditMixin, Base):
    """A set of authorisers, e.g. HR_MANAGERS. Any one member can approve a group step."""

    __tablename__ = "authoriser_groups"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(String(255), default=None)

    members: Mapped[list[AuthoriserGroupMember]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by=AuthoriserGroupMember.id,
    )
