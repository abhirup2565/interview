"""Jobs HTTP API: the full flow, validation, file upload/download and permissions."""

import pytest
from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.context import request_context
from app.core.database import SessionLocal, get_db
from app.core.rbac import HR_RECRUITER_ROLE
from app.events import OutboxDispatcher
from app.main import app
from app.routes.job.job import get_job_service
from app.services.documents import DocumentService, LocalDocumentStorage
from app.services.job import JobApprovalObserver, JobService
from app.services.role_access.role_service import RoleService
from app.services.user.user_service import UserService
from tests.conftest import ADMIN_ID, run_seed_files
from tests.test_rbac_api import API, auth

PASSWORD = "password-123"


def ok(response, code=200):
    assert response.status_code == code, response.json()
    return response.json()["data"]


@pytest.fixture
def storage_root(tmp_path):
    """Job routes save JDs under tmp_path instead of backend/storage."""
    def service(db: Session = Depends(get_db)) -> JobService:
        return JobService(db, documents=DocumentService(LocalDocumentStorage(tmp_path)))

    app.dependency_overrides[get_job_service] = service
    yield tmp_path
    app.dependency_overrides.pop(get_job_service, None)


@pytest.fixture
def setup(client, admin_headers, storage_root):
    """Statuses, a one-step template approved by the admin, and a question bank, all via the API."""
    run_seed_files("job")
    h = admin_headers
    authoriser = ok(client.post(f"{API}/authorisers", json={"employee_id": ADMIN_ID, "department": "HR"}, headers=h), 201)
    template = ok(client.post(f"{API}/authorisation-templates", json={"code": "JOB_API"}, headers=h), 201)
    ok(client.post(f"{API}/authorisation-templates/{template['id']}/steps",
                   json={"is_group": False, "authoriser_id": authoriser["id"]}, headers=h), 201)

    category = ok(client.post(f"{API}/question-categories", json={"category": "Logistics"}, headers=h), 201)
    question = ok(client.post(f"{API}/questions", json={"question": "Relocation offered?",
                                                        "question_category_id": category["id"]}, headers=h), 201)
    group = ok(client.post(f"{API}/question-groups", json={"code": "backend"}, headers=h), 201)
    ok(client.post(f"{API}/question-groups/{group['id']}/questions", json={"question_id": question["id"]}, headers=h))
    weighted = ok(client.post(f"{API}/selection-criteria", json={"question": "System design", "type": "WEIGHTED"},
                              headers=h), 201)
    resume_category = ok(client.post(f"{API}/resume-criteria-categories", json={"category": "Skills"}, headers=h), 201)
    resume_ids = [
        ok(client.post(f"{API}/resume-criteria", json={"question": text, "type": kind,
                                                       "resume_criteria_category_id": resume_category["id"]},
                       headers=h), 201)["id"]
        for text, kind in (("Python on resume", "WEIGHTED"), ("Has a degree", "YES_NO"))
    ]
    resume_group = ok(client.post(f"{API}/resume-criteria-groups", json={"code": "backend_resume"}, headers=h), 201)
    for resume_id in resume_ids:
        ok(client.post(f"{API}/resume-criteria-groups/{resume_group['id']}/criteria",
                       json={"resume_criteria_id": resume_id}, headers=h))
    dispatcher = OutboxDispatcher(SessionLocal)
    dispatcher.subscribe(JobApprovalObserver(SessionLocal))
    return {"question": question, "group": group, "weighted": weighted, "dispatcher": dispatcher,
            "resume_group": resume_group, "resume_ids": resume_ids}


def new_job(**overrides):
    body = {"title": "Backend Engineer", "salary_min": "1000000", "salary_max": "1800000", "vacancy": 2,
            "working_days": 5, "work_mode": "HYBRID", "location": "Pune", "authorisation_template_code": "JOB_API"}
    body.update(overrides)
    return body


def recruiter(client, db):
    with request_context("SYSTEM"):
        UserService(db).create_user("Recruiter", "REC1", PASSWORD)
        roles = RoleService(db)
        roles.set_user_roles("REC1", [roles.get_role_by_name(HR_RECRUITER_ROLE).id])
    return auth(client, "REC1", PASSWORD)


# ---------- Full flow ----------

