"""Queueing and sending outgoing emails.

    invitation.created ──▶ handle_invitation_created (worker): an outbound_emails row, PENDING
    OutboundSender loop (API process: it holds the app password), every OUTBOUND_POLL_SECONDS:
        claim due PENDING rows (FOR UPDATE SKIP LOCKED + a lease) → send over SMTP →
        SENT + invitation.emailed            (the link is removed from the row)
        or, on a temporary error: try again after OUTBOUND_RETRY_SECONDS (30 s, 2 min, 10 min, 30 min)
        or, on a permanent one (bad login, address refused) or after the last retry:
        FAILED + invitation.email_failed     (with the reason, for HR)

The outcome event is written in the same transaction as the row's new status (the outbox).
"""

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from opentelemetry import propagate
from opentelemetry.trace import Status, StatusCode
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import telemetry
from app.core.audit_mixin import utc_now
from app.core.metrics import OUTBOUND_EMAILS
from app.events import EventEnvelope, record_event
from app.models.outbound import OutboundEmail, OutboundKind, OutboundStatus
from app.outbound.events import AGGREGATE_TYPE, InvitationCreated, InvitationEmailed, OutboundEventType
from app.outbound.mailer import Mailer, MailSendError
from app.outbound.templates import call_invitation

logger = logging.getLogger(__name__)

EVENT_ACTOR = "COMMS_AND_VOICE"  # created_by of rows asked for by comms_and_voice
SENDER_ACTOR = "MAILER"
LEASE = timedelta(minutes=5)


def handle_invitation_created(db: Session, envelope: EventEnvelope) -> None:
    """Queue the invitation email (runs in the worker, in the consumer's transaction)."""
    event = InvitationCreated.model_validate(envelope.payload)
    already = db.scalar(select(OutboundEmail.id).where(OutboundEmail.kind == OutboundKind.CALL_INVITATION,
                                                       OutboundEmail.reference_id == event.invitation_id))
    if already is not None:
        return
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    subject, _, _ = call_invitation(event.model_dump(mode="json"))
    row = OutboundEmail(kind=OutboundKind.CALL_INVITATION, reference_id=event.invitation_id,
                        to_address=event.candidate_email, subject=subject, data=event.model_dump(mode="json"),
                        status=OutboundStatus.PENDING, next_attempt_at=utc_now(), traceparent=carrier.get("traceparent"))
    row.set_audit_mixin_on_create(EVENT_ACTOR)
    db.add(row)
    logger.info("Invitation email queued for invitation %s", event.invitation_id,
                extra={"event": "outbound_email_queued", "invitation_id": event.invitation_id, "job_code": event.job_code})


class OutboundSender:
    def __init__(self, session_factory: Callable[[], Session], mailer: Mailer, retry_seconds: tuple[int, ...],
                 batch: int = 10, clock: Callable[[], datetime] = utc_now):
        self.session_factory, self.mailer, self.retry_seconds = session_factory, mailer, retry_seconds
        self.batch, self.clock = batch, clock

    def send_due(self) -> int:
        ids = self._claim()
        for email_id in ids:
            self._send(email_id)
        return len(ids)

    def _claim(self) -> list[int]:
        now = self.clock()
        with self.session_factory() as db:
            rows = db.scalars(
                select(OutboundEmail)
                .where(OutboundEmail.status == OutboundStatus.PENDING, OutboundEmail.next_attempt_at <= now)
                .order_by(OutboundEmail.next_attempt_at, OutboundEmail.id)
                .limit(self.batch)
                .with_for_update(skip_locked=True)
            ).all()
            for row in rows:
                row.next_attempt_at = now + LEASE  # comes back if this process dies while sending
            db.commit()
            return [row.id for row in rows]

    def _send(self, email_id: int) -> None:
        with self.session_factory() as db:
            row = db.get(OutboundEmail, email_id)
            to, data, traceparent, reference = row.to_address, dict(row.data), row.traceparent, row.reference_id
        parent = propagate.extract({"traceparent": traceparent}) if traceparent else None
        with telemetry.tracer.start_as_current_span("email.send", context=parent,
                                                    attributes={"email.kind": "call_invitation", "invitation.id": reference}) as span:
            subject, text, html = call_invitation(data)
            try:
                self.mailer.send(to, subject, text, html)
            except MailSendError as exc:
                span.set_status(Status(StatusCode.ERROR, str(exc)[:200]))
                self._failed(email_id, str(exc), exc.retryable)
                return
            except Exception as exc:  # a bug: retry on schedule, don't lose the email
                logger.exception("Sending email %s failed unexpectedly", email_id)
                span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
                self._failed(email_id, f"Unexpected error: {type(exc).__name__}", retryable=True)
                return
            self._sent(email_id)

    def _sent(self, email_id: int) -> None:
        now = self.clock()
        with self.session_factory() as db:
            row = db.get(OutboundEmail, email_id, with_for_update=True)
            row.status, row.sent_at, row.next_attempt_at, row.last_error = OutboundStatus.SENT, now, None, None
            row.data = {**row.data, "link": None}  # no working link kept here once it's in the candidate's mailbox
            row.set_audit_mixin_on_update(SENDER_ACTOR)
            record_event(db, OutboundEventType.INVITATION_EMAILED, AGGREGATE_TYPE, row.id,
                         InvitationEmailed(invitation_id=row.reference_id, sent_at=now))
            db.commit()
        OUTBOUND_EMAILS.labels("sent").inc()
        logger.info("Invitation email sent for invitation %s", row.reference_id,
                    extra={"event": "outbound_email_sent", "invitation_id": row.reference_id})

    def _failed(self, email_id: int, error: str, retryable: bool) -> None:
        with self.session_factory() as db:
            row = db.get(OutboundEmail, email_id, with_for_update=True)
            row.attempts += 1
            row.last_error = error[:500]
            row.set_audit_mixin_on_update(SENDER_ACTOR)
            if retryable and row.attempts <= len(self.retry_seconds):
                wait = self.retry_seconds[row.attempts - 1]
                row.next_attempt_at = self.clock() + timedelta(seconds=wait)
                db.commit()
                OUTBOUND_EMAILS.labels("retry").inc()
                logger.warning("Email %s failed (try %d), again in %ss: %s", email_id, row.attempts, wait, error,
                               extra={"event": "outbound_email_retry", "invitation_id": row.reference_id})
                return
            row.status, row.next_attempt_at = OutboundStatus.FAILED, None
            row.data = {**row.data, "link": None}
            record_event(db, OutboundEventType.INVITATION_EMAIL_FAILED, AGGREGATE_TYPE, row.id,
                         InvitationEmailed(invitation_id=row.reference_id, error=error[:500]))
            db.commit()
        OUTBOUND_EMAILS.labels("failed").inc()
        logger.error("Invitation email for invitation %s failed: %s", row.reference_id, error,
                     extra={"event": "outbound_email_failed", "invitation_id": row.reference_id})


async def run_outbound_loop(sender: OutboundSender, interval_seconds: float) -> None:
    """Background loop of the API process. The database and SMTP work runs in a thread."""
    while True:
        try:
            await asyncio.to_thread(sender.send_due)
        except Exception:
            logger.exception("Sending emails failed")
        await asyncio.sleep(interval_seconds)
