"""JobService: creating, editing, submitting, approvals coming back, publishing and versions."""

import io
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.authorisation import AuthorisationRequest, AuthorisationStatus
from app.models.events import OutboxEvent
from app.models.job import Job, JobAuthorisationHistory, JobQuestionAnswer, JobSelectionCriteria, WorkMode
from app.services.job import CriteriaInput, ResumeCriteriaInput
from tests.job_helpers import (  # noqa: F401  (world is a fixture)
    RECRUITER,
    TEMPLATE,
    approve,
    as_user,
    audited,
    make_job,
    reject,
    submit,
    world,
)
from tests.conftest import run_seed_files

YEAR = datetime.now(timezone.utc).year


def statuses(world, job_code):
    world.db.expire_all()
    return [(job.version, job.status.code) for job in world.jobs.get_versions(job_code)]


def job_events(db, job_id):
    rows = db.scalars(select(OutboxEvent).where(OutboxEvent.aggregate_type == "JOB",
                                                OutboxEvent.aggregate_id == str(job_id)).order_by(OutboxEvent.id))
    return [(r.payload["payload"]["from_status"], r.payload["payload"]["to_status"]) for r in rows]


# ---------- Creating and editing ----------

def test_create_job_numbers_codes_per_year_and_uses_the_default_template(world):
    run_seed_files("authorisation")  # JOB_PUBLISH, the default template
    first = make_job(world)
    second = make_job(world, authorisation_template_code=None, work_mode=WorkMode.REMOTE, location="  ")
    assert first.job_code == f"JOB-{YEAR}-0001" and second.job_code == f"JOB-{YEAR}-0002"
    assert (first.version, first.status.code, first.created_by) == (1, "DRAFT", RECRUITER)
    assert first.authorisation_template.code == TEMPLATE
    assert second.authorisation_template.code == "JOB_PUBLISH"
    assert second.location is None
    assert job_events(world.db, first.id) == [(None, "DRAFT")]


def test_create_job_needs_a_known_default_template(world):
    with pytest.raises(NotFoundException, match="JOB_PUBLISH"):
        make_job(world, authorisation_template_code=None)


@pytest.mark.parametrize("overrides, message", [
    ({"salary_min": Decimal("2000000")}, "minimum salary"),
    ({"salary_min": Decimal("-1")}, "salary range"),
    ({"vacancy": 0}, "Vacancy"),
    ({"working_days": 8}, "Working days"),
    ({"work_mode": WorkMode.ONSITE, "location": None}, "location"),
    ({"title": "  "}, "title"),
])
def test_create_job_validates_fields(world, overrides, message):
    with pytest.raises(BadRequestException, match=message):
        make_job(world, **overrides)


def resume_items(world, skills=50, projects=30, years=(1, 5), years_weight=20):
    return [
        ResumeCriteriaInput(world.r_skills.id, weightage=skills, expected_answer="Django"),
        ResumeCriteriaInput(world.r_projects.id, weightage=projects),
        ResumeCriteriaInput(world.r_years.id, expected_min=Decimal(years[0]), expected_max=Decimal(years[1]),
                            weightage=years_weight),
    ]


def test_update_job_and_changing_groups_drops_rows_outside_them(world):
    job = make_job(world, question_group_id=world.group.id, resume_criteria_group_id=world.resume_group.id)
    world.jobs.set_resume_criteria(job.id, resume_items(world))
    # Answers are no longer collected here, but rows from elsewhere are kept tidy too.
    world.db.add(audited(JobQuestionAnswer(job_id=job.id, question_id=world.q1.id, answer="Yes")))
    world.db.commit()

    job = world.jobs.update_job(job.id, title="Senior Backend Engineer", vacancy=3, question_group_id=None,
                                resume_criteria_group_id=None)
    assert (job.title, job.vacancy, job.question_group_id, job.question_answers) == (
        "Senior Backend Engineer", 3, None, [])
    assert (job.resume_criteria_group_id, job.resume_criteria) == (None, [])
    with pytest.raises(BadRequestException, match="can't be changed"):
        world.jobs.update_job(job.id, version=9)