def test_full_job_flow(client, admin_headers, setup, storage_root):
    h = admin_headers
    job = ok(client.post(f"{API}/jobs", json=new_job(question_group_id=setup["group"]["id"],
                                                      resume_criteria_group_id=setup["resume_group"]["id"]),
                         headers=h), 201)
    assert (job["version"], job["status"]["code"], job["is_editable"]) == (1, "DRAFT", True)
    assert job["allowed_actions"] == ["edit", "submit", "cancel"]
    job_id = job["id"]

    job = ok(client.put(f"{API}/jobs/{job_id}/selection-criteria",
                        json={"items": [{"selection_criteria_id": setup["weighted"]["id"], "weightage": 100,
                                         "expected_answer": "Strong"}]}, headers=h))
    assert job["selection_criteria"][0]["question"] == "System design"
    # Questions are only attached; there's no answers endpoint any more.
    assert job["question_group"]["code"] == "BACKEND" and "question_answers" not in job
    assert client.put(f"{API}/jobs/{job_id}/question-answers", json={"items": []}, headers=h).status_code in (404, 405)

    # Resume criteria: every criterion of the group is listed, unset until saved.
    skills, degree = setup["resume_ids"]
    assert [(r["resume_criteria_id"], r["is_set"], r["category"]) for r in job["resume_criteria"]] == [
        (skills, False, "Skills"), (degree, False, "Skills")]
    blocked = client.post(f"{API}/jobs/{job_id}/submit", headers=h)
    assert blocked.status_code == 400 and "every resume criterion" in blocked.json()["message"]
    job = ok(client.put(f"{API}/jobs/{job_id}/resume-criteria", json={"items": [
        {"resume_criteria_id": skills, "weightage": 70, "expected_answer": "Django"},
        {"resume_criteria_id": degree, "expected_yes_no": True, "weightage": 30},
    ]}, headers=h))
    assert [(r["is_set"], r["weightage"], r["expected_yes_no"]) for r in job["resume_criteria"]] == [
        (True, 70, None), (True, 30, True)]
    assert job["resume_criteria_group"]["code"] == "BACKEND_RESUME"
    # The resume pass mark: required with resume criteria, 1 to 100.
    assert job["resume_pass_mark"] is None
    blocked = client.post(f"{API}/jobs/{job_id}/submit", headers=h)
    assert blocked.status_code == 400 and "resume pass mark" in blocked.json()["message"]
    assert client.patch(f"{API}/jobs/{job_id}", json={"resume_pass_mark": 0}, headers=h).status_code == 422
    job = ok(client.patch(f"{API}/jobs/{job_id}", json={"resume_pass_mark": 60}, headers=h))
    assert job["resume_pass_mark"] == 60

    job = ok(client.post(f"{API}/jobs/{job_id}/jd", files={"file": ("Backend JD.pdf", b"%PDF-1.4 hello", "application/pdf")},
                         headers=h))
    assert job["has_jd"] and job["jd_filename"] == "v1_Backend_JD.pdf"
    assert (storage_root / "JD" / job["job_code"] / "v1_Backend_JD.pdf").is_file()
    download = client.get(f"{API}/jobs/{job_id}/jd", headers=h)
    assert download.status_code == 200 and download.content == b"%PDF-1.4 hello"
    assert download.headers["content-type"] == "application/pdf"
    assert download.headers["content-disposition"] == "attachment; filename*=UTF-8''v1_Backend_JD.pdf"

    job = ok(client.post(f"{API}/jobs/{job_id}/submit", headers=h))
    assert job["status"]["code"] == "PENDING_APPROVAL" and job["allowed_actions"] == ["withdraw", "cancel"]
    ok(client.post(f"{API}/authorisation-requests/{job['authorisation_request_id']}/approve",
                   json={"step_no": 1, "comment": "Fine"}, headers=h))
    setup["dispatcher"].dispatch_pending()

    job = ok(client.get(f"{API}/jobs/{job_id}", headers=h))
    assert job["status"]["code"] == "APPROVED"
    assert job["allowed_actions"] == ["publish", "cancel", "create_new_version"]
    [attempt] = ok(client.get(f"{API}/jobs/{job_id}/history", headers=h))
    assert (attempt["outcome"], attempt["submitted_by"]) == ("APPROVED", ADMIN_ID)
    assert attempt["request"]["steps"][0]["decided_by"] == ADMIN_ID
    assert attempt["request"]["steps"][0]["comment"] == "Fine"

    ok(client.post(f"{API}/jobs/{job_id}/publish", headers=h))
    v2 = ok(client.post(f"{API}/jobs/{job_id}/new-version", headers=h), 201)
    assert (v2["version"], v2["status"]["code"], v2["job_code"]) == (2, "DRAFT", job["job_code"])
    ok(client.patch(f"{API}/jobs/{v2['id']}", json={"vacancy": 4}, headers=h))
    v2 = ok(client.post(f"{API}/jobs/{v2['id']}/submit", headers=h))
    ok(client.post(f"{API}/authorisation-requests/{v2['authorisation_request_id']}/approve", json={"step_no": 1},
                   headers=h))
    setup["dispatcher"].dispatch_pending()
    ok(client.post(f"{API}/jobs/{v2['id']}/publish", headers=h))

    versions = ok(client.get(f"{API}/jobs/code/{job['job_code']}/versions", headers=h))
    assert [(v["version"], v["status"]["code"]) for v in versions] == [(1, "ARCHIVED"), (2, "PUBLISHED")]
    listed = client.get(f"{API}/jobs", headers=h).json()
    assert [j["version"] for j in listed["data"]] == [2] and listed["total_records"] == 1
    assert len(ok(client.get(f"{API}/jobs", params={"all_versions": True}, headers=h))) == 2
    assert [s["code"] for s in ok(client.get(f"{API}/job-statuses", headers=h))][-1] == "ARCHIVED"

    held = ok(client.post(f"{API}/jobs/{v2['id']}/hold", json={"reason": "Budget freeze"}, headers=h))
    assert held["status"]["code"] == "ON_HOLD"
    assert ok(client.post(f"{API}/jobs/{v2['id']}/resume", headers=h))["status"]["code"] == "PUBLISHED"
    assert ok(client.post(f"{API}/jobs/{v2['id']}/cancel", json={}, headers=h))["status"]["code"] == "CANCELLED"


