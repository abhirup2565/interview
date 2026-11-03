from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.db_types import enum_column_type
from app.core.database import Base
from app.models.authorisation.authorisation_request_step import AuthorisationRequestStep
from app.models.authorisation.authorisation_template import AuthorisationTemplate
from app.models.authorisation.enums import AuthorisationStatus


class AuthorisationRequest(AuditMixin, Base):
    """One approval run for one record (e.g. job 42 must pass JOB_PUBLISH).
    The requester is `created_by`."""

    __tablename__ = "authorisation_requests"
    __table_args__ = (Index("ix_authorisation_request_entity", "entity_type", "entity_id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # RESTRICT: a template with approval history can't be deleted.
    authorisation_template_id: Mapped[int] = mapped_column(
        ForeignKey("authorisation_templates.id", ondelete="RESTRICT"), index=True
    )
    # What is being approved, e.g. ("JOB", "42"). Generic so any record type can use it.
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str] = mapped_column(String(50))
    status: Mapped[AuthorisationStatus] = mapped_column(
        enum_column_type(AuthorisationStatus), default=AuthorisationStatus.PENDING, index=True
    )
    # The step waiting for a decision; null once the run is finished.
    current_step_no: Mapped[int | None] = mapped_column(default=None)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    template: Mapped[AuthorisationTemplate] = relationship()
    steps: Mapped[list[AuthorisationRequestStep]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by=AuthorisationRequestStep.step_no,
    )