def test_criteria_rules(world):
    job = make_job(world)
    with pytest.raises(BadRequestException, match="min and max"):
        world.jobs.set_selection_criteria(job.id, [CriteriaInput(world.years.id, expected_min=Decimal("3"))])
    with pytest.raises(BadRequestException, match="can't be more than the max"):
        world.jobs.set_selection_criteria(job.id, [CriteriaInput(world.years.id, Decimal("5"), Decimal("2"))])
    with pytest.raises(BadRequestException, match="yes or no"):
        world.jobs.set_selection_criteria(job.id, [CriteriaInput(world.notice.id)])
    # Every criterion that scores has a weightage: range and yes ones too...
    with pytest.raises(BadRequestException, match="needs a weightage from 1 to 100"):
        world.jobs.set_selection_criteria(job.id, [CriteriaInput(world.years.id, Decimal("3"), Decimal("8"))])
    with pytest.raises(BadRequestException, match="needs a weightage from 1 to 100"):
        world.jobs.set_selection_criteria(job.id, [CriteriaInput(world.notice.id, expected_yes_no=True)])
    # ...but an expected "no" means not required: it takes none.
    with pytest.raises(BadRequestException, match="not required, so it takes no weightage"):
        world.jobs.set_selection_criteria(job.id, [CriteriaInput(world.notice.id, expected_yes_no=False, weightage=10)])
    with pytest.raises(BadRequestException, match="more than 100 \\(now 110\\)"):
        world.jobs.set_selection_criteria(job.id, [CriteriaInput(world.design.id, weightage=60),
                                                   CriteriaInput(world.years.id, Decimal("1"), Decimal("2"), weightage=50)])
    # Less than 100 is fine while editing (criteria are added one at a time)...
    world.jobs.set_selection_criteria(job.id, [CriteriaInput(world.design.id, weightage=60)])
    # ...but not when sending for approval.
    with pytest.raises(BadRequestException, match="Criteria weightages must add up to 100 \\(now 60\\)"):
        submit(world, job)
    with pytest.raises(BadRequestException, match="only be added once"):
        world.jobs.set_selection_criteria(job.id, [CriteriaInput(world.design.id, weightage=100)] * 2)

    items = [
        CriteriaInput(world.years.id, Decimal("3"), Decimal("8"), expected_yes_no=True, weightage=20),  # yes/no cleared
        CriteriaInput(world.design.id, weightage=50, expected_answer=" Strong "),
        CriteriaInput(world.coding.id, weightage=20),
        CriteriaInput(world.notice.id, expected_yes_no=True, weightage=10),
    ]
    job = world.jobs.set_selection_criteria(job.id, items)
    job = world.jobs.set_selection_criteria(job.id, items)  # replacing with the same criteria works
    assert [(c.selection_criteria_id, c.expected_yes_no, c.weightage, c.expected_answer)
            for c in job.selection_criteria] == [
        (world.years.id, None, 20, None),
        (world.design.id, None, 50, "Strong"),
        (world.coding.id, None, 20, None),
        (world.notice.id, True, 10, None),
    ]
    # Every type counts towards the 100; an expected "no" adds nothing.
    world.jobs.set_selection_criteria(job.id, items[:3] + [CriteriaInput(world.notice.id, expected_yes_no=False)])
    with pytest.raises(BadRequestException, match="must add up to 100 \\(now 90\\)"):
        submit(world, job)
    world.jobs.set_selection_criteria(job.id, items)
    assert submit(world, job).status.code == "PENDING_APPROVAL"


