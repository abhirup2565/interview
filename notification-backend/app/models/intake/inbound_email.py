from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.core.db_types import enum_column_type


class InboundEmailStatus(StrEnum):
    REJECTED = "REJECTED"    # something is wrong with the mail itself, or Recruitment refused it
    FORWARDED = "FORWARDED"  # valid: sent to Recruitment as resume.received, waiting for the outcome
    ACCEPTED = "ACCEPTED"    # Recruitment created the application
    DUPLICATE = "DUPLICATE"  # this candidate had already applied to this job


class InboundEmail(AuditMixin, Base):
    """One application mail read from the mailbox, and what became of it.

    Every mail gets a row, good or bad, so HR can see why an application didn't arrive.
    `message_id` is unique: a mail is never processed twice, even if it is read again."""

    __tablename__ = "inbound_emails"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    message_id: Mapped[str] = mapped_column(String(255), unique=True)
    from_address: Mapped[str] = mapped_column(String(255))
    subject: Mapped[str] = mapped_column(String(500), default="")
    received_at: Mapped[datetime] = mapped_column(DateTime)

    # What the body said (empty when missing or invalid)
    job_code: Mapped[str | None] = mapped_column(String(20), index=True)
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(20))

    # The resume, stored under DOCUMENT_ROOT
    cv_key: Mapped[str | None] = mapped_column(String(255))
    cv_filename: Mapped[str | None] = mapped_column(String(255))

    status: Mapped[InboundEmailStatus] = mapped_column(
        enum_column_type(InboundEmailStatus, name="ck_inbound_email_status"), index=True
    )
    reason: Mapped[str | None] = mapped_column(String(1000))  # why it was rejected

    # Set from Recruitment's answer (application.intake_result)
    candidate_id: Mapped[int | None] = mapped_column()
    application_id: Mapped[int | None] = mapped_column()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
