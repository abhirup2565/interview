"""The screening call's analysis from the Screening service (call_analysis.completed), kept on
the application and shown in the API."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.events import EventEnvelope
from tests.job_helpers import world  # noqa: F401  (fixture)
from tests.test_application_intake import consume, open_job  # noqa: F401  (fixture)
from tests.test_screening_results import applications

API = "/api/v1"


def call_analysis_completed(application_id, status="DONE", score="62.50", complete=True, reason=None, occurred_at=None):
    envelope = EventEnvelope(event_type="call_analysis.completed", payload={
        "analysis_id": 1, "invitation_id": 2, "application_id": application_id, "job_code": "JOB-2026-0001",
        "status": status, "score": score, "complete": complete, "reason": reason,
    })
    if occurred_at:
        envelope.occurred_at = occurred_at
    return envelope.model_dump_json().encode()


def test_the_call_outcome_is_kept_on_the_application(db, open_job):  # noqa: F811
    [application] = applications(db, open_job, "a@example.com")
    assert application.call_status is None

    assert consume(db, call_analysis_completed(application.id, complete=False)) == "processed"
    db.refresh(application)
    assert (application.call_status, application.call_score, application.call_complete) == ("DONE", Decimal("62.50"), False)
    assert application.call_analysed_at is not None and application.modified_by == "SCREENING"
    assert application.status.code == "RECEIVED"  # a suggestion: nothing decides for HR


def test_a_late_older_call_result_is_ignored(db, open_job):  # noqa: F811
    [application] = applications(db, open_job, "a@example.com")
    now = datetime.now(timezone.utc)
    consume(db, call_analysis_completed(application.id, score="70.00", occurred_at=now))
    consume(db, call_analysis_completed(application.id, status="FAILED", score=None, reason="quota",
                                        occurred_at=now - timedelta(minutes=5)))
    db.refresh(application)
    assert (application.call_status, application.call_score) == ("DONE", Decimal("70.00"))


def test_an_unknown_application_is_ignored(db, open_job):  # noqa: F811
    assert consume(db, call_analysis_completed(999)) == "processed"


def test_the_api_shows_the_call_summary(client, admin_headers, db, open_job):  # noqa: F811
    a, b = applications(db, open_job, "a@example.com", "b@example.com")
    consume(db, call_analysis_completed(b.id))
    assert client.get(f"{API}/applications/{a.id}", headers=admin_headers).json()["data"]["call"] is None
    call = client.get(f"{API}/applications/{b.id}", headers=admin_headers).json()["data"]["call"]
    assert {k: call[k] for k in ("status", "score", "complete")} == {"status": "DONE", "score": "62.50", "complete": True}
