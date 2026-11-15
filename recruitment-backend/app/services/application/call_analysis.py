"""The screening call's analysis, from the Screening service, kept on the application.

Only a summary (status, score, whether the call was complete), to sort and filter by here. What
the candidate said, with quotes, stays in Screening; the transcript in comms_and_voice.

A suggestion for HR, like the CV screening: the application's status doesn't change.
"""

import logging

from sqlalchemy.orm import Session

from app.events import EventEnvelope
from app.models.application import Application
from app.services.application.events import CallAnalysisCompleted

logger = logging.getLogger(__name__)

SCREENING_ACTOR = "SCREENING"


def handle_call_analysis_completed(db: Session, envelope: EventEnvelope) -> None:
    """Runs in the worker, inside the consumer's transaction."""
    result = CallAnalysisCompleted.model_validate(envelope.payload)
    application = db.get(Application, result.application_id, with_for_update=True)
    if application is None:
        logger.warning("Call analysis for unknown application %s; ignored", result.application_id)
        return
    finished_at = envelope.occurred_at.replace(tzinfo=None)
    if application.call_analysed_at is not None and application.call_analysed_at > finished_at:
        return  # an older result arriving late: keep the newer one

    application.call_status = result.status
    application.call_score = result.score
    application.call_complete = result.complete
    application.call_analysed_at = finished_at
    application.set_audit_mixin_on_update(SCREENING_ACTOR)
    logger.info(
        "Application %s call analysed: %s%s", application.id, result.status,
        f" {result.score}" if result.score is not None else "",
        extra={"event": "call_analysis_applied", "application_id": application.id, "job_code": application.job_code,
               "call_status": result.status, "call_complete": result.complete},
    )
