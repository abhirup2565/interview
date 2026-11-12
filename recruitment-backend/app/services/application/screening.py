"""The CV screening's outcome, from the Screening service, kept on the application.

Only a summary (status, score, pass mark, suggestion): enough to sort and filter applications
here. Why each criterion scored what it did stays in Screening, behind its own API.

It's a suggestion for HR: the application's status doesn't change.
"""

import logging

from sqlalchemy.orm import Session

from app.events import EventEnvelope
from app.models.application import Application
from app.services.application.events import ScreeningCompleted

logger = logging.getLogger(__name__)

SCREENING_ACTOR = "SCREENING"  # modified_by when Screening's outcome is applied


def handle_screening_completed(db: Session, envelope: EventEnvelope) -> None:
    """Runs in the worker, inside the consumer's transaction."""
    result = ScreeningCompleted.model_validate(envelope.payload)
    application = db.get(Application, result.application_id, with_for_update=True)
    if application is None:
        logger.warning("Screening result for unknown application %s; ignored", result.application_id)
        return
    finished_at = envelope.occurred_at.replace(tzinfo=None)  # UTC, like the other DATETIME columns
    if application.screened_at is not None and application.screened_at > finished_at:
        return  # an older result arriving late (e.g. after a re-run): keep the newer one

    application.screening_status = result.status
    application.screening_score = result.score
    application.screening_pass_mark = result.pass_mark
    application.screening_suggestion = result.suggestion
    application.screened_at = finished_at
    application.set_audit_mixin_on_update(SCREENING_ACTOR)
    logger.info(
        "Application %s screened: %s%s", application.id, result.status,
        f" {result.score} ({result.suggestion})" if result.score is not None else "",
        extra={"event": "screening_result_applied", "application_id": application.id, "job_code": application.job_code,
               "screening_status": result.status, "suggestion": result.suggestion},
    )
