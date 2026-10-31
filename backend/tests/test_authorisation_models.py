"""Database rules of the authorisation (approval chain) tables."""

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.core.rbac import ResourceCode
from app.models.authorisation import (
    AuthorisationRequest,
    AuthorisationRequestStep,
    AuthorisationStatus,
    AuthorisationStepStatus,
    AuthorisationTemplate,
    AuthorisationTemplateStep,
    Authoriser,
    AuthoriserGroup,
    AuthoriserGroupMember,
)
from app.models.role_access.resource import Resource
from app.models.user.user import User
from tests.conftest import run_seed_files

ACTOR = "TEST"


def audited(obj):
    obj.set_audit_mixin_on_create(ACTOR)
    return obj


def add(db, *objects):
    db.add_all([audited(obj) for obj in objects])
    db.commit()
    return objects[0] if len(objects) == 1 else objects


def make_authoriser(db, employee_id="E1", department="HR"):
    add(db, User(name=f"User {employee_id}", employee_id=employee_id, password="secret-123", is_active=True))
    return add(db, Authoriser(employee_id=employee_id, department=department))


def make_group(db, code="HR_MANAGERS"):
    return add(db, AuthoriserGroup(code=code, description=f"{code} group"))


def make_template(db, code="JOB_PUBLISH"):
    return add(db, AuthorisationTemplate(code=code, description="Approval before publishing"))


def group_step(template, group, step_no):
    return audited(
        AuthorisationTemplateStep(
            authorisation_template_id=template.id, step_no=step_no, is_group=True, authoriser_group_id=group.id
        )
    )


def single_step(template, authoriser, step_no):
    return audited(
        AuthorisationTemplateStep(
            authorisation_template_id=template.id, step_no=step_no, is_group=False, authoriser_id=authoriser.id
        )
    )


def expect_db_error(db, *objects):
    """The insert/flush is rejected by the database; the session is reset afterwards."""
    with pytest.raises(DBAPIError):
        db.add_all(objects)
        db.commit()
    db.rollback()


# ---------- Seed data ----------

def test_seeds_create_groups_job_template_and_rbac_resources(db):
    run_seed_files("role_access", "authorisation")
    run_seed_files("authorisation")  # safe to run twice

    template = db.scalar(select(AuthorisationTemplate).where(AuthorisationTemplate.code == "JOB_PUBLISH"))
    assert template is not None
    assert [(step.step_no, step.is_group, step.authoriser_group.code) for step in template.steps] == [
        (1, True, "HR_MANAGERS"),
        (2, True, "FINANCE_MANAGERS"),
        (3, True, "PMO"),
    ]
    assert all(step.created_by == "SYSTEM" for step in template.steps)
    assert db.scalar(select(func.count()).select_from(AuthoriserGroup)) == 3
    assert db.scalar(select(func.count()).select_from(AuthoriserGroupMember)) == 0

    codes = set(db.scalars(select(Resource.resource_code)))
    assert {
        ResourceCode.AUTHORISER,
        ResourceCode.AUTHORISER_GROUP,
        ResourceCode.AUTHORISATION_TEMPLATE,
        ResourceCode.AUTHORISATION_REQUEST,
    } <= codes


# ---------- Building a chain ----------

def test_template_with_single_and_group_steps(db):
    hr_lead = make_authoriser(db, "E1", "HR")
    finance = make_authoriser(db, "E2", "Finance")
    group = make_group(db, "FINANCE_MANAGERS")
    add(db, AuthoriserGroupMember(authoriser_group_id=group.id, authoriser_id=finance.id))
    template = make_template(db)
    # Added out of order: steps always come back sorted by step_no.
    add(db, group_step(template, group, 2), single_step(template, hr_lead, 1))

    db.expire_all()
    template = db.get(AuthorisationTemplate, template.id)
    first, second = template.steps
    assert (first.step_no, first.is_group, first.authoriser.user.name) == (1, False, "User E1")
    assert (second.step_no, second.is_group, second.authoriser_group.code) == (2, True, "FINANCE_MANAGERS")
    assert [member.authoriser.employee_id for member in second.authoriser_group.members] == ["E2"]
    assert hr_lead.is_active is True and template.created_by == ACTOR


# ---------- CHECK constraints ----------

def test_step_must_name_exactly_one_matching_approver(db):
    authoriser = make_authoriser(db)
    group = make_group(db)
    template = make_template(db)

    def step(**fields):
        return audited(AuthorisationTemplateStep(authorisation_template_id=template.id, **fields))

    expect_db_error(db, step(step_no=1, is_group=True))  # group step without a group
    expect_db_error(db, step(step_no=1, is_group=False))  # single step without an authoriser
    expect_db_error(db, step(step_no=1, is_group=True, authoriser_id=authoriser.id))  # wrong kind
    expect_db_error(db, step(step_no=1, is_group=False, authoriser_id=authoriser.id, authoriser_group_id=group.id))
    expect_db_error(db, step(step_no=0, is_group=True, authoriser_group_id=group.id))  # step numbers start at 1


