from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.db_types import enum_column_type
from app.core.database import Base
from app.models.authorisation.authorisation_request import AuthorisationRequest
from app.models.authorisation.enums import AuthorisationStatus


class JobAuthorisationHistory(AuditMixin, Base):
    """One approval attempt of one job version. `created_by`/`created_at` say who
    submitted it and when; the outcome is filled in when the request finishes.
    The request itself keeps each step's decisions."""

    __tablename__ = "job_authorisation_history"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    # RESTRICT: approval records with job history can't be deleted.
    authorisation_request_id: Mapped[int] = mapped_column(
        ForeignKey("authorisation_requests.id", ondelete="RESTRICT"), unique=True
    )
    outcome: Mapped[AuthorisationStatus] = mapped_column(
        enum_column_type(AuthorisationStatus, name="ck_job_history_outcome"), default=AuthorisationStatus.PENDING
    )
    outcome_comment: Mapped[str | None] = mapped_column(String(1000), default=None)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    authorisation_request: Mapped[AuthorisationRequest] = relationship()
