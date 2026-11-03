"""Resume shortlisting criteria: database rules, services and the HTTP API."""

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.core.context import request_context
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.core.rbac import HR_RECRUITER_ROLE
from app.models.job import JobResumeCriteria
from app.models.question_bank import SelectionCriteriaType
from app.models.resume_criteria import ResumeCriteria, ResumeCriteriaCategory, ResumeCriteriaGroup, ResumeCriteriaGroupItem
from app.services.job import ResumeCriteriaInput
from app.services.resume_criteria import (
    ResumeCriteriaCategoryService,
    ResumeCriteriaGroupService,
    ResumeCriteriaService,
)
from app.services.role_access.role_service import RoleService
from app.services.user.user_service import UserService
from tests.job_helpers import audited, make_job, world  # noqa: F401
from tests.test_rbac_api import API, auth

W = SelectionCriteriaType.WEIGHTED


@pytest.fixture(autouse=True)
def signed_in():
    with request_context("ADMIN1", "s"):
        yield


def expect_db_error(db, statement, params=None):
    with pytest.raises(DBAPIError):
        db.execute(text(statement), params or {})
        db.commit()
    db.rollback()


# ---------- Database rules ----------

def test_job_resume_criteria_checks_and_deletes(world):
    db = world.db
    job = make_job(world, resume_criteria_group_id=world.resume_group.id)
    world.jobs.set_resume_criteria(job.id, [ResumeCriteriaInput(world.r_skills.id, weightage=60)])
    row_id = db.scalar(select(JobResumeCriteria.id))

    expect_db_error(db, "UPDATE job_resume_criteria SET weightage = 101 WHERE id = :id", {"id": row_id})
    expect_db_error(db, "UPDATE job_resume_criteria SET expected_min = 5, expected_max = 1 WHERE id = :id", {"id": row_id})
    expect_db_error(db, "UPDATE resume_criteria SET type = 'MAYBE' WHERE id = :id", {"id": world.r_skills.id})
    expect_db_error(db, "INSERT INTO job_resume_criteria (job_id, resume_criteria_id, created_at) VALUES (:j, :c, NOW())",
                    {"j": job.id, "c": world.r_skills.id})  # one row per criterion per job
    # A group or criterion a job uses can't be deleted; deleting the job removes its rows.
    expect_db_error(db, "DELETE FROM resume_criteria_groups WHERE id = :id", {"id": world.resume_group.id})
    expect_db_error(db, "DELETE FROM resume_criteria WHERE id = :id", {"id": world.r_skills.id})
    db.execute(text("DELETE FROM jobs WHERE id = :id"), {"id": job.id})
    db.commit()
    assert db.scalar(select(func.count()).select_from(JobResumeCriteria)) == 0


# ---------- Services ----------

def test_categories_criteria_and_groups(db):
    categories, criteria, groups = ResumeCriteriaCategoryService(db), ResumeCriteriaService(db), ResumeCriteriaGroupService(db)
    education = categories.create_category(" Education ")
    skills = categories.create_category("Skills")
    with pytest.raises(ConflictException):
        categories.create_category("Education")
    with pytest.raises(NotFoundException):
        criteria.create_criteria("Orphan", W, 99999)

    a = criteria.create_criteria("Degree in CS", SelectionCriteriaType.YES_NO, education.id)
    b = criteria.create_criteria("Python years", SelectionCriteriaType.RANGE, skills.id)
    c = criteria.create_criteria("Open source", W, skills.id)
    assert a.category.category == "Education" and a.created_by == "ADMIN1"
    assert [x.id for x in criteria.list_criteria(category_id=skills.id)] == [b.id, c.id]
    assert [x.id for x in criteria.list_criteria(type=W)] == [c.id]
    assert [x.id for x in criteria.list_criteria(search="python")] == [b.id]
    criteria.update_criteria(a.id, resume_criteria_category_id=skills.id)
    with pytest.raises(ConflictException, match="3 criteria"):
        categories.delete_category(skills.id)
    categories.delete_category(education.id)

    group = groups.create_group(" shortlist ")
    assert group.code == "SHORTLIST"
    for item in (a, b, c):
        groups.add_criteria(group.id, item.id)
    with pytest.raises(ConflictException):
        groups.add_criteria(group.id, a.id)
    group = groups.reorder(group.id, [c.id, a.id, b.id])
    assert groups.criteria_ids(group.id) == [c.id, a.id, b.id]
    with pytest.raises(BadRequestException):
        groups.reorder(group.id, [c.id])

    with pytest.raises(ConflictException, match="group SHORTLIST"):
        criteria.delete_criteria(a.id)
    groups.remove_criteria(group.id, a.id)
    criteria.delete_criteria(a.id)
    groups.delete_group(group.id)  # its list goes, the criteria stay
    assert db.scalar(select(func.count()).select_from(ResumeCriteriaGroupItem)) == 0
    assert db.scalar(select(func.count()).select_from(ResumeCriteria)) == 2


