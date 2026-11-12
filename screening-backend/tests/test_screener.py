"""The screening pipeline end to end, with fakes for Recruitment and the AI model, a real PDF in a
temporary documents folder, and the real database and outbox."""

from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from opentelemetry.sdk.trace import TracerProvider
from sqlalchemy import select

from app.clients.recruitment import RecruitmentError
from app.core.database import SessionLocal
from app.documents import LocalDocumentStorage
from app.events import EventEnvelope
from app.messaging import Consumer
from app.messaging.handlers import HANDLERS
from app.models.events import OutboxEvent
from app.models.screening import Screening, ScreeningStatus
from app.screening.reader import CvReaderError
from app.screening.scoring import Reading
from app.screening.screener import LEASE, Screener
from tests.pdf_builder import ASHA_CV, SCANNED_CV, text_pdf

NOW = datetime(2026, 11, 10, 9, 0)
RETRIES = (30, 120)


def criterion(id_, type_, question, weightage=None, **expected):
    return {"resume_criteria_id": id_, "category": "c", "question": question, "type": type_, "weightage": weightage,
            "expected_min": None, "expected_max": None, "expected_yes_no": None, "expected_answer": None, **expected}


def screening_input(application_id=1, criteria=None, pass_mark=50, cv_key="CV/inbound/1.pdf"):
    return {
        "application_id": application_id, "cv_key": cv_key, "cv_filename": "cv.pdf",
        "job": {"id": 20, "job_code": "JOB-2026-0010", "version": 1, "title": "ML Engineer", "resume_pass_mark": pass_mark},
        "criteria": criteria if criteria is not None else [
            criterion(1, "YES_NO", "Degree in CS", 20, expected_yes_no=True),
            criterion(2, "RANGE", "Years of experience", 30, expected_min="4.00", expected_max="9.00"),
            criterion(3, "WEIGHTED", "Python in production", 50, expected_answer="PyTorch"),
            criterion(4, "YES_NO", "Data certification", None, expected_yes_no=False),
        ],
        "candidate": {"first_name": "Asha", "last_name": "Rao", "email": "asha.rao@example.com", "phone": "+919820011111"},
    }


class FakeRecruitment:
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = answer or screening_input(), error, 0

    def screening_input(self, application_id):
        self.calls += 1
        if self.error:
            raise self.error
        return self.answer


class FakeReader:
    model = "fake-model"

    def __init__(self, readings=None, error=None):
        self.readings, self.error, self.texts = readings, error, []

    def read(self, cv_text, criteria, job_title=""):
        self.texts.append(cv_text)
        self.job_title = job_title
        if self.error:
            raise self.error
        return self.readings


GOOD_READINGS = {
    1: Reading(answer="yes", found="B.Tech CS", evidence="B.Tech in Computer Science, 2019"),
    2: Reading(value=Decimal(6), found="6 years", evidence="6 years of experience"),
    3: Reading(level="PARTIAL", found="Python, PyTorch listed", evidence="Skills: Python, PyTorch"),
    4: Reading(answer="no", found="none listed", evidence="Education: B.Tech in Computer Science"),
}


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


@pytest.fixture
def setup(tmp_path):
    storage = LocalDocumentStorage(tmp_path)
    storage.save("CV/inbound/1.pdf", __import__("io").BytesIO(text_pdf(ASHA_CV)))
    clock = Clock()

    def make(recruitment=None, reader=None):
        return Screener(SessionLocal, recruitment or FakeRecruitment(), storage, reader or FakeReader(GOOD_READINGS),
                        retry_seconds=RETRIES, max_chars=20_000, clock=clock)

    return make, storage, clock


def queue(db, application_id=1, event_id="11111111-1111-1111-1111-111111111111"):
    """application.received, handled like the worker does (a fresh session, then this test's ends its snapshot)."""
    body = EventEnvelope(event_id=event_id, event_type="application.received", payload={
        "application_id": application_id, "candidate_id": 7, "job_id": 20, "job_code": "JOB-2026-0010",
        "cv_key": "CV/inbound/1.pdf", "received_at": "2026-11-09T10:00:00",
    }).model_dump_json().encode()
    outcome = Consumer(SessionLocal, HANDLERS).process(body)
    db.rollback()
    return outcome


def screening(db):
    db.rollback()
    return db.scalar(select(Screening))


def completed_events(db):
    db.rollback()
    return [EventEnvelope.model_validate(e.payload).payload for e in db.scalars(select(OutboxEvent))
            if e.event_type == "screening.completed"]


def make_due(db, clock):
    """The handler stamps the real time; move the test clock past it."""
    clock.now = screening(db).next_attempt_at + timedelta(seconds=1)


# ---------- Queueing ----------

