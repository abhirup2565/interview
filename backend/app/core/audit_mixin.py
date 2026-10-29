from datetime import datetime, timezone

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.context import get_current_employee_id


def utc_now() -> datetime:
    """Current UTC time without tzinfo (MySQL DATETIME has no time zone)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AuditMixin:
    """Audit columns for every table. Times are UTC.

    `*_by` defaults to the signed-in user's employee_id, which the auth
    middleware puts in a context var from the access token's `sub`. Pass
    `user_id` to override it (e.g. "SYSTEM" for seed data, or during sign-in
    before there is a token)."""

    created_by: Mapped[str | None] = mapped_column(String(50), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    modified_by: Mapped[str | None] = mapped_column(String(50), default=None)
    modified_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    def set_audit_mixin_on_create(self, user_id: str | None = None) -> None:
        self.created_by = user_id if user_id is not None else get_current_employee_id()
        self.created_at = utc_now()

    def set_audit_mixin_on_update(self, user_id: str | None = None) -> None:
        self.modified_by = user_id if user_id is not None else get_current_employee_id()
        self.modified_at = utc_now()
