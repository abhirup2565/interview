"""Invitations to a screening call: the single-use link a candidate gets by email.

    HR "Invite" ──▶ invite(): Recruitment's call input (who, which job) → a random token →
                   only its SHA-256 is stored → invitation.created (with the link) in the outbox
    Notification ──invitation.emailed / invitation.email_failed──▶ mark_emailed()
    the candidate opens <PUBLIC_APP_URL>/call/<token> ──▶ public_view() (what the page may show)
    the worker, every minute ──▶ expire_due()

The token is 32 random bytes (secrets.token_urlsafe), so it can't be guessed; it isn't returned
to HR either: it reaches only the candidate's mailbox.
"""

import hashlib
import logging
import secrets
from datetime import timedelta
from typing import Any

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.clients.recruitment import RecruitmentClient, RecruitmentError
from app.core.audit_mixin import utc_now
from app.core.config import settings
from app.core.database import transaction
from app.core.exceptions import AppException, BadRequestException, ConflictException, NotFoundException
from app.core.metrics import INVITATIONS
from app.events import record_event
from app.calls.events import AGGREGATE_TYPE, CommsEventType, InvitationCreated, InvitationEmailed
from app.models.calls import OPEN_STATUSES, Call, CallEndReason, CallInvitation, CallTurn, InvitationStatus, Speaker

logger = logging.getLogger(__name__)

