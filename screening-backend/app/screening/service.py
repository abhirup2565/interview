"""Reading screenings for the API, and re-running one."""

import logging

from opentelemetry import propagate
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.audit_mixin import utc_now
from app.core.database import transaction
from app.core.exceptions import ConflictException, NotFoundException
from app.models.screening import Screening, ScreeningStatus, Suggestion

logger = logging.getLogger(__name__)


class ScreeningService:
    def __init__(self, db: Session):
        self.db = db

    def list(
        self,
        application_id: int | None = None,
        job_code: str | None = None,
        status: ScreeningStatus | None = None,
        suggestion: Suggestion | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> tuple[list[Screening], int]:
        query = select(Screening)
        if application_id is not None:
            query = query.where(Screening.application_id == application_id)
        if job_code:
            query = query.where(Screening.job_code == job_code.strip().upper())
        if status is not None:
            query = query.where(Screening.status == status)
        if suggestion is not None:
            query = query.where(Screening.suggestion == suggestion)
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = self.db.scalars(query.order_by(Screening.id.desc()).offset(skip).limit(limit)).all()
        return list(rows), total

    def get(self, screening_id: int) -> Screening:
        row = self.db.scalar(select(Screening).where(Screening.id == screening_id).options(selectinload(Screening.results)))
        if row is None:
            raise NotFoundException(f"Screening {screening_id} not found")
        return row

    def rerun(self, screening_id: int) -> Screening:
        """Screen this CV again, e.g. after FAILED (the quota ran out) or once a scanned CV was
        replaced. The old result stays visible here until the new one is done; Recruitment keeps
        its summary until then too."""
        with transaction(self.db):
            row = self.db.get(Screening, screening_id, with_for_update=True)
            if row is None:
                raise NotFoundException(f"Screening {screening_id} not found")
            if row.status == ScreeningStatus.PENDING:
                raise ConflictException("This screening is already waiting to run")
            carrier: dict[str, str] = {}
            propagate.inject(carrier)  # the re-run joins this request's trace
            row.status, row.attempts, row.next_attempt_at = ScreeningStatus.PENDING, 0, utc_now()
            row.last_error, row.traceparent = None, carrier.get("traceparent") or row.traceparent
            row.set_audit_mixin_on_update()  # the person who asked
        logger.info("Screening %s (application %s) queued again", row.id, row.application_id,
                    extra={"event": "screening_rerun", "application_id": row.application_id})
        return self.get(screening_id)
