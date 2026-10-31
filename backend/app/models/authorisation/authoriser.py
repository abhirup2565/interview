from sqlalchemy import Boolean, ForeignKey, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.user.user import User


class Authoriser(AuditMixin, Base):
    """An employee who can approve steps, alone or as a group member."""

    __tablename__ = "authorisers"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # A person is registered once. A user who is still an authoriser can't be deleted.
    employee_id: Mapped[str] = mapped_column(
        String(50),
        ForeignKey("users.employee_id", ondelete="RESTRICT", onupdate="CASCADE"),
        unique=True,
    )
    department: Mapped[str] = mapped_column(String(100))
    # Inactive authorisers stay in templates but can't approve.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())

    user: Mapped[User] = relationship(lazy="joined")
