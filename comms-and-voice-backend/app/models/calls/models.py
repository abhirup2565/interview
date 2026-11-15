"""Screening calls: who was invited, the calls they had, and what was said.

    call_invitations   one per invitation HR sends: the link's token (hashed), its status, its expiry
    calls              each time the candidate opened the link and talked (they may come back)
    call_turns         what was said, in order: who (bot / candidate), the words, when
    call_checklist     which checklist items the interview has covered, per invitation (the code
                       drives the interview, so a candidate who comes back carries on from here)

This service only runs the call and keeps the transcript. Analysing it is Screening's job.
"""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.audit_mixin import AuditMixin
from app.core.database import Base
from app.core.db_types import enum_column_type


class InvitationStatus(StrEnum):
    INVITED = "INVITED"            # created; the email is on its way (Notification)
    EMAILED = "EMAILED"            # Notification sent it
    EMAIL_FAILED = "EMAIL_FAILED"  # Notification couldn't send it (reason in email_error)
    STARTED = "STARTED"            # the candidate opened the link and started talking
    COMPLETED = "COMPLETED"        # a call reached its end: the transcript goes to Screening
    EXPIRED = "EXPIRED"            # not completed in time
    CANCELLED = "CANCELLED"        # HR withdrew it


# The statuses in which the link can still be used to talk.
OPEN_STATUSES = (InvitationStatus.INVITED, InvitationStatus.EMAILED, InvitationStatus.EMAIL_FAILED,
                 InvitationStatus.STARTED)


class CallEndReason(StrEnum):
    COMPLETED = "COMPLETED"            # the bot finished its questions
    CANDIDATE_ENDED = "CANDIDATE_ENDED"  # the candidate hung up (may come back while the link is valid)
    TIME_LIMIT = "TIME_LIMIT"          # CALL_MAX_SECONDS reached
    DROPPED = "DROPPED"                # the connection went away, or the service stopped


class Speaker(StrEnum):
    BOT = "BOT"
    CANDIDATE = "CANDIDATE"


class CallInvitation(AuditMixin, Base):
    __tablename__ = "call_invitations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Recruitment's ids, and what the candidate's page shows before the call.
    application_id: Mapped[int] = mapped_column(index=True)
    job_id: Mapped[int] = mapped_column()
    job_code: Mapped[str] = mapped_column(String(20))
    job_title: Mapped[str] = mapped_column(String(150))

    # The link is <PUBLIC_APP_URL>/call/<token>. Only the token's SHA-256 is kept: whoever reads
    # the database can't rebuild a working link.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[InvitationStatus] = mapped_column(
        enum_column_type(InvitationStatus, name="ck_call_invitation_status"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    emailed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    email_error: Mapped[str | None] = mapped_column(String(500), default=None)

    calls: Mapped[list["Call"]] = relationship(back_populates="invitation", order_by="Call.id")
    # Read only (rows are added by CallRecorder.mark_item).
    checklist: Mapped[list["ChecklistItem"]] = relationship(viewonly=True, order_by="ChecklistItem.number")


class Call(AuditMixin, Base):
    __tablename__ = "calls"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    invitation_id: Mapped[int] = mapped_column(ForeignKey("call_invitations.id", ondelete="RESTRICT"), index=True)
    application_id: Mapped[int] = mapped_column(index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)  # None while the call runs
    end_reason: Mapped[CallEndReason | None] = mapped_column(
        enum_column_type(CallEndReason, name="ck_call_end_reason"), default=None
    )
    model: Mapped[str] = mapped_column(String(100))  # the voice model, e.g. models/gemini-3.8-live

    invitation: Mapped[CallInvitation] = relationship(back_populates="calls")
    turns: Mapped[list["CallTurn"]] = relationship(
        back_populates="call", cascade="all, delete-orphan", passive_deletes=True, order_by="CallTurn.seq"
    )


class CallTurn(Base):
    """One thing said. No audit columns: the call is the record; turns are its content."""

    __tablename__ = "call_turns"
    __table_args__ = (UniqueConstraint("call_id", "seq", name="uq_call_turn_seq"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    call_id: Mapped[int] = mapped_column(ForeignKey("calls.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column()  # 1, 2, 3… in the order spoken
    speaker: Mapped[Speaker] = mapped_column(enum_column_type(Speaker, name="ck_call_turn_speaker"))
    text: Mapped[str] = mapped_column(Text)
    spoken_at: Mapped[datetime] = mapped_column(DateTime)

    call: Mapped[Call] = relationship(back_populates="turns")


class ItemStatus(StrEnum):
    ASKED = "ASKED"      # the bot asked it (and moved on after the answer)
    SKIPPED = "SKIPPED"  # left out: something the team assesses itself (description criteria only)


class ChecklistItem(Base):
    """One covered item of an invitation's interview checklist, by its number (1 = the first
    question of the job's question group, then its selection criteria, as in interviewer.py)."""

    __tablename__ = "call_checklist"
    __table_args__ = (UniqueConstraint("invitation_id", "number", name="uq_call_checklist_item"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    invitation_id: Mapped[int] = mapped_column(ForeignKey("call_invitations.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column()
    status: Mapped[ItemStatus] = mapped_column(enum_column_type(ItemStatus, name="ck_call_checklist_status"))
    call_id: Mapped[int] = mapped_column(ForeignKey("calls.id", ondelete="CASCADE"))  # the call it was covered in
    covered_at: Mapped[datetime] = mapped_column(DateTime)