def test_drafts_saved_under_the_old_rules_need_weights_before_submitting(world):
    job = make_job(world)
    world.jobs.set_selection_criteria(job.id, [CriteriaInput(world.design.id, weightage=100)])
    # A range row saved before range criteria took a weightage:
    world.db.add(audited(JobSelectionCriteria(job_id=job.id, selection_criteria_id=world.years.id,
                                              expected_min=Decimal("1"), expected_max=Decimal("3"))))
    world.db.commit()
    with pytest.raises(BadRequestException, match="Give these criteria a weightage.*Years of Python"):
        submit(world, job)


def test_resume_criteria_rules(world):
    job = make_job(world)
    with pytest.raises(BadRequestException, match="resume criteria group first"):
        world.jobs.set_resume_criteria(job.id, resume_items(world))
    world.jobs.update_job(job.id, resume_criteria_group_id=world.resume_group.id)

    with pytest.raises(BadRequestException, match="not in the job's group"):
        world.jobs.set_resume_criteria(job.id, [ResumeCriteriaInput(world.r_degree.id, expected_yes_no=True)])
    with pytest.raises(BadRequestException, match="only be set once"):
        world.jobs.set_resume_criteria(job.id, resume_items(world)[:1] * 2)
    with pytest.raises(BadRequestException, match="min and max"):
        world.jobs.set_resume_criteria(job.id, [ResumeCriteriaInput(world.r_years.id, expected_min=Decimal(1))])
    with pytest.raises(BadRequestException, match="needs a weightage from 1 to 100"):
        world.jobs.set_resume_criteria(job.id, [ResumeCriteriaInput(world.r_years.id, Decimal(1), Decimal(2))])
    with pytest.raises(BadRequestException, match="Resume criteria weightages can't add up to more than 100"):
        world.jobs.set_resume_criteria(job.id, resume_items(world, skills=70, projects=40))

    # Some criteria may be left for later while editing...
    job = world.jobs.set_resume_criteria(job.id, resume_items(world)[:1])
    with pytest.raises(BadRequestException, match=f"missing: {world.r_projects.id}, {world.r_years.id}"):
        submit(world, job)
    # ...and weights under 100 save, but can't be sent.
    world.jobs.set_resume_criteria(job.id, resume_items(world, skills=50, projects=20))
    with pytest.raises(BadRequestException, match="Resume criteria weightages must add up to 100 \\(now 90\\)"):
        submit(world, job)

    job = world.jobs.set_resume_criteria(job.id, resume_items(world))
    assert [(r.resume_criteria_id, r.weightage, r.expected_answer, r.expected_min) for r in job.resume_criteria] == [
        (world.r_skills.id, 50, "Django", None),
        (world.r_projects.id, 30, None, None),
        (world.r_years.id, 20, None, Decimal("1.00")),
    ]
    # The pass mark comes with the resume criteria.
    with pytest.raises(BadRequestException, match="resume pass mark"):
        submit(world, job)
    with pytest.raises(BadRequestException, match="pass mark must be from 1 to 100"):
        world.jobs.update_job(job.id, resume_pass_mark=101)
    job = world.jobs.update_job(job.id, resume_pass_mark=60)
    assert job.resume_pass_mark == 60
    assert submit(world, job).status.code == "PENDING_APPROVAL"


# ---------- Submitting and approval outcomes ----------

def test_questions_are_only_attached(world):
    """A question group needs no answers before approval (answers come from elsewhere)."""
    job = make_job(world, question_group_id=world.group.id)
    assert submit(world, job).status.code == "PENDING_APPROVAL"