# ---------- Validation and errors ----------

@pytest.mark.parametrize("body", [
    new_job(salary_min="2000000"),
    new_job(working_days=0),
    new_job(vacancy=0),
    new_job(title=" "),
    new_job(work_mode="MOON"),
    new_job(salary_max="12345678901.123"),
])
def test_create_job_rejects_bad_bodies(client, admin_headers, setup, body):
    assert client.post(f"{API}/jobs", json=body, headers=admin_headers).status_code == 422


def test_errors(client, admin_headers, setup):
    h = admin_headers
    job = ok(client.post(f"{API}/jobs", json=new_job(), headers=h), 201)
    assert client.patch(f"{API}/jobs/{job['id']}", json={}, headers=h).status_code == 422
    assert client.patch(f"{API}/jobs/{job['id']}", json={"title": None}, headers=h).status_code == 422
    assert client.get(f"{API}/jobs/999999", headers=h).status_code == 404
    assert client.get(f"{API}/jobs/{job['id']}/jd", headers=h).status_code == 404
    onsite = client.post(f"{API}/jobs", json=new_job(work_mode="ONSITE", location=None), headers=h)
    assert onsite.status_code == 400 and "location" in onsite.json()["message"]

    blocked = client.post(f"{API}/jobs/{job['id']}/publish", headers=h)
    assert blocked.status_code == 400 and blocked.json()["message"] == "Can't publish a job that is draft"
    # A partial total saves (criteria are added one at a time) but can't be sent for approval.
    ok(client.put(f"{API}/jobs/{job['id']}/selection-criteria",
                  json={"items": [{"selection_criteria_id": setup["weighted"]["id"], "weightage": 40}]}, headers=h))
    weights = client.post(f"{API}/jobs/{job['id']}/submit", headers=h)
    assert weights.status_code == 400 and "add up to 100 (now 40)" in weights.json()["message"]

    bad_type = client.post(f"{API}/jobs/{job['id']}/jd", files={"file": ("jd.exe", b"MZ", "application/octet-stream")},
                           headers=h)
    assert bad_type.status_code == 400
    too_big_for_jd = client.post(f"{API}/jobs/{job['id']}/jd",
                                 files={"file": ("jd.pdf", b"x" * (settings.JD_MAX_BYTES + 1), "application/pdf")},
                                 headers=h)
    assert too_big_for_jd.status_code == 400 and "larger than" in too_big_for_jd.json()["message"]
    too_big_request = client.post(f"{API}/jobs/{job['id']}/jd",
                                  files={"file": ("jd.pdf", b"x" * (settings.MAX_REQUEST_BYTES + 1), "application/pdf")},
                                  headers=h)
    assert too_big_request.status_code == 413
    assert client.get(f"{API}/health").status_code == 200  # the app is fine afterwards


# ---------- Permissions ----------

def test_recruiter_can_draft_and_submit_but_not_publish(client, db, admin_headers, setup):
    rec = recruiter(client, db)
    job = ok(client.post(f"{API}/jobs", json=new_job(), headers=rec), 201)
    ok(client.patch(f"{API}/jobs/{job['id']}", json={"title": "Platform Engineer"}, headers=rec))
    ok(client.post(f"{API}/jobs/{job['id']}/jd", files={"file": ("jd.docx", b"docx", None)}, headers=rec))
    ok(client.post(f"{API}/jobs/{job['id']}/submit", headers=rec))
    for action in ("publish", "hold", "resume", "cancel"):
        assert client.post(f"{API}/jobs/{job['id']}/{action}", json={}, headers=rec).status_code == 403
    ok(client.post(f"{API}/jobs/{job['id']}/withdraw", json={"reason": "Fix title"}, headers=rec))

    # The question bank is read-only for recruiters.
    assert client.get(f"{API}/question-groups", headers=rec).status_code == 200
    assert client.get(f"{API}/selection-criteria", headers=rec).status_code == 200
    assert client.post(f"{API}/question-categories", json={"category": "X"}, headers=rec).status_code == 403
    assert client.delete(f"{API}/questions/{setup['question']['id']}", headers=rec).status_code == 403


def test_user_without_a_role_is_refused(client, db, admin_headers, setup):
    with request_context("SYSTEM"):
        UserService(db).create_user("Plain", "PLAIN", PASSWORD)
    plain = auth(client, "PLAIN", PASSWORD)
    for path in ("/jobs", "/job-statuses", "/questions", "/question-groups", "/question-categories",
                 "/selection-criteria"):
        assert client.get(f"{API}{path}", headers=plain).status_code == 403
    assert client.get(f"{API}/jobs").status_code == 401
