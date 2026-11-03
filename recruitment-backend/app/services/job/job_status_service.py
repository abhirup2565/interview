from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.job import JobStatus, JobStatusCode


class JobStatusService:
    """Reads the seeded job_statuses lookup."""

    def __init__(self, db: Session):
        self.db = db
        self._cache: dict[str, JobStatus] = {}

    def list_statuses(self) -> list[JobStatus]:
        return list(self.db.scalars(select(JobStatus).order_by(JobStatus.id)))

    def get_by_code(self, code: JobStatusCode | str) -> JobStatus:
        code = JobStatusCode(code).value
        status = self._cache.get(code)
        if status is None:
            status = self.db.scalar(select(JobStatus).where(JobStatus.code == code))
            if status is None:
                raise AppException(
                    f"Job status {code} is missing; run seed/job/01_job_statuses.sql", status_code=500
                )
            self._cache[code] = status
        return status