NOTIFICATION_ACTOR = "NOTIFICATION"  # modified_by when Notification's answer is applied
EXPIRY_ACTOR = "EXPIRY"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class InvitationService:
    def __init__(self, db: Session, recruitment: RecruitmentClient | None = None, clock=utc_now):
        self.db = db
        self._recruitment = recruitment
        self.clock = clock

    @property
    def recruitment(self) -> RecruitmentClient:
        if self._recruitment is None:
            self._recruitment = RecruitmentClient.from_settings()
        return self._recruitment

    # ---------- HR ----------

    def invite(self, application_id: int) -> CallInvitation:
        open_one = self._open_invitation(application_id)
        if open_one is not None:
            raise ConflictException(f"Application {application_id} already has an open invitation (#{open_one.id})")
        try:
            data = self.recruitment.call_input(application_id)
        except RecruitmentError as exc:
            if exc.status == 404:
                raise NotFoundException(f"Application {application_id} not found") from exc
            raise AppException("Recruitment can't be reached right now; try again in a moment", status_code=503) from exc
        if not data["questions"] and not data["selection_criteria"]:
            raise BadRequestException("This job has no questions or selection criteria for a call to ask")

        token = secrets.token_urlsafe(32)
        now = self.clock()
        job, candidate = data["job"], data["candidate"]
        with transaction(self.db):
            row = CallInvitation(
                application_id=application_id, job_id=job["id"], job_code=job["job_code"], job_title=job["title"],
                token_hash=hash_token(token), status=InvitationStatus.INVITED,
                expires_at=now + timedelta(days=settings.INVITATION_DAYS),
            )
            row.set_audit_mixin_on_create()  # the HR person who invited
            self.db.add(row)
            self.db.flush()
            record_event(self.db, CommsEventType.INVITATION_CREATED, AGGREGATE_TYPE, row.id, InvitationCreated(
                invitation_id=row.id, application_id=application_id, job_code=row.job_code, job_title=row.job_title,
                candidate_first_name=candidate["first_name"], candidate_last_name=candidate["last_name"],
                candidate_email=candidate["email"], link=f"{settings.PUBLIC_APP_URL.rstrip('/')}/call/{token}",
                expires_at=row.expires_at,
            ))
        INVITATIONS.labels("created").inc()
        logger.info("Invitation %s created for application %s (%s)", row.id, application_id, row.job_code,
                    extra={"event": "invitation_created", "application_id": application_id, "job_code": row.job_code})
        return row

    def list(self, application_id: int | None = None, status: InvitationStatus | None = None,
             skip: int = 0, limit: int = 25) -> tuple[list[CallInvitation], int]:
        query = select(CallInvitation)
        if application_id is not None:
            query = query.where(CallInvitation.application_id == application_id)
        if status is not None:
            query = query.where(CallInvitation.status == status)
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = self.db.scalars(query.order_by(CallInvitation.id.desc()).offset(skip).limit(limit)).all()
        return list(rows), total

    def get(self, invitation_id: int) -> CallInvitation:
        row = self.db.get(CallInvitation, invitation_id)
        if row is None:
            raise NotFoundException(f"Invitation {invitation_id} not found")
        return row

    def cancel(self, invitation_id: int) -> CallInvitation:
        with transaction(self.db):
            row = self.db.get(CallInvitation, invitation_id, with_for_update=True)
            if row is None:
                raise NotFoundException(f"Invitation {invitation_id} not found")
            if row.status not in OPEN_STATUSES:
                raise ConflictException(f"This invitation is {row.status.value.lower()}: it can't be cancelled")
            row.status = InvitationStatus.CANCELLED
            row.set_audit_mixin_on_update()
        INVITATIONS.labels("cancelled").inc()
        return row

    # ---------- The candidate's link ----------

    def by_token(self, token: str) -> CallInvitation | None:
        if not token or len(token) > 200:
            return None
        return self.db.scalar(select(CallInvitation).where(CallInvitation.token_hash == hash_token(token)))

    def public_view(self, token: str) -> dict[str, Any]:
        """What the candidate's page may show before the call: whether the link works, and for which
        job. Nothing else (no names, no other data): whoever holds the link sees only this."""
        row = self.by_token(token)
        if row is None:
            return {"state": "NOT_FOUND"}
        if row.status in OPEN_STATUSES and row.expires_at <= self.clock():
            state = "EXPIRED"
        elif row.status in OPEN_STATUSES:
            state = "OPEN"
        else:
            state = row.status.value  # COMPLETED, EXPIRED or CANCELLED
        return {"state": state, "job_title": row.job_title, "expires_at": row.expires_at}

    # ---------- Notification's answer ----------

    def mark_emailed(self, event: InvitationEmailed, failed: bool) -> None:
        """invitation.emailed / invitation.email_failed (runs in the worker, in the consumer's
        transaction). Only moves INVITED (or a failed one that was retried): never back from STARTED."""
        row = self.db.get(CallInvitation, event.invitation_id, with_for_update=True)
        if row is None:
            logger.warning("Email result for unknown invitation %s; ignored", event.invitation_id)
            return
        if row.status not in (InvitationStatus.INVITED, InvitationStatus.EMAIL_FAILED):
            return
        if failed:
            row.status, row.email_error = InvitationStatus.EMAIL_FAILED, (event.error or "unknown error")[:500]
        else:
            row.status, row.emailed_at, row.email_error = InvitationStatus.EMAILED, event.sent_at or self.clock(), None
        row.set_audit_mixin_on_update(NOTIFICATION_ACTOR)
        INVITATIONS.labels("email_failed" if failed else "emailed").inc()
        logger.info("Invitation %s: %s", row.id, row.status.value,
                    extra={"event": "invitation_" + row.status.value.lower(), "application_id": row.application_id})

    # ---------- Expiry ----------

    def expire_due(self) -> int:
        """Open invitations past their expiry become EXPIRED, unless a call is running right now.

        One the candidate started but didn't finish (they stopped early and never came back) still
        goes to Screening, marked incomplete, if they answered anything: part of an answer is
        better than none for HR."""
        from app.calls.recorder import announce_completed  # the recorder imports this module
        now = self.clock()
        live_call = exists().where(Call.invitation_id == CallInvitation.id, Call.ended_at.is_(None))
        with transaction(self.db):
            rows = self.db.scalars(
                select(CallInvitation)
                .where(CallInvitation.status.in_(OPEN_STATUSES), CallInvitation.expires_at <= now, ~live_call)
                .with_for_update(skip_locked=True)
            ).all()
            for row in rows:
                was_started = row.status == InvitationStatus.STARTED
                row.status = InvitationStatus.EXPIRED
                row.set_audit_mixin_on_update(EXPIRY_ACTOR)
                if was_started and self._candidate_spoke(row.id):
                    last = self.db.scalar(select(Call.end_reason).where(Call.invitation_id == row.id)
                                          .order_by(Call.id.desc()).limit(1))
                    self.db.flush()
                    announce_completed(self.db, row, complete=False,
                                       end_reason=last.value if last else CallEndReason.DROPPED.value)
        if rows:
            INVITATIONS.labels("expired").inc(len(rows))
            logger.info("%d invitation(s) expired", len(rows), extra={"event": "invitations_expired"})
        return len(rows)

    def _candidate_spoke(self, invitation_id: int) -> bool:
        return self.db.scalar(
            select(exists().where(CallTurn.call_id == Call.id, Call.invitation_id == invitation_id,
                                  CallTurn.speaker == Speaker.CANDIDATE))
        )

    def _open_invitation(self, application_id: int) -> CallInvitation | None:
        return self.db.scalar(
            select(CallInvitation).where(
                CallInvitation.application_id == application_id,
                CallInvitation.status.in_(OPEN_STATUSES),
                CallInvitation.expires_at > self.clock(),
            ).limit(1)
        )


def expire_due_invitations(session_factory) -> int:
    with session_factory() as db:
        return InvitationService(db).expire_due()
