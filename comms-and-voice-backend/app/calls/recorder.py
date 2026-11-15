"""The database side of a call: opening it, saving what's said, and closing it.

    open_call()   checks the link (open, not expired, no other call running) → a calls row;
                  the invitation becomes STARTED
    add_turn()    one thing said, saved as it happens (a crash loses at most the current turn)
    covered() / mark_item()   the interview checklist's progress, per invitation
    finish()      ended_at + end_reason. COMPLETED (the bot covered everything): the invitation is
                  COMPLETED and call.completed goes to Screening. Otherwise the candidate may come
                  back with the same link until it expires.

Each method has its own short transaction: a call lasts minutes, a database lock shouldn't.
"""

import logging
import re
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.calls.events import AGGREGATE_TYPE, CallCompleted, CommsEventType
from app.calls.invitations import hash_token
from app.core.audit_mixin import utc_now
from app.events import record_event
from app.models.calls import (
    OPEN_STATUSES,
    Call,
    CallEndReason,
    CallInvitation,
    CallTurn,
    ChecklistItem,
    InvitationStatus,
    ItemStatus,
    Speaker,
)

logger = logging.getLogger(__name__)

CANDIDATE_ACTOR = "CANDIDATE"

# Markup Gemini's transcription sometimes leaves in the text, e.g. "<no speech>{pause}</span>".
_MARKUP = re.compile(r"<[^<>]{0,40}>|\{[^{}]{0,40}\}")
_SPACES = re.compile(r"\s+")


def clean_text(text: str | None) -> str:
    """What was said, without transcription markup, on one line."""
    return _SPACES.sub(" ", _MARKUP.sub(" ", text or "")).strip()


class CallRefused(Exception):
    """The link can't be used for a call now. `reason`: NOT_FOUND, EXPIRED, COMPLETED, CANCELLED, BUSY."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class CallRecorder:
    def __init__(self, session_factory: Callable[[], Session], clock: Callable[[], datetime] = utc_now):
        self.session_factory, self.clock = session_factory, clock

    def open_call(self, token: str, model: str) -> tuple[Call, CallInvitation]:
        now = self.clock()
        with self.session_factory() as db:
            invitation = db.scalar(
                select(CallInvitation).where(CallInvitation.token_hash == hash_token(token)).with_for_update()
            )
            if invitation is None:
                raise CallRefused("NOT_FOUND")
            if invitation.status not in OPEN_STATUSES:
                raise CallRefused(invitation.status.value)
            if invitation.expires_at <= now:
                raise CallRefused("EXPIRED")
            live = db.scalar(select(Call.id).where(Call.invitation_id == invitation.id, Call.ended_at.is_(None)))
            if live is not None:
                raise CallRefused("BUSY")  # the same link open twice (e.g. two tabs)
            call = Call(invitation_id=invitation.id, application_id=invitation.application_id, started_at=now, model=model)
            call.set_audit_mixin_on_create(CANDIDATE_ACTOR)
            db.add(call)
            invitation.status = InvitationStatus.STARTED
            invitation.set_audit_mixin_on_update(CANDIDATE_ACTOR)
            db.commit()
            db.refresh(invitation)
            return call, invitation

    def previous_turns(self, invitation_id: int, before_call_id: int) -> list[tuple[Speaker, str]]:
        """What was said in this invitation's earlier calls (for a candidate who comes back)."""
        with self.session_factory() as db:
            rows = db.execute(
                select(CallTurn.speaker, CallTurn.text).join(Call, Call.id == CallTurn.call_id)
                .where(Call.invitation_id == invitation_id, Call.id < before_call_id)
                .order_by(Call.id, CallTurn.seq)
            ).all()
            return [(speaker, text) for speaker, text in rows]

    def add_turn(self, call_id: int, speaker: Speaker, text: str) -> None:
        text = clean_text(text)
        if not text:
            return
        with self.session_factory() as db:
            seq = (db.scalar(select(func.max(CallTurn.seq)).where(CallTurn.call_id == call_id)) or 0) + 1
            db.add(CallTurn(call_id=call_id, seq=seq, speaker=speaker, text=text, spoken_at=self.clock()))
            db.commit()

    def covered(self, invitation_id: int) -> dict[int, ItemStatus]:
        """The checklist items already covered for this invitation (in any of its calls)."""
        with self.session_factory() as db:
            rows = db.execute(select(ChecklistItem.number, ChecklistItem.status)
                              .where(ChecklistItem.invitation_id == invitation_id)).all()
            return {number: status for number, status in rows}

    def mark_item(self, invitation_id: int, call_id: int, number: int, status: ItemStatus) -> None:
        """Item `number` is covered. Marking it again changes nothing."""
        with self.session_factory() as db:
            exists = db.scalar(select(ChecklistItem.id).where(ChecklistItem.invitation_id == invitation_id,
                                                               ChecklistItem.number == number))
            if exists is None:
                db.add(ChecklistItem(invitation_id=invitation_id, call_id=call_id, number=number, status=status,
                                     covered_at=self.clock()))
                db.commit()

    def finish(self, call_id: int, reason: CallEndReason) -> None:
        now = self.clock()
        with self.session_factory() as db:
            call = db.get(Call, call_id, with_for_update=True)
            if call.ended_at is not None:
                return  # already finished
            call.ended_at, call.end_reason = now, reason
            call.set_audit_mixin_on_update(CANDIDATE_ACTOR)
            invitation = db.get(CallInvitation, call.invitation_id, with_for_update=True)
            if reason == CallEndReason.COMPLETED:
                invitation.status = InvitationStatus.COMPLETED
                invitation.set_audit_mixin_on_update(CANDIDATE_ACTOR)
                db.flush()
                announce_completed(db, invitation, complete=True, end_reason=reason.value)
            db.commit()
        logger.info("Call %s ended: %s", call_id, reason.value,
                    extra={"event": "call_ended", "call_id": call_id, "end_reason": reason.value,
                           "application_id": call.application_id})


def announce_completed(db: Session, invitation: CallInvitation, complete: bool, end_reason: str) -> None:
    """call.completed for Screening, in the caller's transaction (the outbox)."""
    call_ids = list(db.scalars(select(Call.id).where(Call.invitation_id == invitation.id).order_by(Call.id)))
    record_event(db, CommsEventType.CALL_COMPLETED, AGGREGATE_TYPE, invitation.id, CallCompleted(
        invitation_id=invitation.id, application_id=invitation.application_id, job_code=invitation.job_code,
        call_ids=call_ids, complete=complete, end_reason=end_reason,
    ))
