"""Candidates and applications from application mails (the resume.received event), and the
read-only API over them."""

import io
from datetime import datetime

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.events import EventEnvelope
from app.main import app
from app.messaging import Consumer
from app.messaging.handlers import HANDLERS
from app.models.application import Application
from app.models.candidate import Candidate
from app.models.events import OutboxEvent
from app.routes.candidate.candidate import get_application_service
from app.services.application.application_service import ApplicationService
from app.services.documents import DocumentService, LocalDocumentStorage
from tests.conftest import run_seed_files
from tests.job_helpers import RECRUITER, approve, as_user, make_job, submit, world  # noqa: F401  (fixture)

API = "/api/v1"


@pytest.fixture
def open_job(world):  # noqa: F811
    """A published job candidates can apply to."""
    run_seed_files("application")
    job = make_job(world)
    submit(world, job)
    approve(world, job)
    with as_user(RECRUITER):
        return world.jobs.publish(job.id)


def mail_event(job_code, inbound_email_id=1, email="asha.rao@example.com", first_name="Asha", phone="+919820011111"):
    envelope = EventEnvelope(event_type="resume.received", payload={
        "inbound_email_id": inbound_email_id, "message_id": f"<m{inbound_email_id}@x>", "email": email,
        "first_name": first_name, "last_name": "Rao", "phone": phone, "job_code": job_code,
        "cv_key": f"CV/inbound/{inbound_email_id}.pdf", "cv_filename": "Asha_Rao_CV.pdf",
        "received_at": datetime(2026, 11, 6, 9, 30).isoformat(),
    })
    return envelope.model_dump_json().encode()


def consume(db, body):
    """Handle one message like the worker does (its own session and commit), then end the test
    session's snapshot so it sees what the worker committed (MySQL's REPEATABLE READ)."""
    outcome = Consumer(SessionLocal, HANDLERS).process(body)
    db.rollback()
    return outcome


def answers(db, event_type):
    return [EventEnvelope.model_validate(e.payload).payload
            for e in db.scalars(select(OutboxEvent).order_by(OutboxEvent.id))
            if e.event_type == event_type]


def test_a_mail_for_an_open_job_creates_the_candidate_and_application(db, open_job):
    assert consume(db, mail_event(open_job.job_code)) == "processed"

    candidate = db.scalar(select(Candidate))
    assert (candidate.first_name, candidate.last_name, candidate.email, candidate.phone) == (
        "Asha", "Rao", "asha.rao@example.com", "+919820011111")
    assert candidate.created_by == "MAIL_INTAKE"
    application = db.scalar(select(Application))
    assert (application.candidate_id, application.job_id, application.job_code) == (candidate.id, open_job.id, open_job.job_code)
    assert application.status.code == "RECEIVED"
    assert (application.cv_key, application.inbound_email_id) == ("CV/inbound/1.pdf", 1)

    [result] = answers(db, "application.intake_result")
    assert result == {"inbound_email_id": 1, "outcome": "ACCEPTED", "reason": None,
                      "candidate_id": candidate.id, "application_id": application.id}
    [received] = answers(db, "application.received")
    assert received["application_id"] == application.id and received["job_code"] == open_job.job_code


def test_applying_again_to_the_same_job_is_a_duplicate(db, open_job):
    consume(db, mail_event(open_job.job_code, inbound_email_id=1))
    consume(db, mail_event(open_job.job_code, inbound_email_id=2, first_name="Ashaa", phone="+919800000000"))

    assert len(db.scalars(select(Application)).all()) == 1
    candidate = db.scalar(select(Candidate))
    assert (candidate.first_name, candidate.phone, candidate.modified_by) == ("Ashaa", "+919800000000", "MAIL_INTAKE")
    duplicate = answers(db, "application.intake_result")[-1]
    assert duplicate["outcome"] == "DUPLICATE"
    assert duplicate["reason"] == f"Ashaa Rao already applied to {open_job.job_code} on 06 Nov 2026"
    assert duplicate["application_id"] == db.scalar(select(Application.id))


def test_mails_for_jobs_that_are_not_open_are_rejected(db, world):  # noqa: F811
    run_seed_files("application")
    draft = make_job(world)
    consume(db, mail_event(draft.job_code, inbound_email_id=1))
    consume(db, mail_event("JOB-2099-0001", inbound_email_id=2))

    reasons = [a["reason"] for a in answers(db, "application.intake_result")]
    assert reasons == [f"job {draft.job_code} is not open for applications", "there is no job JOB-2099-0001"]
    assert db.scalar(select(Candidate)) is None and db.scalar(select(Application)) is None


def test_one_candidate_can_apply_to_several_jobs(db, world, open_job):  # noqa: F811
    second = make_job(world, title="Data Engineer")
    submit(world, second)
    approve(world, second)
    with as_user(RECRUITER):
        world.jobs.publish(second.id)

    consume(db, mail_event(open_job.job_code, inbound_email_id=1))
    consume(db, mail_event(second.job_code, inbound_email_id=2))
    assert len(db.scalars(select(Candidate)).all()) == 1
    assert {a.job_code for a in db.scalars(select(Application))} == {open_job.job_code, second.job_code}


def test_the_same_event_delivered_twice_creates_one_application(db, open_job):
    body = mail_event(open_job.job_code)
    assert consume(db, body) == "processed"
    assert consume(db, body) == "duplicate"   # the inbox table: not even a DUPLICATE answer is sent again
    assert len(db.scalars(select(Application)).all()) == 1
    assert len(answers(db, "application.intake_result")) == 1


# ---------- API ----------

def test_candidates_and_applications_api(client, admin_headers, db, open_job, tmp_path):
    consume(db, mail_event(open_job.job_code))
    storage = LocalDocumentStorage(tmp_path)
    storage.save("CV/inbound/1.pdf", io.BytesIO(b"%PDF-1.4 cv"), "application/pdf")
    def service_with_test_storage():
        session = SessionLocal()
        try:
            yield ApplicationService(session, DocumentService(storage))
        finally:
            session.close()  # an open session would keep a lock and block dropping the test database

    app.dependency_overrides[get_application_service] = service_with_test_storage
    try:
        candidates = client.get(f"{API}/candidates", params={"search": "asha"}, headers=admin_headers).json()
        assert candidates["total_records"] == 1
        candidate = candidates["data"][0]
        assert candidate["source"] == "EMAIL"
        assert [(a["job_code"], a["status"], a["job_title"]) for a in candidate["applications"]] == [
            (open_job.job_code, "RECEIVED", open_job.title)]

        applications = client.get(f"{API}/applications", params={"job_code": open_job.job_code}, headers=admin_headers).json()
        assert applications["total_records"] == 1
        application = applications["data"][0]
        assert application["candidate"]["email"] == "asha.rao@example.com"
        assert (application["status_name"], application["cv_filename"]) == ("Received", "Asha_Rao_CV.pdf")
        assert client.get(f"{API}/applications", params={"job_code": "JOB-2099-0001"}, headers=admin_headers).json()["total_records"] == 0

        cv = client.get(f"{API}/applications/{application['id']}/cv", headers=admin_headers)
        assert cv.status_code == 200 and cv.content == b"%PDF-1.4 cv"
        assert "Asha_Rao_CV.pdf" in cv.headers["content-disposition"]
        assert client.get(f"{API}/applications/999/cv", headers=admin_headers).status_code == 404
    finally:
        app.dependency_overrides.clear()
