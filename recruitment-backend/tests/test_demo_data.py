"""The demo data script still loads, so its jobs follow the current job rules
(e.g. weightages adding up to 100, a resume pass mark)."""

from sqlalchemy import select

from app.core.config import settings
from app.models.job import Job
from seed.demo import load_demo_data
from tests.conftest import run_seed_files


def test_demo_data_loads(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DOCUMENT_ROOT", tmp_path)  # the demo's JD files go here, not in storage/
    run_seed_files("role_access", "user", "authorisation", "job", "application")

    assert load_demo_data.main() == 0

    jobs = db.scalars(select(Job)).all()
    assert len(jobs) == 11  # ten jobs; the backend job has two versions
    for job in jobs:
        if job.status.code == "DRAFT":
            continue  # drafts may still be incomplete
        for rows in (job.selection_criteria, job.resume_criteria):
            if rows:
                assert sum(row.weightage or 0 for row in rows) == 100, job.title
        if job.resume_criteria_group_id is not None:
            assert job.resume_pass_mark is not None, job.title