def test_submit_then_approve_then_publish(world):
    job = make_job(world)
    job = submit(world, job)
    assert job.status.code == "PENDING_APPROVAL"
    request = world.db.get(AuthorisationRequest, job.authorisation_request_id)
    assert (request.entity_type, request.entity_id, request.created_by) == ("JOB", str(job.id), RECRUITER)
    [history] = world.jobs.get_history(job.id)
    assert (history.outcome, history.created_by) == (AuthorisationStatus.PENDING, RECRUITER)
    with pytest.raises(BadRequestException, match="Can't edit a job that is pending approval"):
        world.jobs.update_job(job.id, title="Changed")

    job = approve(world, job)
    assert job.status.code == "APPROVED"
    [history] = world.jobs.get_history(job.id)
    assert history.outcome == AuthorisationStatus.APPROVED and history.completed_at is not None

    with as_user(RECRUITER):
        job = world.jobs.publish(job.id)
    assert job.status.code == "PUBLISHED"
    assert job_events(world.db, job.id) == [
        (None, "DRAFT"), ("DRAFT", "PENDING_APPROVAL"), ("PENDING_APPROVAL", "APPROVED"), ("APPROVED", "PUBLISHED"),
    ]


def test_rejection_returns_to_draft_and_resubmitting_keeps_history(world):
    job = submit(world, make_job(world))
    job = reject(world, job, "Salary too high")
    assert job.status.code == "DRAFT"
    world.jobs.update_job(job.id, salary_max=Decimal("1500000"))
    job = approve(world, submit(world, job))
    history = world.jobs.get_history(job.id)
    assert [(h.outcome, h.outcome_comment) for h in history] == [
        (AuthorisationStatus.REJECTED, "Salary too high"),
        (AuthorisationStatus.APPROVED, None),
    ]
    assert job.authorisation_request_id == history[-1].authorisation_request_id


def test_observer_ignores_repeated_and_stale_events(world):
    job = submit(world, make_job(world))
    job = approve(world, job)
    # Delivering the same outcome again changes nothing.
    assert world.jobs.apply_request_outcome(job.id, job.authorisation_request_id, AuthorisationStatus.REJECTED,
                                            "late") is False
    assert world.jobs.get_job(job.id).status.code == "APPROVED"
    assert world.jobs.apply_request_outcome(job.id, 123456, AuthorisationStatus.APPROVED) is False
    assert world.jobs.apply_request_outcome(999999, 1, AuthorisationStatus.APPROVED) is False


def test_cancelling_the_request_elsewhere_returns_the_job_to_draft(world):
    job = submit(world, make_job(world))
    with as_user("ADMIN"):
        world.requests.cancel_request(job.authorisation_request_id, "Wrong template")
    world.dispatcher.dispatch_pending()
    world.db.expire_all()
    assert world.jobs.get_job(job.id).status.code == "DRAFT"
    assert world.jobs.get_history(job.id)[0].outcome_comment == "Wrong template"


def test_withdraw_and_cancel_close_the_request_in_the_same_transaction(world):
    job = submit(world, make_job(world))
    with as_user(RECRUITER):
        job = world.jobs.withdraw(job.id, "Need to fix salary")
    assert job.status.code == "DRAFT"
    assert world.db.get(AuthorisationRequest, job.authorisation_request_id).status == AuthorisationStatus.CANCELLED
    assert world.jobs.get_history(job.id)[0].outcome == AuthorisationStatus.CANCELLED
    world.dispatcher.dispatch_pending()  # the request_cancelled event finds nothing left to do
    world.db.expire_all()
    assert world.jobs.get_job(job.id).status.code == "DRAFT"

    job = submit(world, job)
    with as_user(RECRUITER):
        job = world.jobs.cancel(job.id, "Role closed")
    assert job.status.code == "CANCELLED"
    assert world.db.get(AuthorisationRequest, job.authorisation_request_id).status == AuthorisationStatus.CANCELLED


def test_submit_is_atomic_when_the_request_cannot_start(world):
    job = make_job(world)
    with as_user("ADMIN"):
        # Another pending request for the same record blocks the new one.
        world.requests.start_request(TEMPLATE, "JOB", job.id)
    with pytest.raises(ConflictException):
        submit(world, job)
    world.db.expire_all()
    job = world.jobs.get_job(job.id)
    assert (job.status.code, job.authorisation_request_id) == ("DRAFT", None)
    assert world.db.scalars(select(JobAuthorisationHistory)).all() == []


# ---------- Versions ----------