def test_a_new_application_queues_one_screening(db):
    assert queue(db) == "processed"
    row = screening(db)
    assert (row.application_id, row.job_code, row.status, row.attempts) == (1, "JOB-2026-0010", "PENDING", 0)
    assert row.created_by == "RECRUITMENT"
    assert queue(db) == "duplicate"  # the same message again: the inbox table skips it
    # Another event for the same application: handled, but still one screening.
    assert queue(db, event_id="22222222-2222-2222-2222-222222222222") == "processed"
    db.rollback()
    assert len(db.scalars(select(Screening)).all()) == 1


def test_the_screening_keeps_the_messages_trace(db, monkeypatch):
    from app.core import telemetry

    tracer = TracerProvider().get_tracer("test")
    monkeypatch.setattr(telemetry, "tracer", tracer)
    queue(db)
    row = screening(db)
    assert row.traceparent and row.traceparent.startswith("00-")


# ---------- A full screening ----------

def test_a_cv_is_read_scored_and_announced(db, setup):
    make, _, clock = setup
    queue(db)
    make_due(db, clock)
    reader = FakeReader(GOOD_READINGS)

    assert make(reader=reader).run_once() == 1

    row = screening(db)
    # 20 (degree) + 30 (6 years) + 25 (Python, PyTorch only listed: half) = 75; the certification never counts.
    assert (row.status, row.score, row.pass_mark, row.suggestion, row.model) == ("DONE", Decimal("75.00"), 50, "PASS", "fake-model")
    assert [(r.question, r.outcome, r.points) for r in row.results] == [
        ("Degree in CS", "MET", Decimal("20.00")),
        ("Years of experience", "MET", Decimal("30.00")),
        ("Python in production", "PARTLY_MET", Decimal("25.00")),
        ("Data certification", "NOT_REQUIRED", Decimal("0.00")),
    ]
    assert row.results[0].evidence == "B.Tech in Computer Science, 2019"
    assert (row.completed_at, row.next_attempt_at, row.created_by, row.modified_by) == (clock.now, None, "RECRUITMENT", "SCREENER")

    # The model never saw who the candidate is.
    [sent] = reader.texts
    assert "Asha" not in sent and "Rao" not in sent and "asha.rao@example.com" not in sent and "98200" not in sent
    assert "Trained PyTorch models" in sent
    assert reader.job_title == "ML Engineer"  # so "relevant experience" means relevant to this job

    assert completed_events(db) == [{
        "screening_id": row.id, "application_id": 1, "job_code": "JOB-2026-0010", "status": "DONE",
        "score": "75.00", "pass_mark": 50, "suggestion": "PASS", "reason": None,
    }]


def test_screening_the_same_cv_again_replaces_the_results(db, setup):
    """A re-run of a DONE screening: the new results take the old ones' place (same criteria)."""
    from app.screening.service import ScreeningService

    make, _, clock = setup
    queue(db)
    make_due(db, clock)
    screener = make()
    screener.run_once()
    old_ids = [r.id for r in screening(db).results]

    ScreeningService(db).rerun(screening(db).id)
    clock.now = screening(db).next_attempt_at + timedelta(seconds=1)
    screener.reader = FakeReader({**GOOD_READINGS, 3: Reading(level="FULL", found="PyTorch in a role",
                                                              evidence="Trained PyTorch models for resume matching")})
    assert screener.run_once() == 1

    row = screening(db)
    assert (row.status, row.score, row.attempts) == ("DONE", Decimal("100.00"), 0)  # Python now FULL: 50 instead of 25
    assert len(row.results) == 4 and not set(old_ids) & {r.id for r in row.results}
    assert len(completed_events(db)) == 2  # Recruitment hears about both


def test_an_unexpected_error_is_retried_on_schedule(db, setup):
    make, _, clock = setup
    queue(db)
    make_due(db, clock)

    class Broken(FakeReader):
        def read(self, cv_text, criteria, job_title=""):
            raise KeyError("a bug")

    make(reader=Broken()).run_once()
    row = screening(db)
    assert (row.status, row.attempts, row.last_error) == ("PENDING", 1, "Unexpected error: KeyError")
    assert row.next_attempt_at == clock.now + timedelta(seconds=30)  # not the 10-minute lease


def test_a_made_up_quote_counts_as_not_found(db, setup):
    make, _, clock = setup
    queue(db)
    make_due(db, clock)
    readings = {**GOOD_READINGS, 3: Reading(level="FULL", found="PyTorch", evidence="Led the PyTorch core team at Meta")}

    make(reader=FakeReader(readings)).run_once()

    row = screening(db)
    python = row.results[2]
    assert (python.outcome, python.points, python.evidence) == ("NOT_FOUND", Decimal("0.00"), None)
    assert row.score == Decimal("50.00")  # 20 + 30 + 0: still exactly the pass mark
    assert row.suggestion == "PASS"


