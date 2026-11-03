"""Authorisation services: configuration, the approval run, and the events it records."""

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.core.context import request_context
from app.core.exceptions import BadRequestException, ConflictException, ForbiddenException, NotFoundException
from app.models.authorisation import AuthorisationStatus, AuthorisationStepStatus
from app.models.events import OutboxEvent
from app.services.authorisation import (
    AuthorisationRequestService,
    AuthorisationTemplateService,
    AuthoriserGroupService,
    AuthoriserService,
)
from app.services.user.user_service import UserService
from tests.conftest import run_seed_files

ADMIN = "ADMIN1"
S = AuthorisationStepStatus


@pytest.fixture(autouse=True)
def signed_in_admin():
    with request_context(ADMIN, "test-session"):
        yield


@pytest.fixture
def svc(db):
    return SimpleNamespace(
        users=UserService(db),
        authorisers=AuthoriserService(db),
        groups=AuthoriserGroupService(db),
        templates=AuthorisationTemplateService(db),
        requests=AuthorisationRequestService(db),
    )


def person(svc, employee_id, department="HR", active_user=True):
    svc.users.create_user(f"Name {employee_id}", employee_id, "password-123")
    authoriser = svc.authorisers.create_authoriser(employee_id, department)
    if not active_user:
        svc.users.update_user(employee_id, is_active=False)
    return authoriser


def as_user(employee_id):
    return request_context(employee_id, "s-" + employee_id)


def events(db, request_id=None):
    query = select(OutboxEvent).order_by(OutboxEvent.id)
    if request_id is not None:
        query = query.where(OutboxEvent.aggregate_id == str(request_id))
    return list(db.scalars(query))


def event_summary(db, request_id):
    """(type without prefix, step_no) for each recorded event."""
    return [
        (row.event_type.removeprefix("authorisation."), row.payload["payload"].get("step_no"))
        for row in events(db, request_id)
    ]


@pytest.fixture
def job_chain(svc):
    """Seeded JOB_PUBLISH (HR → Finance → PMO) with two HR managers, one finance manager and one PMO."""
    run_seed_files("authorisation")
    hr = svc.groups.get_by_code("HR_MANAGERS")
    finance = svc.groups.get_by_code("FINANCE_MANAGERS")
    pmo = svc.groups.get_by_code("PMO")
    people = {
        "HR1": person(svc, "HR1", "HR"),
        "HR2": person(svc, "HR2", "HR"),
        "FIN1": person(svc, "FIN1", "Finance"),
        "PMO1": person(svc, "PMO1", "PMO"),
        "OUT": person(svc, "OUT", "Sales"),
    }
    svc.groups.add_member(hr.id, people["HR1"].id)
    svc.groups.add_member(hr.id, people["HR2"].id)
    svc.groups.add_member(finance.id, people["FIN1"].id)
    svc.groups.add_member(pmo.id, people["PMO1"].id)
    return SimpleNamespace(hr=hr, finance=finance, pmo=pmo, people=people)


# ---------- Authorisers ----------

def test_authoriser_rules(svc):
    with pytest.raises(NotFoundException):
        svc.authorisers.create_authoriser("NOPE", "HR")
    svc.users.create_user("Ina", "E1", "password-123")
    svc.users.update_user("E1", is_active=False)
    with pytest.raises(BadRequestException, match="inactive"):
        svc.authorisers.create_authoriser("E1", "HR")

    authoriser = person(svc, "E2", "  Finance ")
    assert authoriser.department == "Finance" and authoriser.created_by == ADMIN
    with pytest.raises(ConflictException, match="already an authoriser"):
        svc.authorisers.create_authoriser("E2", "HR")

    updated = svc.authorisers.update_authoriser(authoriser.id, department="Audit", is_active=False)
    assert (updated.department, updated.is_active, updated.modified_by) == ("Audit", False, ADMIN)
    assert svc.authorisers.list_authorisers(active_only=True) == []


