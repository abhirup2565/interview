"""Database rules of the job and question bank tables."""

from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.core.rbac import ADMIN_ROLE, HR_RECRUITER_ROLE, ResourceCode
from app.models.authorisation import AuthorisationRequest, AuthorisationTemplate
from app.models.job import Job, JobQuestionAnswer, JobSelectionCriteria, JobStatus, JobStatusCode, WorkMode
from app.models.question_bank import (
    Question,
    QuestionCategory,
    QuestionGroup,
    QuestionGroupQuestion,
    SelectionCriteria,
    SelectionCriteriaType,
)
from app.models.role_access import Action, Resource, Role, RolePermission
from tests.conftest import run_seed_files

ACTOR = "TEST"


def audited(obj):
    obj.set_audit_mixin_on_create(ACTOR)
    return obj


def add(db, *objects):
    db.add_all([audited(obj) for obj in objects])
    db.commit()
    return objects[0] if len(objects) == 1 else objects


def expect_db_error(db, *objects):
    """The insert is rejected by the database; the session is reset afterwards."""
    with pytest.raises(DBAPIError):
        db.add_all(objects)
        db.commit()
    db.rollback()


def expect_delete_blocked(db, table, row_id):
    with pytest.raises(DBAPIError):
        db.execute(table.delete().where(table.c.id == row_id))
        db.commit()
    db.rollback()


@pytest.fixture
def setup(db):
    """Seeded statuses, the JOB_PUBLISH template, and a small question bank."""
    run_seed_files("authorisation", "job")
    template = db.scalar(select(AuthorisationTemplate).where(AuthorisationTemplate.code == "JOB_PUBLISH"))
    draft = db.scalar(select(JobStatus).where(JobStatus.code == JobStatusCode.DRAFT))
    category = add(db, QuestionCategory(category="Experience"))
    question = add(db, Question(question="Is relocation offered?", question_category_id=category.id))
    group = add(db, QuestionGroup(code="BACKEND", description="Backend screening"))
    add(db, QuestionGroupQuestion(question_group_id=group.id, question_id=question.id, sort_order=1))
    range_criteria = add(db, SelectionCriteria(question="Years of Python", type=SelectionCriteriaType.RANGE))
    return {
        "template": template,
        "draft": draft,
        "category": category,
        "question": question,
        "group": group,
        "range_criteria": range_criteria,
    }


def new_job(setup, **overrides):
    fields = dict(
        job_code="JOB-2026-0001",
        title="Backend Engineer",
        salary_min=Decimal("1000000"),
        salary_max=Decimal("1800000"),
        job_status_id=setup["draft"].id,
        vacancy=2,
        question_group_id=setup["group"].id,
        working_days=5,
        work_mode=WorkMode.HYBRID,
        location="Pune",
        authorisation_template_id=setup["template"].id,
    )
    fields.update(overrides)
    return audited(Job(**fields))


# ---------- Seed data ----------

def test_seeds_match_the_codes_in_python(db):
    run_seed_files("job", "role_access")
    run_seed_files("job", "role_access")  # safe to run twice

    assert set(db.scalars(select(JobStatus.code))) == {code.value for code in JobStatusCode}  # 7 statuses
    assert set(db.scalars(select(Resource.resource_code))) == {code.value for code in ResourceCode}

    def permissions(role):
        rows = db.execute(
            select(Action.action_code, Resource.resource_code)
            .join(RolePermission, RolePermission.action_id == Action.id)
            .join(Resource, Resource.id == RolePermission.resource_id)
            .join(Role, Role.id == RolePermission.role_id)
            .where(Role.role == role)
        )
        return {tuple(row) for row in rows}

    assert len(permissions(ADMIN_ROLE)) == 4 * len(ResourceCode) + 1  # CRUD everywhere, PUBLISH on JOB
    assert permissions(HR_RECRUITER_ROLE) == {
        ("CREATE", "JOB"), ("READ", "JOB"), ("UPDATE", "JOB"),
        ("READ", "QUESTION"), ("READ", "QUESTION_CATEGORY"), ("READ", "QUESTION_GROUP"),
        ("READ", "SELECTION_CRITERIA"), ("READ", "RESUME_CRITERIA"), ("READ", "RESUME_CRITERIA_CATEGORY"),
        ("READ", "RESUME_CRITERIA_GROUP"),
        ("CREATE", "AUTHORISATION_REQUEST"), ("READ", "AUTHORISATION_REQUEST"),
        ("READ", "CANDIDATE"), ("READ", "APPLICATION"), ("READ", "INBOUND_EMAIL"), ("READ", "SCREENING"),
        ("CREATE", "COMMS"), ("READ", "COMMS"),
    }