def test_criteria_the_model_skipped_count_as_not_found(db, setup):
    make, _, clock = setup
    queue(db)
    make_due(db, clock)
    make(reader=FakeReader({1: GOOD_READINGS[1]})).run_once()
    row = screening(db)
    assert [r.outcome for r in row.results] == ["MET", "NOT_FOUND", "NOT_FOUND", "NOT_REQUIRED"]
    assert (row.score, row.suggestion) == (Decimal("20.00"), "BELOW")


def test_no_pass_mark_gives_a_score_only(db, setup):
    make, _, clock = setup
    queue(db)
    make_due(db, clock)
    make(recruitment=FakeRecruitment(screening_input(pass_mark=None))).run_once()
    row = screening(db)
    assert (row.status, row.score, row.suggestion) == ("DONE", Decimal("75.00"), None)


# ---------- Nothing to score ----------

def test_a_job_without_resume_criteria(db, setup):
    make, _, clock = setup
    queue(db)
    make_due(db, clock)
    reader = FakeReader(GOOD_READINGS)
    make(recruitment=FakeRecruitment(screening_input(criteria=[])), reader=reader).run_once()

    row = screening(db)
    assert (row.status, row.score, row.reason) == ("NO_CRITERIA", None, "The job has no resume criteria to screen against")
    assert reader.texts == []  # the model wasn't asked
    assert completed_events(db)[0]["status"] == "NO_CRITERIA"


def test_a_scanned_cv_is_unreadable(db, setup):
    make, storage, clock = setup
    storage.save("CV/inbound/1.pdf", __import__("io").BytesIO(text_pdf(SCANNED_CV)))
    queue(db)
    make_due(db, clock)
    reader = FakeReader(GOOD_READINGS)
    make(reader=reader).run_once()

    row = screening(db)
    assert row.status == "UNREADABLE" and "scanned image" in row.reason
    assert reader.texts == []


# ---------- Retries and failures ----------

def test_a_rate_limit_is_retried_later_then_gives_up(db, setup):
    make, _, clock = setup
    queue(db)
    make_due(db, clock)
    busy = make(reader=FakeReader(error=CvReaderError("Gemini answered 429: quota", retryable=True, kind="rate_limited")))

    busy.run_once()
    row = screening(db)
    assert (row.status, row.attempts, row.next_attempt_at) == ("PENDING", 1, clock.now + timedelta(seconds=30))
    assert "429" in row.last_error

    assert busy.run_once() == 0  # not due yet
    clock.now += timedelta(seconds=31)
    busy.run_once()
    row = screening(db)
    assert (row.attempts, row.next_attempt_at) == (2, clock.now + timedelta(seconds=120))

    clock.now += timedelta(seconds=121)
    busy.run_once()  # the third failure: no waits left
    row = screening(db)
    assert (row.status, row.next_attempt_at) == ("FAILED", None)
    assert row.reason.startswith("Gave up after 3 tries: Gemini answered 429")
    assert completed_events(db)[0]["status"] == "FAILED"


def test_a_retry_that_then_works(db, setup):
    make, _, clock = setup
    queue(db)
    make_due(db, clock)
    reader = FakeReader(GOOD_READINGS, error=CvReaderError("overloaded", retryable=True, kind="unavailable"))
    screener = make(reader=reader)
    screener.run_once()
    reader.error = None
    clock.now += timedelta(seconds=31)
    screener.run_once()
    assert screening(db).status == "DONE"


def test_errors_waiting_cant_fix_fail_at_once(db, setup):
    make, _, clock = setup
    queue(db)
    make_due(db, clock)
    gone = FakeRecruitment(error=RecruitmentError("Recruitment answered 404: Application 1 not found", 404))
    make(recruitment=gone).run_once()
    row = screening(db)
    assert (row.status, row.attempts) == ("FAILED", 0)
    assert "Application 1 not found" in row.reason


def test_recruitment_down_is_retried(db, setup):
    make, _, clock = setup
    queue(db)
    make_due(db, clock)
    make(recruitment=FakeRecruitment(error=RecruitmentError("could not be reached"))).run_once()
    assert (screening(db).status, screening(db).attempts) == ("PENDING", 1)


def test_a_missing_cv_file_is_retried(db, setup):
    make, _, clock = setup
    queue(db)
    make_due(db, clock)
    make(recruitment=FakeRecruitment(screening_input(cv_key="CV/inbound/missing.pdf"))).run_once()
    row = screening(db)
    assert (row.status, row.attempts) == ("PENDING", 1) and "isn't there" in row.last_error


def test_a_claimed_screening_comes_back_after_the_lease(db, setup):
    """A worker that dies mid-screening leaves the row claimed; after LEASE another worker takes it."""
    make, _, clock = setup
    queue(db)
    make_due(db, clock)
    screener = make()
    assert screener._claim() == [screening(db).id]  # claimed, then "the worker dies"
    assert screener._claim() == []                   # nobody else takes it meanwhile
    clock.now += LEASE + timedelta(seconds=1)
    assert screener.run_once() == 1 and screening(db).status == "DONE"