def test_authoriser_used_in_a_template_cannot_be_deleted(svc):
    authoriser = person(svc, "E1")
    template = svc.templates.create_template("offer", "Offers")
    svc.templates.add_step(template.id, is_group=False, authoriser_id=authoriser.id)
    with pytest.raises(ConflictException, match="template OFFER step 1"):
        svc.authorisers.delete_authoriser(authoriser.id)

    other = person(svc, "E2")
    group = svc.groups.create_group("x")
    svc.groups.add_member(group.id, other.id)
    svc.authorisers.delete_authoriser(other.id)  # membership goes with it
    assert svc.groups.get_group(group.id).members == []


# ---------- Groups ----------

def test_group_rules(svc):
    group = svc.groups.create_group(" hr_managers ", "HR managers")
    assert group.code == "HR_MANAGERS"
    with pytest.raises(ConflictException):
        svc.groups.create_group("HR_MANAGERS")
    renamed = svc.groups.update_group(group.id, code="hr_leads", description=None)
    assert (renamed.code, renamed.description) == ("HR_LEADS", None)

    first, second = person(svc, "E1"), person(svc, "E2")
    svc.groups.add_member(group.id, first.id)
    svc.groups.add_member(group.id, second.id)
    with pytest.raises(ConflictException, match="already in HR_LEADS"):
        svc.groups.add_member(group.id, first.id)
    svc.authorisers.update_authoriser(second.id, is_active=False)
    assert svc.groups.active_member_employee_ids(group.id) == ["E1"]

    svc.groups.remove_member(group.id, first.id)
    with pytest.raises(NotFoundException):
        svc.groups.remove_member(group.id, first.id)

    template = svc.templates.create_template("T")
    svc.templates.add_step(template.id, is_group=True, authoriser_group_id=group.id)
    with pytest.raises(ConflictException, match="template T step 1"):
        svc.groups.delete_group(group.id)


# ---------- Templates and step order ----------

def step_targets(svc, template_id):
    return [
        (step.step_no, step.authoriser_group.code if step.is_group else step.authoriser.employee_id)
        for step in svc.templates.get_template(template_id).steps
    ]


def test_steps_can_be_added_inserted_reordered_and_removed(svc):
    a, b, c = (svc.groups.create_group(code) for code in ("A", "B", "C"))
    solo = person(svc, "SOLO")
    template = svc.templates.create_template("chain")

    step_a = svc.templates.add_step(template.id, True, authoriser_group_id=a.id)
    step_c = svc.templates.add_step(template.id, True, authoriser_group_id=c.id)
    step_b = svc.templates.add_step(template.id, True, authoriser_group_id=b.id, position=2)
    assert step_targets(svc, template.id) == [(1, "A"), (2, "B"), (3, "C")]

    svc.templates.reorder_steps(template.id, [step_c.id, step_a.id, step_b.id])
    assert step_targets(svc, template.id) == [(1, "C"), (2, "A"), (3, "B")]

    svc.templates.update_step(step_a.id, is_group=False, authoriser_id=solo.id)
    assert step_targets(svc, template.id) == [(1, "C"), (2, "SOLO"), (3, "B")]

    svc.templates.remove_step(step_c.id)
    assert step_targets(svc, template.id) == [(1, "SOLO"), (2, "B")]
    svc.templates.add_step(template.id, True, authoriser_group_id=c.id, position=1)
    assert step_targets(svc, template.id) == [(1, "C"), (2, "SOLO"), (3, "B")]


def test_invalid_step_changes(svc):
    group = svc.groups.create_group("G")
    authoriser = person(svc, "E1")
    template = svc.templates.create_template("T")
    step = svc.templates.add_step(template.id, True, authoriser_group_id=group.id)

    with pytest.raises(BadRequestException):
        svc.templates.add_step(template.id, True)  # no group
    with pytest.raises(BadRequestException):
        svc.templates.add_step(template.id, False, authoriser_group_id=group.id, authoriser_id=authoriser.id)
    with pytest.raises(NotFoundException):
        svc.templates.add_step(template.id, True, authoriser_group_id=999)
    with pytest.raises(BadRequestException, match="between 1 and 2"):
        svc.templates.add_step(template.id, True, authoriser_group_id=group.id, position=5)
    with pytest.raises(BadRequestException):
        svc.templates.reorder_steps(template.id, [step.id, step.id])
    with pytest.raises(ConflictException):
        svc.templates.create_template("t")


# ---------- The approval run ----------

