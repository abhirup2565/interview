"""The CV screening's outcome from the Screening service (screening.completed), kept on the
application, and the applications list sorted and filtered by it."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

from app.events import EventEnvelope
from app.models.application import Application
from tests.job_helpers import world  # noqa: F401  (fixture)
from tests.test_application_intake import consume, mail_event, open_job  # noqa: F401  (fixture)

API = "/api/v1"


def screening_completed(application_id, status="DONE", score="75.00", pass_mark=60, suggestion="PASS",
                        reason=None, occurred_at=None, event_id=None):
    envelope = EventEnvelope(event_type="screening.completed", payload={
        "screening_id": 1, "application_id": application_id, "job_code": "JOB-2026-0001", "status": status,
        "score": score, "pass_mark": pass_mark, "suggestion": suggestion, "reason": reason,
    })
    if occurred_at:
        envelope.occurred_at = occurred_at
    if event_id:
        envelope.event_id = event_id
    return envelope.model_dump_json().encode()


def applications(db, open_job, *emails):  # noqa: F811
    for number, email in enumerate(emails, start=1):
        assert consume(db, mail_event(open_job.job_code, inbound_email_id=number, email=email)) == "processed"
    return db.scalars(select(Application).order_by(Application.id)).all()


def test_the_outcome_is_kept_on_the_application(db, open_job):  # noqa: F811
    [application] = applications(db, open_job, "a@example.com")
    assert application.screening_status is None

    assert consume(db, screening_completed(application.id)) == "processed"
    db.refresh(application)
    assert (application.screening_status, application.screening_score, application.screening_pass_mark,
            application.screening_suggestion) == ("DONE", Decimal("75.00"), 60, "PASS")
    assert application.screened_at is not None and application.modified_by == "SCREENING"
    assert application.status.code == "RECEIVED"  # a suggestion: nothing decides for HR


def test_a_late_older_result_doesnt_overwrite_a_newer_one(db, open_job):  # noqa: F811
    [application] = applications(db, open_job, "a@example.com")
    now = datetime.now(timezone.utc)
    consume(db, screening_completed(application.id, score="80.00", occurred_at=now))
    consume(db, screening_completed(application.id, status="FAILED", score=None, suggestion=None,
                                    reason="quota", occurred_at=now - timedelta(minutes=5)))
    db.refresh(application)
    assert (application.screening_status, application.screening_score) == ("DONE", Decimal("80.00"))


def test_a_result_for_an_unknown_application_is_ignored(db, open_job):  # noqa: F811
    assert consume(db, screening_completed(999)) == "processed"


def test_results_without_a_score(db, open_job):  # noqa: F811
    [application] = applications(db, open_job, "a@example.com")
    consume(db, screening_completed(application.id, status="UNREADABLE", score=None, pass_mark=60, suggestion=None,
                                    reason="The PDF has no text to read"))
    db.refresh(application)
    assert (application.screening_status, application.screening_score, application.screening_suggestion) == (
        "UNREADABLE", None, None)


def test_the_list_shows_sorts_and_filters_by_screening(client, admin_headers, db, open_job):  # noqa: F811
    a, b, c = applications(db, open_job, "a@example.com", "b@example.com", "c@example.com")
    consume(db, screening_completed(a.id, score="45.00", suggestion="BELOW"))
    consume(db, screening_completed(b.id, score="90.00", suggestion="PASS"))
    # c: not screened yet

    def listed(**params):
        body = client.get(f"{API}/applications", params=params, headers=admin_headers).json()
        return [(item["id"], item["screening"] and item["screening"]["score"]) for item in body["data"]]

    assert listed() == [(c.id, None), (b.id, "90.00"), (a.id, "45.00")]           # newest first
    assert listed(order="score") == [(b.id, "90.00"), (a.id, "45.00"), (c.id, None)]  # unscored last
    assert listed(suggestion="PASS") == [(b.id, "90.00")]
    assert client.get(f"{API}/applications", params={"suggestion": "MAYBE"}, headers=admin_headers).status_code == 422

    one = client.get(f"{API}/applications/{b.id}", headers=admin_headers).json()["data"]["screening"]
    assert {k: one[k] for k in ("status", "score", "pass_mark", "suggestion")} == {
        "status": "DONE", "score": "90.00", "pass_mark": 60, "suggestion": "PASS"}
