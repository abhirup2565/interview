"""The screenings API: who may see them, the detail with every criterion, and re-running one."""

from decimal import Decimal

import pytest

from app.models.screening import (
    CriterionOutcome,
    CriterionType,
    Screening,
    ScreeningResult,
    ScreeningStatus,
    Suggestion,
)
from tests.tokens import recruitment_token

API = "/api/v1/screenings"
READ = ["SCREENING:READ"]
UPDATE = ["SCREENING:READ", "SCREENING:UPDATE"]


def bearer(perms):
    return {"Authorization": f"Bearer {recruitment_token(perms=perms)}"}


@pytest.fixture
def screenings(db):
    """Two applications to one job: one scored, one that failed."""
    done = Screening(application_id=11, job_id=20, job_code="JOB-2026-0010", status=ScreeningStatus.DONE,
                     score=Decimal("75.00"), pass_mark=60, suggestion=Suggestion.PASS, model="gemini-3.6-flash")
    done.set_audit_mixin_on_create("RECRUITMENT")
    done.results = [
        ScreeningResult(resume_criteria_id=4, category="Skills", question="Python used in production",
                        type=CriterionType.WEIGHTED, expected_answer="PyTorch", weightage=50,
                        outcome=CriterionOutcome.PARTLY_MET, found="PyTorch only listed",
                        evidence="Skills: Python, PyTorch", points=Decimal("25.00")),
        ScreeningResult(resume_criteria_id=9, category="Experience", question="Years of relevant experience",
                        type=CriterionType.RANGE, expected_min=Decimal(4), expected_max=Decimal(9), weightage=50,
                        outcome=CriterionOutcome.MET, found="12 years", evidence="12 years of experience",
                        note="above range (12)", points=Decimal("50.00")),
    ]
    for result in done.results:
        result.set_audit_mixin_on_create("SCREENER")
    failed = Screening(application_id=12, job_id=20, job_code="JOB-2026-0010", status=ScreeningStatus.FAILED,
                       reason="Gave up after 5 tries: Gemini answered 429", attempts=4)
    failed.set_audit_mixin_on_create("RECRUITMENT")
    db.add_all([done, failed])
    db.commit()
    return done, failed


def test_a_token_and_the_read_permission_are_needed(client, screenings):
    assert client.get(API).status_code == 401
    assert client.get(API, headers=bearer([])).status_code == 403                       # signed in, no permission
    assert client.get(API, headers=bearer(["INBOUND_EMAIL:READ"])).status_code == 403    # another service's
    assert client.get(API, headers=bearer(READ)).status_code == 200


def test_the_list_with_filters(client, screenings):
    done, failed = screenings
    body = client.get(API, headers=bearer(READ)).json()
    assert body["total_records"] == 2
    assert [s["application_id"] for s in body["data"]] == [12, 11]  # newest first

    def ids(**params):
        return [s["id"] for s in client.get(API, params=params, headers=bearer(READ)).json()["data"]]

    assert ids(application_id=11) == [done.id]
    assert ids(status="FAILED") == [failed.id]
    assert ids(suggestion="PASS") == [done.id]
    assert ids(job_code="job-2026-0010") == [failed.id, done.id]
    assert ids(job_code="JOB-1") == []
    assert client.get(API, params={"status": "MAYBE"}, headers=bearer(READ)).status_code == 422


def test_the_detail_shows_every_criterion_with_its_quote(client, screenings):
    done, _ = screenings
    data = client.get(f"{API}/{done.id}", headers=bearer(READ)).json()["data"]
    assert (data["status"], data["score"], data["pass_mark"], data["suggestion"]) == ("DONE", "75.00", 60, "PASS")
    assert [(r["question"], r["outcome"], r["points"], r["evidence"], r["note"]) for r in data["results"]] == [
        ("Python used in production", "PARTLY_MET", "25.00", "Skills: Python, PyTorch", None),
        ("Years of relevant experience", "MET", "50.00", "12 years of experience", "above range (12)"),
    ]
    assert client.get(f"{API}/999", headers=bearer(READ)).status_code == 404


def test_rerunning_needs_the_update_permission(client, screenings):
    _, failed = screenings
    assert client.post(f"{API}/{failed.id}/rerun", headers=bearer(READ)).status_code == 403

    response = client.post(f"{API}/{failed.id}/rerun", headers=bearer(UPDATE))
    assert response.status_code == 200
    data = response.json()["data"]
    assert (data["status"], data["attempts"], data["modified_by"]) == ("PENDING", 0, "EMP002")
    assert data["next_attempt_at"] is not None

    # Already waiting: asking again changes nothing.
    assert client.post(f"{API}/{failed.id}/rerun", headers=bearer(UPDATE)).status_code == 409


def test_a_done_screening_keeps_its_result_until_the_rerun_finishes(client, screenings, db):
    done, _ = screenings
    data = client.post(f"{API}/{done.id}/rerun", headers=bearer(UPDATE)).json()["data"]
    assert (data["status"], data["score"], len(data["results"])) == ("PENDING", "75.00", 2)