def test_full_job_publish_run(db, svc, job_chain):
    with as_user("HR1"):  # HR creates the job and asks for approval
        request = svc.requests.start_request("job_publish", "job", 42)
    assert (request.status, request.current_step_no, request.created_by) == (AuthorisationStatus.PENDING, 1, "HR1")
    assert [step.status for step in request.steps] == [S.PENDING, S.WAITING, S.WAITING]
    assert not svc.requests.is_approved("JOB", "42")

    for approver, step_no in (("HR2", 1), ("FIN1", 2), ("PMO1", 3)):
        with as_user(approver):
            request = svc.requests.approve(request.id, step_no, comment=f"ok from {approver}")

    assert request.status == AuthorisationStatus.APPROVED
    assert request.current_step_no is None and request.completed_at is not None
    assert [(s.status, s.decided_by, s.comment) for s in request.steps] == [
        (S.APPROVED, "HR2", "ok from HR2"),
        (S.APPROVED, "FIN1", "ok from FIN1"),
        (S.APPROVED, "PMO1", "ok from PMO1"),
    ]
    assert svc.requests.is_approved("JOB", 42)

    assert event_summary(db, request.id) == [
        ("approval_requested", 1),
        ("step_approved", 1),
        ("approval_requested", 2),
        ("step_approved", 2),
        ("approval_requested", 3),
        ("step_approved", 3),
        ("request_approved", None),
    ]
    first = events(db, request.id)[0].payload
    assert first["version"] == 1 and first["event_id"] and first["source"] == "hr-recruitment"
    assert first["payload"] == {
        "request_id": request.id,
        "template_code": "JOB_PUBLISH",
        "entity_type": "JOB",
        "entity_id": "42",
        "requested_by": "HR1",
        "step_no": 1,
        "is_group": True,
        "authoriser_group_code": "HR_MANAGERS",
        "approver_employee_ids": ["HR1", "HR2"],
    }


def test_any_one_member_decides_a_group_step(svc, job_chain):
    request = svc.requests.start_request("JOB_PUBLISH", "JOB", "1")
    with as_user("HR1"):
        svc.requests.approve(request.id, 1)
    with as_user("HR2"), pytest.raises(BadRequestException, match="Step 1 was already decided"):
        svc.requests.approve(request.id, 1)  # clicked on the same step a moment later
    with as_user("HR2"), pytest.raises(ForbiddenException, match="step 2 \\(FINANCE_MANAGERS\\)"):
        svc.requests.approve(request.id, 2)


def test_only_current_approvers_can_decide(db, svc, job_chain):
    request = svc.requests.start_request("JOB_PUBLISH", "JOB", "1")
    before = len(events(db))
    with as_user("OUT"), pytest.raises(ForbiddenException):
        svc.requests.approve(request.id, 1)
    with as_user("FIN1"), pytest.raises(ForbiddenException):  # right person, wrong step
        svc.requests.approve(request.id, 1)
    svc.authorisers.update_authoriser(job_chain.people["HR2"].id, is_active=False)
    with as_user("HR2"), pytest.raises(ForbiddenException):
        svc.requests.approve(request.id, 1)
    assert len(events(db)) == before  # failed decisions record nothing
    assert svc.requests.can_decide(request, "HR1") and not svc.requests.can_decide(request, "HR2")


def test_requester_and_one_person_can_approve_every_step(svc, job_chain):
    for group in (job_chain.finance, job_chain.pmo):
        svc.groups.add_member(group.id, job_chain.people["HR1"].id)
    with as_user("HR1"):
        request = svc.requests.start_request("JOB_PUBLISH", "JOB", "7")
        for step_no in (1, 2, 3):
            request = svc.requests.approve(request.id, step_no)
    assert request.status == AuthorisationStatus.APPROVED
    assert {step.decided_by for step in request.steps} == {"HR1"}