# ---------- A complete job ----------

def test_job_with_criteria_answers_and_approval(db, setup):
    weighted = add(db, SelectionCriteria(question="System design", type=SelectionCriteriaType.WEIGHTED))
    yes_no = add(db, SelectionCriteria(question="Can join in 30 days?", type=SelectionCriteriaType.YES_NO))
    job = new_job(setup)
    job.selection_criteria = [
        audited(JobSelectionCriteria(selection_criteria_id=setup["range_criteria"].id,
                                     expected_min=Decimal("3"), expected_max=Decimal("8"))),
        audited(JobSelectionCriteria(selection_criteria_id=weighted.id, expected_answer="Strong", weightage=100)),
        audited(JobSelectionCriteria(selection_criteria_id=yes_no.id, expected_yes_no=True)),
    ]
    job.question_answers = [audited(JobQuestionAnswer(question_id=setup["question"].id, answer="Yes"))]
    add(db, job)

    request = add(db, AuthorisationRequest(authorisation_template_id=setup["template"].id,
                                           entity_type="JOB", entity_id=str(job.id), current_step_no=1))
    job.authorisation_request_id = request.id
    db.commit()

    db.expire_all()
    job = db.get(Job, job.id)
    assert (job.version, job.status.code, job.work_mode) == (1, "DRAFT", WorkMode.HYBRID)
    assert job.question_group.questions[0].question.category.category == "Experience"
    assert job.authorisation_template.code == "JOB_PUBLISH"
    assert job.authorisation_request.entity_id == str(job.id)
    assert [c.selection_criteria.type for c in job.selection_criteria] == [
        SelectionCriteriaType.RANGE, SelectionCriteriaType.WEIGHTED, SelectionCriteriaType.YES_NO,
    ]
    assert [a.answer for a in job.question_answers] == ["Yes"]
    assert job.created_by == ACTOR


def test_remote_job_needs_no_location_and_versions_share_a_code(db, setup):
    add(db, new_job(setup, work_mode=WorkMode.REMOTE, location=None))
    add(db, new_job(setup, version=2))
    assert db.scalars(select(Job.version).where(Job.job_code == "JOB-2026-0001").order_by(Job.version)).all() == [1, 2]


# ---------- CHECK constraints ----------

def test_job_checks(db, setup):
    expect_db_error(db, new_job(setup, salary_min=Decimal("2000000")))  # min above max
    expect_db_error(db, new_job(setup, salary_min=Decimal("-1")))
    expect_db_error(db, new_job(setup, vacancy=0))
    expect_db_error(db, new_job(setup, working_days=0))
    expect_db_error(db, new_job(setup, working_days=8))
    expect_db_error(db, new_job(setup, version=0))
    expect_db_error(db, new_job(setup, work_mode=WorkMode.ONSITE, location=None))
    expect_db_error(db, new_job(setup, work_mode=WorkMode.HYBRID, location=""))
    expect_db_error(db, new_job(setup, resume_pass_mark=0))
    expect_db_error(db, new_job(setup, resume_pass_mark=101))


def test_enum_columns_reject_unknown_values(db, setup):
    job = add(db, new_job(setup))
    criteria = setup["range_criteria"]
    # Raw SQL: SQLAlchemy already refuses unknown values in Python, this checks the database too.
    for statement, row_id in (("UPDATE jobs SET work_mode = 'MOON' WHERE id = :id", job.id),
                              ("UPDATE selection_criteria SET type = 'MAYBE' WHERE id = :id", criteria.id)):
        with pytest.raises(DBAPIError):
            db.execute(text(statement), {"id": row_id})
        db.rollback()


