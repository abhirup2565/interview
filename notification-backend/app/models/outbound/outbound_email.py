"""Emails this service sends (today: invitations to a screening call).

One row per email to send. The sender loop (in the API process, which holds the mailbox's app
password) sends PENDING rows, retrying later on a temporary error, and reports the outcome back to
the service that asked (e.g. invitation.emailed to comms_and_voice).
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, DateTime, SmallInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.core.db_types import enum_column_type


class OutboundKind(StrEnum):
    CALL_INVITATION = "CALL_INVITATION"  # reference_id = comms_and_voice's invitation id


class OutboundStatus(StrEnum):
    PENDING = "PENDING"  # waiting to be sent (or to retry after a temporary error)
    SENT = "SENT"
    FAILED = "FAILED"    # gave up, or an error retrying can't fix (last_error says why)


class OutboundEmail(AuditMixin, Base):
    __tablename__ = "outbound_emails"
    # One email per thing it's about: the same event delivered twice can't send two emails.
    __table_args__ = (UniqueConstraint("kind", "reference_id", name="uq_outbound_email_reference"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[OutboundKind] = mapped_column(enum_column_type(OutboundKind, name="ck_outbound_email_kind"))
    reference_id: Mapped[int] = mapped_column()
    to_address: Mapped[str] = mapped_column(String(255))
    subject: Mapped[str] = mapped_column(String(255))
    # What the template needs. A call invitation's link holds its token: it's removed once the
    # email is sent, so this service never keeps a working link.
    data: Mapped[dict[str, Any]] = mapped_column(JSON)

    status: Mapped[OutboundStatus] = mapped_column(
        enum_column_type(OutboundStatus, name="ck_outbound_email_status"), index=True
    )
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime, default=None, index=True)
    last_error: Mapped[str | None] = mapped_column(String(500), default=None)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    # The trace of the event that asked for the email, so sending it joins that trace.
    traceparent: Mapped[str | None] = mapped_column(String(100), default=None)
