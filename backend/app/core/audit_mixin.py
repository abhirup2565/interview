from datetime import datetime, timezone

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column


def utc_now() -> datetime:
    """Current UTC time without tzinfo (MySQL DATETIME has no time zone)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AuditMixin:
    """Audit columns for every table. `*_by` holds the acting user's employee_id
    (None for unauthenticated calls, "SYSTEM" for seed data). Times are UTC."""

    created_by: Mapped[str | None] = mapped_column(String(50), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    modified_by: Mapped[str | None] = mapped_column(String(50), default=None)
    modified_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    def set_audit_mixin_on_create(self, user_id: str | None) -> None:
        self.created_by = user_id
        self.created_at = utc_now()

    def set_audit_mixin_on_update(self, user_id: str | None) -> None:
        self.modified_by = user_id
        self.modified_at = utc_now()
