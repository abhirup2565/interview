"""Reading call analyses for the API, and re-running one."""

import logging

from opentelemetry import propagate
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.audit_mixin import utc_now
from app.core.database import transaction
from app.core.exceptions import ConflictException, NotFoundException
from app.models.call_analysis import CallAnalysis, CallAnalysisStatus

logger = logging.getLogger(__name__)


class CallAnalysisService:
    def __init__(self, db: Session):
        self.db = db

    def list(self, application_id: int | None = None, status: CallAnalysisStatus | None = None,
             skip: int = 0, limit: int = 25) -> tuple[list[CallAnalysis], int]:
        query = select(CallAnalysis)
        if application_id is not None:
            query = query.where(CallAnalysis.application_id == application_id)
        if status is not None:
            query = query.where(CallAnalysis.status == status)
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = self.db.scalars(query.order_by(CallAnalysis.id.desc()).offset(skip).limit(limit)).all()
        return list(rows), total

    def get(self, analysis_id: int) -> CallAnalysis:
        row = self.db.scalar(select(CallAnalysis).where(CallAnalysis.id == analysis_id)
                             .options(selectinload(CallAnalysis.answers)))
        if row is None:
            raise NotFoundException(f"Call analysis {analysis_id} not found")
        return row

    def rerun(self, analysis_id: int) -> CallAnalysis:
        """Analyse the call again (e.g. after FAILED when the quota ran out)."""
        with transaction(self.db):
            row = self.db.get(CallAnalysis, analysis_id, with_for_update=True)
            if row is None:
                raise NotFoundException(f"Call analysis {analysis_id} not found")
            if row.status == CallAnalysisStatus.PENDING:
                raise ConflictException("This call analysis is already waiting to run")
            carrier: dict[str, str] = {}
            propagate.inject(carrier)
            row.status, row.attempts, row.next_attempt_at = CallAnalysisStatus.PENDING, 0, utc_now()
            row.last_error, row.traceparent = None, carrier.get("traceparent") or row.traceparent
            row.set_audit_mixin_on_update()
        logger.info("Call analysis %s (application %s) queued again", row.id, row.application_id,
                    extra={"event": "call_analysis_rerun", "application_id": row.application_id})
        return self.get(analysis_id)
