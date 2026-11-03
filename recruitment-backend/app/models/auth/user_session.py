from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.audit_mixin import AuditMixin
from app.core.database import Base


class UserSession(AuditMixin, Base):
    """One row per sign-in. Both tokens point at it through `sid`;
    revoking it (sign-out) invalidates the access and refresh tokens."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    employee_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("users.employee_id", ondelete="CASCADE", onupdate="CASCADE"), index=True
    )
    # jti of the only refresh token currently allowed for this session.
    refresh_jti: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
