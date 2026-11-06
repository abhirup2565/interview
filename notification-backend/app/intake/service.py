"""Records one application mail and forwards valid ones to the Recruitment service.

    raw mail ─▶ parse_mail ─┬─ problems?      → inbound_emails row REJECTED (reason)          [done]
                            └─ valid          → save the PDF (documents folder)
                                              → inbound_emails row FORWARDED
                                              → outbox: resume.received  (same transaction)
                                                   │ RabbitMQ
                                                   ▼
                                Recruitment creates the candidate and application, and answers
                                application.intake_result → handle_intake_result() below
                                → ACCEPTED / DUPLICATE / REJECTED (reason)

Whether the *job* is open, and whether the candidate already applied, is Recruitment's
knowledge, so those checks happen there. This service checks only the mail itself.
"""

import io
import logging
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit_mixin import utc_now
from app.core.metrics import INBOUND_EMAILS
from app.core.telemetry import set_span_attributes
from app.documents import DocumentStorage
from app.events import EventEnvelope, record_event
from app.intake.events import AGGREGATE_TYPE, ApplicationIntakeResult, IntakeEventType, IntakeOutcome, ResumeReceived
from app.intake.parser import parse_mail
from app.models.intake import InboundEmail, InboundEmailStatus

logger = logging.getLogger(__name__)

INTAKE_ACTOR = "MAIL_INTAKE"     # created_by of rows made from mails
RECRUITMENT_ACTOR = "RECRUITMENT"  # modified_by when Recruitment's answer is applied


class MailIntakeService:
    def __init__(self, db: Session, storage: DocumentStorage, max_resume_bytes: int):
        self.db = db
        self.storage = storage
        self.max_resume_bytes = max_resume_bytes

    def receive(self, raw: bytes) -> InboundEmail:
        """Record one raw mail. Reading the same mail again returns the existing row."""
        mail = parse_mail(raw, self.max_resume_bytes)
        set_span_attributes(**{"mail.message_id": mail.message_id, "job.code": mail.fields.get("job_code")})
        existing = self._by_message_id(mail.message_id)
        if existing is not None:
            INBOUND_EMAILS.labels("already_received").inc()
            return existing

        row = InboundEmail(
            message_id=mail.message_id,
            from_address=mail.from_address or "(unknown)",
            subject=mail.subject,
            received_at=mail.received_at,
            job_code=mail.fields.get("job_code"),
            first_name=mail.fields.get("first_name"),
            last_name=mail.fields.get("last_name"),
            phone=mail.fields.get("phone"),
        )
        row.set_audit_mixin_on_create(INTAKE_ACTOR)

        cv_key = None
        if mail.ok:
            cv_key = f"CV/inbound/{uuid.uuid4().hex}.pdf"  # random name: the candidate's name isn't in the path
            self.storage.save(cv_key, io.BytesIO(mail.resume.data), "application/pdf")
            row.cv_key, row.cv_filename = cv_key, mail.resume.filename[:255]
            row.status = InboundEmailStatus.FORWARDED
        else:
            row.status = InboundEmailStatus.REJECTED
            row.reason = "; ".join(mail.problems)[:1000]
            row.decided_at = utc_now()

        try:
            self.db.add(row)
            self.db.flush()  # the row's id, for the event
            if mail.ok:
                record_event(
                    self.db,
                    IntakeEventType.RESUME_RECEIVED,
                    AGGREGATE_TYPE,
                    row.id,
                    ResumeReceived(
                        inbound_email_id=row.id,
                        message_id=row.message_id,
                        email=row.from_address,
                        first_name=row.first_name,
                        last_name=row.last_name,
                        phone=row.phone,
                        job_code=row.job_code,
                        cv_key=cv_key,
                        cv_filename=row.cv_filename,
                        received_at=row.received_at,
                    ),
                )
            self.db.commit()
        except IntegrityError:
            # Another poller recorded the same mail a moment ago.
            self.db.rollback()
            self._forget_file(cv_key)
            INBOUND_EMAILS.labels("already_received").inc()
            return self._by_message_id(mail.message_id)
        except Exception:
            self.db.rollback()
            self._forget_file(cv_key)
            raise

        outcome = "forwarded" if mail.ok else "rejected"
        INBOUND_EMAILS.labels(outcome).inc()
        logger.info(
            "Application mail %s for %s: %s",
            row.message_id,
            row.job_code or "unknown job",
            outcome if mail.ok else f"rejected ({row.reason})",
            extra={"event": "mail_received", "inbound_email_id": row.id, "outcome": outcome, "job_code": row.job_code},
        )
        return row

    def _by_message_id(self, message_id: str) -> InboundEmail | None:
        return self.db.scalar(select(InboundEmail).where(InboundEmail.message_id == message_id))

    def _forget_file(self, key: str | None) -> None:
        if key:
            self.storage.delete(key)


_OUTCOME_STATUS = {
    IntakeOutcome.ACCEPTED: (InboundEmailStatus.ACCEPTED, "accepted"),
    IntakeOutcome.DUPLICATE: (InboundEmailStatus.DUPLICATE, "duplicate"),
    IntakeOutcome.REJECTED: (InboundEmailStatus.REJECTED, "refused"),
}


def handle_intake_result(db: Session, envelope: EventEnvelope) -> None:
    """Recruitment's answer for one forwarded mail (runs in the worker, inside the consumer's transaction)."""
    result = ApplicationIntakeResult.model_validate(envelope.payload)
    row = db.get(InboundEmail, result.inbound_email_id, with_for_update=True)
    if row is None:
        logger.warning("Intake result for unknown inbound email %s; ignored", result.inbound_email_id)
        return
    if row.status != InboundEmailStatus.FORWARDED:
        return  # already decided: nothing to change
    status, outcome = _OUTCOME_STATUS[result.outcome]
    row.status = status
    row.reason = result.reason[:1000] if result.reason else None
    row.candidate_id = result.candidate_id
    row.application_id = result.application_id
    row.decided_at = utc_now()
    row.set_audit_mixin_on_update(RECRUITMENT_ACTOR)
    INBOUND_EMAILS.labels(outcome).inc()
    logger.info(
        "Application mail %s: %s%s", row.message_id, status.value, f" ({row.reason})" if row.reason else "",
        extra={"event": "mail_intake_result", "inbound_email_id": row.id, "outcome": outcome, "job_code": row.job_code},
    )