def test_new_version_copies_the_job_and_publishing_archives_the_old_one(world):
    job = make_job(world, question_group_id=world.group.id, resume_criteria_group_id=world.resume_group.id,
                   resume_pass_mark=55)
    world.jobs.set_selection_criteria(job.id, [CriteriaInput(world.design.id, weightage=100)])
    world.jobs.set_resume_criteria(job.id, resume_items(world))
    world.jobs.upload_jd(job.id, io.BytesIO(b"%PDF v1"), "jd.pdf")
    job = approve(world, submit(world, job))
    with as_user(RECRUITER):
        world.jobs.publish(job.id)
        v2 = world.jobs.create_new_version(job.id)
        with pytest.raises(ConflictException, match="open version"):
            world.jobs.create_new_version(job.id)

    assert (v2.job_code, v2.version, v2.status.code, v2.jd_path) == (job.job_code, 2, "DRAFT", job.jd_path)
    assert [c.weightage for c in v2.selection_criteria] == [100]
    assert (v2.question_group_id, v2.resume_criteria_group_id) == (world.group.id, world.resume_group.id)
    assert [(r.resume_criteria_id, r.weightage) for r in v2.resume_criteria] == [
        (world.r_skills.id, 50), (world.r_projects.id, 30), (world.r_years.id, 20)]
    assert v2.resume_pass_mark == 55
    assert v2.authorisation_request_id is None

    world.jobs.update_job(v2.id, vacancy=5)
    v2 = approve(world, submit(world, v2))
    with as_user(RECRUITER):
        world.jobs.publish(v2.id)
    assert statuses(world, job.job_code) == [(1, "ARCHIVED"), (2, "PUBLISHED")]
    assert [j.version for j in world.jobs.list_jobs()] == [2]
    assert len(world.jobs.list_jobs(latest_only=False)) == 2


def test_hold_resume_and_list_filters(world):
    job = approve(world, submit(world, make_job(world)))
    with as_user(RECRUITER):
        world.jobs.publish(job.id)
        assert world.jobs.hold(job.id, "Budget freeze").status.code == "ON_HOLD"
        assert world.jobs.resume(job.id).status.code == "PUBLISHED"
    make_job(world, title="Data Analyst")
    assert [j.title for j in world.jobs.list_jobs(status="DRAFT")] == ["Data Analyst"]
    assert [j.title for j in world.jobs.list_jobs(search="analyst")] == ["Data Analyst"]


# ---------- Job description file ----------

def test_upload_and_download_jd(world):
    job = make_job(world)
    job = world.jobs.upload_jd(job.id, io.BytesIO(b"%PDF first"), "Backend JD.pdf")
    assert job.jd_path == f"JD/{job.job_code}/v1_Backend_JD.pdf"
    assert (world.storage_root / job.jd_path).read_bytes() == b"%PDF first"

    job = world.jobs.upload_jd(job.id, io.BytesIO(b"docx bytes"), "jd.docx")
    assert not (world.storage_root / f"JD/{job.job_code}/v1_Backend_JD.pdf").exists()  # replaced file removed
    download = world.jobs.download_jd(job.id)
    with download.stream as stream:
        assert stream.read() == b"docx bytes"
    assert download.filename == "v1_jd.docx"

    with pytest.raises(BadRequestException, match=".pdf"):
        world.jobs.upload_jd(job.id, io.BytesIO(b"x"), "jd.exe")
    submit(world, job)
    with pytest.raises(BadRequestException, match="Can't edit"):
        world.jobs.upload_jd(job.id, io.BytesIO(b"%PDF"), "late.pdf")


def test_download_without_a_jd(world):
    job = make_job(world)
    with pytest.raises(NotFoundException, match="no job description"):
        world.jobs.download_jd(job.id)
    with pytest.raises(NotFoundException):
        world.jobs.get_job(999999)
    assert world.db.scalar(select(Job.id).where(Job.id == job.id)) == job.id
