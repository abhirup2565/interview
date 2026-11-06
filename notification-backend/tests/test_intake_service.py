"""Recording application mails, and applying Recruitment's answer."""

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.documents import LocalDocumentStorage
from app.events import EventEnvelope
from app.intake.events import IntakeEventType
from app.intake.service import MailIntakeService, handle_intake_result
from app.models.events import OutboxEvent
from app.models.intake import InboundEmail, InboundEmailStatus
from tests.mail_builder import PDF, build_mail

MB = 1024 * 1024


@pytest.fixture
def storage(tmp_path):
    return LocalDocumentStorage(tmp_path)


@pytest.fixture
def intake(db, storage):
    return MailIntakeService(db, storage, 5 * MB)


def test_a_valid_mail_is_forwarded_with_its_resume(intake, storage, db):
    row = intake.receive(build_mail())

    assert row.status == InboundEmailStatus.FORWARDED and row.reason is None
    assert (row.job_code, row.first_name, row.last_name, row.phone) == ("JOB-2026-0011", "Asha", "Rao", "+919820011111")
    assert row.created_by == "MAIL_INTAKE"
    with storage.open(row.cv_key) as stream:
        assert stream.read() == PDF                      # saved under a random name in CV/inbound/
    assert row.cv_key.startswith("CV/inbound/") and row.cv_filename == "Asha_Rao_CV.pdf"

    [event] = db.scalars(select(OutboxEvent)).all()      # in the same transaction as the row
    envelope = EventEnvelope.model_validate(event.payload)
    assert envelope.event_type == IntakeEventType.RESUME_RECEIVED
    assert envelope.payload["email"] == "asha.rao@example.com"
    assert envelope.payload["inbound_email_id"] == row.id
    assert envelope.payload["cv_key"] == row.cv_key


def test_an_invalid_mail_is_rejected_with_reasons(intake, storage, db, tmp_path):
    row = intake.receive(build_mail(body="job id: JOB-2026-0011", attachments=()))

    assert row.status == InboundEmailStatus.REJECTED
    assert row.reason == "'first name' is missing; 'last name' is missing; 'phone no' is missing; no PDF resume is attached"
    assert row.cv_key is None and row.decided_at is not None
    assert db.scalar(select(OutboxEvent)) is None        # nothing sent to Recruitment
    assert not any(tmp_path.rglob("*.pdf"))


def test_the_same_mail_read_twice_is_recorded_once(intake, db):
    first = intake.receive(build_mail())
    second = intake.receive(build_mail())
    assert second.id == first.id
    assert len(db.scalars(select(InboundEmail)).all()) == 1
    assert len(db.scalars(select(OutboxEvent)).all()) == 1


def result(row, outcome, **extra):
    return EventEnvelope(event_type=IntakeEventType.APPLICATION_INTAKE_RESULT,
                         payload={"inbound_email_id": row.id, "outcome": outcome, **extra})


@pytest.mark.parametrize("outcome, status, reason", [
    ("ACCEPTED", InboundEmailStatus.ACCEPTED, None),
    ("DUPLICATE", InboundEmailStatus.DUPLICATE, "Asha Rao already applied to JOB-2026-0011"),
    ("REJECTED", InboundEmailStatus.REJECTED, "job JOB-2026-0011 is not open for applications"),
])
def test_recruitments_answer_sets_the_final_status(intake, outcome, status, reason):
    row = intake.receive(build_mail())
    session = SessionLocal()
    try:
        handle_intake_result(session, result(row, outcome, reason=reason, candidate_id=7, application_id=9))
        session.commit()
        saved = session.get(InboundEmail, row.id)
        assert (saved.status, saved.reason, saved.modified_by) == (status, reason, "RECRUITMENT")
        assert (saved.candidate_id, saved.application_id) == (7, 9)
        assert saved.decided_at is not None

        # A second answer (e.g. a redelivery) changes nothing.
        handle_intake_result(session, result(row, "REJECTED", reason="late"))
        session.commit()
        assert session.get(InboundEmail, row.id).status == status
    finally:
        session.close()


def test_an_answer_for_an_unknown_mail_is_ignored(db):
    handle_intake_result(db, EventEnvelope(event_type="application.intake_result",
                                           payload={"inbound_email_id": 999, "outcome": "ACCEPTED"}))