def test_job_criteria_checks(db, setup):
    job = add(db, new_job(setup))

    def criteria(**fields):
        return audited(JobSelectionCriteria(job_id=job.id, selection_criteria_id=setup["range_criteria"].id, **fields))

    expect_db_error(db, criteria(expected_min=Decimal("9"), expected_max=Decimal("3")))
    expect_db_error(db, criteria(weightage=0))
    expect_db_error(db, criteria(weightage=101))
    add(db, criteria(expected_min=Decimal("3"), expected_max=Decimal("3")))  # equal is fine


# ---------- Unique constraints ----------

def test_duplicates_are_rejected(db, setup):
    job = add(db, new_job(setup))
    add(db, JobSelectionCriteria(job_id=job.id, selection_criteria_id=setup["range_criteria"].id),
        JobQuestionAnswer(job_id=job.id, question_id=setup["question"].id, answer="Yes"))

    expect_db_error(db, new_job(setup))  # same code and version
    expect_db_error(db, audited(JobSelectionCriteria(job_id=job.id, selection_criteria_id=setup["range_criteria"].id)))
    expect_db_error(db, audited(JobQuestionAnswer(job_id=job.id, question_id=setup["question"].id, answer="No")))
    expect_db_error(db, audited(QuestionGroupQuestion(question_group_id=setup["group"].id,
                                                      question_id=setup["question"].id)))
    expect_db_error(db, audited(QuestionGroup(code="BACKEND")))
    expect_db_error(db, audited(QuestionCategory(category="Experience")))
    expect_db_error(db, audited(JobStatus(code="DRAFT", name="Again")))


def test_two_jobs_cannot_share_an_approval_request(db, setup):
    request = add(db, AuthorisationRequest(authorisation_template_id=setup["template"].id,
                                           entity_type="JOB", entity_id="1"))
    add(db, new_job(setup, authorisation_request_id=request.id))
    expect_db_error(db, new_job(setup, version=2, authorisation_request_id=request.id))


# ---------- Deletes ----------

def test_deleting_a_job_removes_its_criteria_and_answers_only(db, setup):
    job = add(db, new_job(setup))
    add(db, JobSelectionCriteria(job_id=job.id, selection_criteria_id=setup["range_criteria"].id),
        JobQuestionAnswer(job_id=job.id, question_id=setup["question"].id, answer="Yes"))

    db.execute(Job.__table__.delete().where(Job.id == job.id))
    db.commit()
    assert db.scalar(select(func.count()).select_from(JobSelectionCriteria)) == 0
    assert db.scalar(select(func.count()).select_from(JobQuestionAnswer)) == 0
    assert db.get(SelectionCriteria, setup["range_criteria"].id) is not None
    assert db.get(Question, setup["question"].id) is not None


def test_rows_a_job_uses_cannot_be_deleted(db, setup):
    request = add(db, AuthorisationRequest(authorisation_template_id=setup["template"].id,
                                           entity_type="JOB", entity_id="1"))
    job = add(db, new_job(setup, authorisation_request_id=request.id))
    add(db, JobSelectionCriteria(job_id=job.id, selection_criteria_id=setup["range_criteria"].id),
        JobQuestionAnswer(job_id=job.id, question_id=setup["question"].id, answer="Yes"))

    expect_delete_blocked(db, JobStatus.__table__, setup["draft"].id)
    expect_delete_blocked(db, QuestionGroup.__table__, setup["group"].id)
    expect_delete_blocked(db, SelectionCriteria.__table__, setup["range_criteria"].id)
    expect_delete_blocked(db, AuthorisationRequest.__table__, request.id)
    expect_delete_blocked(db, AuthorisationTemplate.__table__, setup["template"].id)


def test_question_bank_deletes(db, setup):
    # A question in a group, or a category with questions, can't be deleted.
    expect_delete_blocked(db, Question.__table__, setup["question"].id)
    expect_delete_blocked(db, QuestionCategory.__table__, setup["category"].id)

    # Deleting a group removes its question list but keeps the questions.
    db.execute(QuestionGroup.__table__.delete().where(QuestionGroup.id == setup["group"].id))
    db.commit()
    assert db.scalar(select(func.count()).select_from(QuestionGroupQuestion)) == 0
    assert db.get(Question, setup["question"].id) is not None
