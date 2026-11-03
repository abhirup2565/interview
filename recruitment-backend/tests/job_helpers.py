"""Shared setup for the job service tests."""

from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.core.context import request_context
from app.events import OutboxDispatcher
from app.core.database import SessionLocal
from app.models.job import WorkMode
from app.models.question_bank import SelectionCriteriaType
from app.services.authorisation import AuthorisationRequestService, AuthorisationTemplateService, AuthoriserService
from app.services.documents import DocumentService, LocalDocumentStorage
from app.services.job import JobApprovalObserver, JobService
from app.services.question_bank import (
    QuestionCategoryService,
    QuestionGroupService,
    QuestionService,
    SelectionCriteriaService,
)
from app.services.resume_criteria import (
    ResumeCriteriaCategoryService,
    ResumeCriteriaGroupService,
    ResumeCriteriaService,
)
from app.services.user.user_service import UserService
from tests.conftest import run_seed_files

RECRUITER = "REC1"
APPROVER = "APP1"
TEMPLATE = "JOB_TEST"


def audited(obj, actor="TEST"):
    obj.set_audit_mixin_on_create(actor)
    return obj


def as_user(employee_id):
    return request_context(employee_id, "s-" + employee_id)


@pytest.fixture
def world(db, tmp_path):
    """Job statuses, a one-step template approved by APP1, and a small question bank."""
    run_seed_files("job")
    with as_user("SETUP"):
        users = UserService(db)
        users.create_user("Approver", APPROVER, "password-123")
        authoriser = AuthoriserService(db).create_authoriser(APPROVER, "HR")
        templates = AuthorisationTemplateService(db)
        template = templates.create_template(TEMPLATE, "Test chain")
        templates.add_step(template.id, is_group=False, authoriser_id=authoriser.id)

        category = QuestionCategoryService(db).create_category("Logistics")
        questions = QuestionService(db)
        q1 = questions.create_question("Is relocation offered?", category.id)
        q2 = questions.create_question("Is there a notice buyout?", category.id)
        groups = QuestionGroupService(db)
        group = groups.create_group("backend", "Backend screening")
        groups.add_question(group.id, q1.id)
        groups.add_question(group.id, q2.id)

        criteria = SelectionCriteriaService(db)
        years = criteria.create_criteria("Years of Python", SelectionCriteriaType.RANGE)
        design = criteria.create_criteria("System design", SelectionCriteriaType.WEIGHTED)
        coding = criteria.create_criteria("Coding", SelectionCriteriaType.WEIGHTED)
        notice = criteria.create_criteria("Can join in 30 days?", SelectionCriteriaType.YES_NO)

        # Resume shortlisting criteria: a group of three (skills 60 + projects 40 weighted, one range).
        resume_category = ResumeCriteriaCategoryService(db).create_category("Skills")
        resume = ResumeCriteriaService(db)
        r_skills = resume.create_criteria("Python on resume", SelectionCriteriaType.WEIGHTED, resume_category.id)
        r_projects = resume.create_criteria("Shipped projects", SelectionCriteriaType.WEIGHTED, resume_category.id)
        r_years = resume.create_criteria("Years of experience", SelectionCriteriaType.RANGE, resume_category.id)
        r_degree = resume.create_criteria("Has a degree", SelectionCriteriaType.YES_NO, resume_category.id)
        resume_groups = ResumeCriteriaGroupService(db)
        resume_group = resume_groups.create_group("backend_resume")
        for item in (r_skills, r_projects, r_years):
            resume_groups.add_criteria(resume_group.id, item.id)

    jobs = JobService(db, documents=DocumentService(LocalDocumentStorage(tmp_path)))
    dispatcher = OutboxDispatcher(SessionLocal)
    dispatcher.subscribe(JobApprovalObserver(SessionLocal))
    return SimpleNamespace(
        db=db,
        jobs=jobs,
        requests=AuthorisationRequestService(db),
        dispatcher=dispatcher,
        storage_root=tmp_path,
        group=group,
        q1=q1,
        q2=q2,
        years=years,
        design=design,
        coding=coding,
        notice=notice,
        resume_group=resume_group,
        r_skills=r_skills,
        r_projects=r_projects,
        r_years=r_years,
        r_degree=r_degree,
    )


def job_fields(**overrides):
    fields = dict(
        title="Backend Engineer",
        salary_min=Decimal("1000000"),
        salary_max=Decimal("1800000"),
        vacancy=2,
        working_days=5,
        work_mode=WorkMode.HYBRID,
        location="Pune",
        authorisation_template_code=TEMPLATE,
    )
    fields.update(overrides)
    return fields


def make_job(world, **overrides):
    with as_user(RECRUITER):
        return world.jobs.create_job(**job_fields(**overrides))


def submit(world, job):
    with as_user(RECRUITER):
        return world.jobs.submit(job.id)


def approve(world, job):
    """APP1 approves the job's request, then the observer moves the job on."""
    with as_user(APPROVER):
        world.requests.approve(job.authorisation_request_id, 1, "Looks good")
    world.dispatcher.dispatch_pending()
    world.db.expire_all()
    return world.jobs.get_job(job.id)


def reject(world, job, comment="Salary too high"):
    with as_user(APPROVER):
        world.requests.reject(job.authorisation_request_id, 1, comment)
    world.dispatcher.dispatch_pending()
    world.db.expire_all()
    return world.jobs.get_job(job.id)