def test_request_status_rejects_unknown_values(db):
    template = make_template(db)
    request = audited(AuthorisationRequest(authorisation_template_id=template.id, entity_type="JOB", entity_id="1"))
    db.add(request)
    db.flush()
    # Raw SQL: SQLAlchemy already refuses unknown values in Python, this checks the database too.
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE authorisation_requests SET status = 'MAYBE' WHERE id = :id"), {"id": request.id})
    db.rollback()


# ---------- Unique constraints ----------

def test_duplicates_are_rejected(db):
    authoriser = make_authoriser(db)
    group = make_group(db)
    template = make_template(db)
    add(db, group_step(template, group, 1), AuthoriserGroupMember(authoriser_group_id=group.id, authoriser_id=authoriser.id))

    expect_db_error(db, single_step(template, authoriser, 1))  # step 1 already exists
    expect_db_error(db, audited(AuthoriserGroupMember(authoriser_group_id=group.id, authoriser_id=authoriser.id)))
    expect_db_error(db, audited(Authoriser(employee_id="E1", department="Other")))  # one authoriser per person
    expect_db_error(db, audited(AuthoriserGroup(code="HR_MANAGERS")))
    expect_db_error(db, audited(AuthorisationTemplate(code="JOB_PUBLISH")))


# ---------- Deletes ----------

def test_deleting_a_template_removes_its_steps(db):
    group = make_group(db)
    template = make_template(db)
    add(db, group_step(template, group, 1), group_step(template, group, 2))

    db.delete(template)
    db.commit()
    assert db.scalar(select(func.count()).select_from(AuthorisationTemplateStep)) == 0
    assert db.get(AuthoriserGroup, group.id) is not None


def test_group_or_authoriser_used_by_a_step_cannot_be_deleted(db):
    authoriser = make_authoriser(db)
    group = make_group(db)
    template = make_template(db)
    add(db, group_step(template, group, 1), single_step(template, authoriser, 2))

    for target in (AuthoriserGroup.__table__.delete().where(AuthoriserGroup.id == group.id),
                   Authoriser.__table__.delete().where(Authoriser.id == authoriser.id)):
        with pytest.raises(DBAPIError):
            db.execute(target)
            db.commit()
        db.rollback()


def test_deleting_a_group_removes_its_memberships_only(db):
    authoriser = make_authoriser(db)
    group = make_group(db)
    add(db, AuthoriserGroupMember(authoriser_group_id=group.id, authoriser_id=authoriser.id))

    db.delete(group)
    db.commit()
    assert db.scalar(select(func.count()).select_from(AuthoriserGroupMember)) == 0
    assert db.get(Authoriser, authoriser.id) is not None


def test_user_who_is_an_authoriser_cannot_be_deleted(db):
    make_authoriser(db, "E9")
    with pytest.raises(DBAPIError):
        db.execute(User.__table__.delete().where(User.employee_id == "E9"))
        db.commit()
    db.rollback()


# ---------- Run-time records ----------

def test_request_keeps_its_own_copy_of_the_steps(db):
    approver = make_authoriser(db, "E1")
    hr = make_group(db, "HR_MANAGERS")
    pmo = make_group(db, "PMO")
    template = make_template(db)
    add(db, group_step(template, hr, 1), group_step(template, pmo, 2))

    request = AuthorisationRequest(
        authorisation_template_id=template.id, entity_type="JOB", entity_id="42", current_step_no=1
    )
    request.steps = [
        audited(
            AuthorisationRequestStep(
                step_no=step.step_no,
                is_group=step.is_group,
                authoriser_group_id=step.authoriser_group_id,
                authoriser_id=step.authoriser_id,
                status=AuthorisationStepStatus.PENDING if step.step_no == 1 else AuthorisationStepStatus.WAITING,
            )
        )
        for step in template.steps
    ]
    add(db, request)

    # Re-order the template: PMO first, then a single authoriser instead of HR.
    first, second = template.steps
    db.delete(first)
    db.flush()
    second.step_no = 1
    db.add(single_step(template, approver, 2))
    db.commit()

    db.expire_all()
    request = db.get(AuthorisationRequest, request.id)
    assert request.status is AuthorisationStatus.PENDING and request.created_by == ACTOR
    assert [(s.step_no, s.authoriser_group.code, s.status) for s in request.steps] == [
        (1, "HR_MANAGERS", AuthorisationStepStatus.PENDING),
        (2, "PMO", AuthorisationStepStatus.WAITING),
    ]
    assert [(s.step_no, s.is_group) for s in db.get(AuthorisationTemplate, template.id).steps] == [(1, True), (2, False)]

    # A template with approval history can't be deleted.
    with pytest.raises(DBAPIError):
        db.execute(AuthorisationTemplate.__table__.delete().where(AuthorisationTemplate.id == template.id))
        db.commit()
    db.rollback()

    # Deleting the request removes its steps.
    db.delete(db.get(AuthorisationRequest, request.id))
    db.commit()
    assert db.scalar(select(func.count()).select_from(AuthorisationRequestStep)) == 0