def test_reject_ends_the_request_and_allows_a_new_one(db, svc, job_chain):
    request = svc.requests.start_request("JOB_PUBLISH", "JOB", "9")
    with as_user("HR1"):
        svc.requests.approve(request.id, 1)
    with as_user("FIN1"), pytest.raises(BadRequestException, match="reason"):
        svc.requests.reject(request.id, 2, "   ")
    with as_user("FIN1"):
        request = svc.requests.reject(request.id, 2, "Budget too high")
    assert request.status == AuthorisationStatus.REJECTED and request.completed_at is not None
    assert [(s.status, s.comment) for s in request.steps] == [
        (S.APPROVED, None),
        (S.REJECTED, "Budget too high"),
        (S.CANCELLED, None),
    ]
    assert event_summary(db, request.id)[-1] == ("request_rejected", 2)
    with as_user("PMO1"), pytest.raises(BadRequestException, match="already rejected"):
        svc.requests.approve(request.id, 3)

    again = svc.requests.start_request("JOB_PUBLISH", "JOB", "9")
    assert again.id != request.id and svc.requests.latest_for_entity("JOB", "9").id == again.id
    assert not svc.requests.is_approved("JOB", "9")


def test_cancel_only_while_pending(db, svc, job_chain):
    request = svc.requests.start_request("JOB_PUBLISH", "JOB", "5")
    cancelled = svc.requests.cancel_request(request.id, "Job withdrawn")
    assert cancelled.status == AuthorisationStatus.CANCELLED
    assert [(s.status, s.comment) for s in cancelled.steps] == [
        (S.CANCELLED, "Job withdrawn"),
        (S.CANCELLED, None),
        (S.CANCELLED, None),
    ]
    payload = events(db, request.id)[-1].payload["payload"]
    assert payload["cancelled_by"] == ADMIN and payload["reason"] == "Job withdrawn"
    with pytest.raises(BadRequestException, match="already cancelled"):
        svc.requests.cancel_request(request.id)


def test_start_is_refused_when_it_could_not_finish(svc, job_chain):
    svc.requests.start_request("JOB_PUBLISH", "JOB", "1")
    with pytest.raises(ConflictException, match="already has a pending"):
        svc.requests.start_request("JOB_PUBLISH", "job", " 1 ")
    with pytest.raises(NotFoundException):
        svc.requests.start_request("NOPE", "JOB", "2")

    svc.templates.create_template("EMPTY")
    with pytest.raises(BadRequestException, match="no steps"):
        svc.requests.start_request("EMPTY", "JOB", "2")

    svc.groups.remove_member(job_chain.finance.id, job_chain.people["FIN1"].id)
    with pytest.raises(BadRequestException, match="Step 2 \\(FINANCE_MANAGERS\\) has no active approver"):
        svc.requests.start_request("JOB_PUBLISH", "JOB", "2")


def test_template_changes_do_not_affect_a_running_request(svc, job_chain):
    request = svc.requests.start_request("JOB_PUBLISH", "JOB", "3")
    template = svc.templates.get_by_code("JOB_PUBLISH")
    first, second, third = template.steps
    svc.templates.reorder_steps(template.id, [third.id, second.id, first.id])
    svc.templates.remove_step(second.id)

    request = svc.requests.get_request(request.id)
    assert [step.authoriser_group.code for step in request.steps] == ["HR_MANAGERS", "FINANCE_MANAGERS", "PMO"]
    with as_user("HR1"):
        svc.requests.approve(request.id, 1)
    assert svc.requests.get_request(request.id).current_step_no == 2
    with pytest.raises(ConflictException, match="has approval requests"):
        svc.templates.delete_template(template.id)


def test_inbox_lists_what_each_person_can_decide(svc, job_chain):
    first = svc.requests.start_request("JOB_PUBLISH", "JOB", "1")
    second = svc.requests.start_request("JOB_PUBLISH", "JOB", "2")
    with as_user("HR1"):
        svc.requests.approve(first.id, 1)

    assert [r.id for r in svc.requests.pending_for("HR2")] == [second.id]
    assert [r.id for r in svc.requests.pending_for("FIN1")] == [first.id]
    assert svc.requests.pending_for("PMO1") == []
    assert svc.requests.pending_for("OUT") == []
    assert svc.requests.approvers_for_step(svc.requests.get_request(second.id).steps[0]) == ["HR1", "HR2"]

    assert [r.id for r in svc.requests.list_requests(status=AuthorisationStatus.PENDING)] == [second.id, first.id]
    assert [r.id for r in svc.requests.list_requests(entity_type="job", entity_id="1")] == [first.id]
    assert len(svc.requests.list_requests(requested_by=ADMIN)) == 2
