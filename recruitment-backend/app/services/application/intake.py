"""Creates candidates and applications from application mails (the resume.received event).

Runs in the worker, inside the consumer's transaction (app/messaging/consumer.py): the
candidate, the application and the outbox events below are committed together with the
inbox row, or not at all.

    resume.received
      ├─ no published version of the job      → REJECTED  "job JOB-… is not open for applications"
      ├─ candidate: find by email, else create; update name and phone to this mail's
      ├─ already applied to this job code     → DUPLICATE "Asha Rao already applied to JOB-… on 06 Nov 2026"
      └─ new application (RECEIVED)           → ACCEPTED, and application.received for later services
    every case → application.intake_result back to Notification
"""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.metrics import APPLICATIONS_RECEIVED
from app.core.telemetry import set_span_attributes
from app.events import EventEnvelope, record_event
from app.models.application import Application, ApplicationStatus, ApplicationStatusCode
from app.models.candidate import Candidate, CandidateSource
from app.models.job import Job, JobStatus, JobStatusCode
from app.services.application.events import (
    AGGREGATE_TYPE,
    ApplicationEventType,
    ApplicationIntakeResult,
    ApplicationReceived,
    IntakeOutcome,
    ResumeReceived,
)

logger = logging.getLogger(__name__)

INTAKE_ACTOR = "MAIL_INTAKE"  # created_by / modified_by of rows made from mails


def live_job(db: Session, job_code: str) -> Job | None:
    """The published version of a job code (the one candidates can apply to)."""
    return db.scalar(
        select(Job)
        .join(JobStatus, JobStatus.id == Job.job_status_id)
        .where(Job.job_code == job_code, JobStatus.code == JobStatusCode.PUBLISHED.value)
        .order_by(Job.version.desc())
        .limit(1)
    )


def handle_resume_received(db: Session, envelope: EventEnvelope) -> None:
    mail = ResumeReceived.model_validate(envelope.payload)
    set_span_attributes(**{"job.code": mail.job_code, "inbound_email.id": mail.inbound_email_id})

    job = live_job(db, mail.job_code)
    if job is None:
        exists = db.scalar(select(Job.id).where(Job.job_code == mail.job_code).limit(1)) is not None
        reason = f"job {mail.job_code} is not open for applications" if exists else f"there is no job {mail.job_code}"
        _answer(db, mail, IntakeOutcome.REJECTED, reason)
        return

    candidate = db.scalar(select(Candidate).where(Candidate.email == mail.email).with_for_update())
    if candidate is None:
        candidate = Candidate(first_name=mail.first_name, last_name=mail.last_name, email=mail.email,
                              phone=mail.phone, source=CandidateSource.EMAIL)
        candidate.set_audit_mixin_on_create(INTAKE_ACTOR)
        db.add(candidate)
        db.flush()  # its id
    elif (candidate.first_name, candidate.last_name, candidate.phone) != (mail.first_name, mail.last_name, mail.phone):
        candidate.first_name, candidate.last_name, candidate.phone = mail.first_name, mail.last_name, mail.phone
        candidate.set_audit_mixin_on_update(INTAKE_ACTOR)

    existing = db.scalar(
        select(Application).where(Application.candidate_id == candidate.id, Application.job_code == mail.job_code)
    )
    if existing is not None:
        reason = f"{candidate.full_name} already applied to {mail.job_code} on {existing.received_at:%d %b %Y}"
        _answer(db, mail, IntakeOutcome.DUPLICATE, reason, candidate_id=candidate.id, application_id=existing.id)
        return

    received = db.scalar(select(ApplicationStatus).where(ApplicationStatus.code == ApplicationStatusCode.RECEIVED.value))
    if received is None:
        raise RuntimeError("application_statuses is not seeded (seed/application/01_application_statuses.sql)")
    application = Application(
        candidate_id=candidate.id,
        job_id=job.id,
        job_code=job.job_code,
        application_status_id=received.id,
        cv_key=mail.cv_key,
        cv_filename=mail.cv_filename,
        inbound_email_id=mail.inbound_email_id,
        received_at=mail.received_at,
    )
    application.set_audit_mixin_on_create(INTAKE_ACTOR)
    db.add(application)
    db.flush()

    record_event(db, ApplicationEventType.APPLICATION_RECEIVED, AGGREGATE_TYPE, application.id, ApplicationReceived(
        application_id=application.id, candidate_id=candidate.id, job_id=job.id, job_code=job.job_code,
        cv_key=application.cv_key, received_at=application.received_at,
    ))
    _answer(db, mail, IntakeOutcome.ACCEPTED, None, candidate_id=candidate.id, application_id=application.id)


def _answer(db: Session, mail: ResumeReceived, outcome: IntakeOutcome, reason: str | None,
            candidate_id: int | None = None, application_id: int | None = None) -> None:
    """The answer to Notification for this mail (application.intake_result), via the outbox."""
    record_event(
        db, ApplicationEventType.APPLICATION_INTAKE_RESULT, AGGREGATE_TYPE, application_id or mail.inbound_email_id,
        ApplicationIntakeResult(inbound_email_id=mail.inbound_email_id, outcome=outcome, reason=reason,
                                candidate_id=candidate_id, application_id=application_id),
    )
    APPLICATIONS_RECEIVED.labels(outcome.value.lower()).inc()
    logger.info(
        "Application mail %s for %s: %s%s", mail.message_id, mail.job_code, outcome.value,
        f" ({reason})" if reason else "",
        extra={"event": "application_intake", "outcome": outcome.value, "job_code": mail.job_code,
               "candidate_id": candidate_id, "application_id": application_id},
    )