def test_rows_used_by_a_job_are_protected(world):
    db = world.db
    job = make_job(world, resume_criteria_group_id=world.resume_group.id)
    world.jobs.set_resume_criteria(job.id, [ResumeCriteriaInput(world.r_skills.id, weightage=60)])
    criteria, groups = ResumeCriteriaService(db), ResumeCriteriaGroupService(db)

    with pytest.raises(ConflictException, match="used by 1 job"):
        groups.delete_group(world.resume_group.id)
    with pytest.raises(ConflictException, match="type can't change"):
        criteria.update_criteria(world.r_skills.id, type=SelectionCriteriaType.RANGE)
    criteria.update_criteria(world.r_skills.id, question="Python (any framework)")  # wording can change
    groups.remove_criteria(world.resume_group.id, world.r_skills.id)
    with pytest.raises(ConflictException, match="used by 1 job"):
        criteria.delete_criteria(world.r_skills.id)


# ---------- HTTP API ----------

def ok(response, code=200):
    assert response.status_code == code, response.json()
    return response.json()["data"]


def test_resume_criteria_api(client, db, admin_headers):
    h = admin_headers
    category = ok(client.post(f"{API}/resume-criteria-categories", json={"category": "Skills"}, headers=h), 201)
    first = ok(client.post(f"{API}/resume-criteria", json={"question": "Python", "type": "WEIGHTED",
                                                          "resume_criteria_category_id": category["id"]}, headers=h), 201)
    second = ok(client.post(f"{API}/resume-criteria", json={"question": "Degree", "type": "YES_NO",
                                                           "resume_criteria_category_id": category["id"]}, headers=h), 201)
    assert first["category"] == "Skills"
    assert client.post(f"{API}/resume-criteria", json={"question": "X", "type": "MAYBE",
                                                      "resume_criteria_category_id": category["id"]},
                       headers=h).status_code == 422
    assert client.patch(f"{API}/resume-criteria/{first['id']}", json={}, headers=h).status_code == 422
    assert [c["id"] for c in ok(client.get(f"{API}/resume-criteria", params={"type": "YES_NO"}, headers=h))] == [second["id"]]

    group = ok(client.post(f"{API}/resume-criteria-groups", json={"code": "resume"}, headers=h), 201)
    for item in (first, second):
        group = ok(client.post(f"{API}/resume-criteria-groups/{group['id']}/criteria",
                               json={"resume_criteria_id": item["id"]}, headers=h))
    group = ok(client.put(f"{API}/resume-criteria-groups/{group['id']}/criteria/order",
                          json={"resume_criteria_ids": [second["id"], first["id"]]}, headers=h))
    assert [c["resume_criteria_id"] for c in group["criteria"]] == [second["id"], first["id"]]
    blocked = client.delete(f"{API}/resume-criteria/{first['id']}", headers=h)
    assert blocked.status_code == 409 and "RESUME" in blocked.json()["message"]
    group = ok(client.delete(f"{API}/resume-criteria-groups/{group['id']}/criteria/{first['id']}", headers=h))
    assert [c["resume_criteria_id"] for c in group["criteria"]] == [second["id"]]

    # Recruiters can read the bank but not change it.
    with request_context("SYSTEM"):
        UserService(db).create_user("Recruiter", "REC9", "password-123")
        roles = RoleService(db)
        roles.set_user_roles("REC9", [roles.get_role_by_name(HR_RECRUITER_ROLE).id])
    rec = auth(client, "REC9", "password-123")
    for path in ("/resume-criteria-categories", "/resume-criteria", "/resume-criteria-groups"):
        assert client.get(f"{API}{path}", headers=rec).status_code == 200
    assert client.post(f"{API}/resume-criteria-categories", json={"category": "X"}, headers=rec).status_code == 403
    assert client.delete(f"{API}/resume-criteria-groups/{group['id']}", headers=rec).status_code == 403


def test_resume_tables_exist_with_audit_columns(db):
    for model in (ResumeCriteriaCategory, ResumeCriteria, ResumeCriteriaGroup, ResumeCriteriaGroupItem, JobResumeCriteria):
        assert {"created_by", "created_at", "modified_by", "modified_at"} <= set(model.__table__.columns.keys())
