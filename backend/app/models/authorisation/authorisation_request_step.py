from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.audit_mixin import AuditMixin
from app.core.db_types import enum_column_type
from app.core.database import Base
from app.models.authorisation.enums import AuthorisationStepStatus
from app.models.authorisation.step_target import StepTargetMixin, step_target_constraints


class AuthorisationRequestStep(StepTargetMixin, AuditMixin, Base):
    """A step of one approval run. Copied from the template when the run
    starts, so later template changes don't affect runs in progress."""

    __tablename__ = "authorisation_request_steps"
    __table_args__ = (
        UniqueConstraint("authorisation_request_id", "step_no", name="uq_request_step_no"),
        *step_target_constraints("request_step"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    authorisation_request_id: Mapped[int] = mapped_column(
        ForeignKey("authorisation_requests.id", ondelete="CASCADE")
    )
    step_no: Mapped[int] = mapped_column()
    status: Mapped[AuthorisationStepStatus] = mapped_column(
        enum_column_type(AuthorisationStepStatus), default=AuthorisationStepStatus.WAITING
    )
    # Who approved or rejected, when, and why.
    decided_by: Mapped[str | None] = mapped_column(
        String(50), ForeignKey("users.employee_id", onupdate="CASCADE"), default=None
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    comment: Mapped[str | None] = mapped_column(String(1000), default=None)
