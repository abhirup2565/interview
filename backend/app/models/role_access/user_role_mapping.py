from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.models.role_access.role import Role


class UserRoleMapping(AuditMixin, Base):
    __tablename__ = "user_role_mappings"
    __table_args__ = (UniqueConstraint("employee_id", "role_id", name="uq_employee_role"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    employee_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("users.employee_id", ondelete="CASCADE", onupdate="CASCADE")
    )
    # Deleting a role removes its assignments.
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())

    role: Mapped[Role] = relationship(lazy="joined")
