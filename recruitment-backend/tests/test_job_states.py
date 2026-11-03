"""The job state machine: every status × action pair is refused or lands on the expected status."""

import pytest

from app.core.exceptions import BadRequestException
from app.models.job import JobStatusCode
from tests.job_helpers import RECRUITER, approve, as_user, make_job, submit, world  # noqa: F401

S = JobStatusCode

# action -> {from status: expected status}; anything not listed must be refused.
ALLOWED = {
    "edit": {S.DRAFT: S.DRAFT},
    "submit": {S.DRAFT: S.PENDING_APPROVAL},
    "withdraw": {S.PENDING_APPROVAL: S.DRAFT},
    "publish": {S.APPROVED: S.PUBLISHED},
    "hold": {S.PUBLISHED: S.ON_HOLD},
    "resume": {S.ON_HOLD: S.PUBLISHED},
    "cancel": {s: S.CANCELLED for s in (S.DRAFT, S.PENDING_APPROVAL, S.APPROVED, S.PUBLISHED, S.ON_HOLD)},
    # The source keeps its status; a new DRAFT version is created.
    "create_new_version": {S.APPROVED: S.APPROVED, S.PUBLISHED: S.PUBLISHED, S.ON_HOLD: S.ON_HOLD},
}


def job_in(world, status: JobStatusCode):
    """Drive a fresh job to `status` through the real lifecycle."""
    job = make_job(world)
    with as_user(RECRUITER):
        if status == S.DRAFT:
            return job
        if status == S.CANCELLED:
            return world.jobs.cancel(job.id)
        job = submit(world, job)
        if status == S.PENDING_APPROVAL:
            return job
        job = approve(world, job)
        if status == S.APPROVED:
            return job
        job = world.jobs.publish(job.id)
        if status == S.PUBLISHED:
            return job
        if status == S.ON_HOLD:
            return world.jobs.hold(job.id)
        # ARCHIVED: publish a second version.
        v2 = world.jobs.create_new_version(job.id)
        v2 = approve(world, submit(world, v2))
        world.jobs.publish(v2.id)
        world.db.expire_all()
        return world.jobs.get_job(job.id)


def run(world, action, job):
    with as_user(RECRUITER):
        if action == "edit":
            return world.jobs.update_job(job.id, vacancy=4)
        if action in {"withdraw", "hold", "cancel"}:
            return getattr(world.jobs, action)(job.id, "reason")
        return getattr(world.jobs, action)(job.id)


@pytest.mark.parametrize("status", list(S))
@pytest.mark.parametrize("action", list(ALLOWED))
def test_state_matrix(world, status, action):
    job = job_in(world, status)
    assert job.status.code == status
    expected = ALLOWED[action].get(status)
    if expected is None:
        with pytest.raises(BadRequestException, match="Can't"):
            run(world, action, job)
        world.db.expire_all()
        assert world.jobs.get_job(job.id).status.code == status  # nothing changed
    else:
        run(world, action, job)
        world.db.expire_all()
        assert world.jobs.get_job(job.id).status.code == expected
