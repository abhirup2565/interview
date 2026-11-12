"""Screens applications: the loop that runs in the worker, next to the RabbitMQ consumer.

    application.received ──▶ handle_application_received: a screenings row, PENDING (fast; no AI)
                                    │
    Screener.run_forever, every SCREENER_POLL_SECONDS:
      claim the due PENDING rows (FOR UPDATE SKIP LOCKED + a lease, so two workers never
      take the same one, and a row whose worker died comes back after the lease)
      for each:  Recruitment's screening input (service token)
                 → the CV from the shared folder → text → name and contacts removed
                 → the AI model reads it (one call) → quotes checked → scored (scoring.py)
                 → saved, with screening.completed in the outbox (same transaction)

Why not do it in the message handler? Reading a CV takes seconds and the free tier refuses
calls when they come too fast. Here a refusal just means "try this row again later"
(SCREENING_RETRY_SECONDS: 30 s, 2 min, 10 min, 30 min), without holding a RabbitMQ message or
blocking the queue. After the last wait it's FAILED, with the reason.

Errors that waiting can't fix (the application doesn't exist, a bad API key) fail at once.
"""

import logging
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal

from opentelemetry import propagate, trace
from opentelemetry.trace import Status, StatusCode
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clients.recruitment import RecruitmentClient, RecruitmentError
from app.core import telemetry
from app.core.audit_mixin import utc_now
from app.core.metrics import SCREENING_SUGGESTIONS, SCREENINGS
from app.documents import DocumentNotFound, DocumentStorage
from app.events import EventEnvelope, record_event
from app.models.screening import Screening, ScreeningResult, ScreeningStatus
from app.screening.cv_text import UnreadableCv, extract_text, quote_is_in, redact
from app.screening.events import AGGREGATE_TYPE, ApplicationReceived, ScreeningCompleted, ScreeningEventType
from app.screening.reader import CvReader, CvReaderError
from app.screening.scoring import Criterion, Reading, Scored, score_criterion, suggest, total_score

logger = logging.getLogger(__name__)

ACTOR = "SCREENER"              # created_by / modified_by of what the screener writes
EVENT_ACTOR = "RECRUITMENT"     # created_by of rows made from Recruitment's events
LEASE = timedelta(minutes=10)   # a claimed row comes back after this if its worker died


# ---------- The message handler ----------

def handle_application_received(db: Session, envelope: EventEnvelope) -> None:
    """A new application: queue its screening. Runs in the consumer's transaction."""
    event = ApplicationReceived.model_validate(envelope.payload)
    if db.scalar(select(Screening.id).where(Screening.application_id == event.application_id)) is not None:
        return  # already queued (e.g. the same application announced twice)
    carrier: dict[str, str] = {}
    propagate.inject(carrier)  # the "consume application.received" span: the screening joins its trace
    row = Screening(
        application_id=event.application_id, job_id=event.job_id, job_code=event.job_code,
        status=ScreeningStatus.PENDING, next_attempt_at=utc_now(), traceparent=carrier.get("traceparent"),
    )
    row.set_audit_mixin_on_create(EVENT_ACTOR)
    db.add(row)
    logger.info("Screening queued for application %s (%s)", event.application_id, event.job_code,
                extra={"event": "screening_queued", "application_id": event.application_id, "job_code": event.job_code})


# ---------- The screener ----------

class _Retry(Exception):
    """Try this screening again later (or give up after the last wait)."""


class _Final(Exception):
    """Stop here with this status and reason (no score)."""

    def __init__(self, status: ScreeningStatus, reason: str, outcome: str):
        super().__init__(reason)
        self.status, self.reason, self.outcome = status, reason, outcome


class Screener:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        recruitment: RecruitmentClient,
        documents: DocumentStorage,
        reader: CvReader,
        retry_seconds: tuple[int, ...],
        max_chars: int,
        batch: int = 5,
        clock: Callable[[], datetime] = utc_now,
    ):
        self.session_factory = session_factory
        self.recruitment = recruitment
        self.documents = documents
        self.reader = reader
        self.retry_seconds = retry_seconds
        self.max_chars = max_chars
        self.batch = batch
        self.clock = clock

    # ----- The loop -----

    def run_forever(self, stop: threading.Event, poll_seconds: float) -> None:
        logger.info("Screener started (model %s)", self.reader.model)
        while not stop.is_set():
            try:
                self.run_once()
            except Exception:
                logger.exception("Screener run failed")
            stop.wait(poll_seconds)

    def run_once(self) -> int:
        """Screen the due PENDING rows. Returns how many were looked at."""
        ids = self._claim()
        for screening_id in ids:
            self.screen(screening_id)
        return len(ids)

    def _claim(self) -> list[int]:
        now = self.clock()
        with self.session_factory() as db:
            rows = db.scalars(
                select(Screening)
                .where(Screening.status == ScreeningStatus.PENDING, Screening.next_attempt_at <= now)
                .order_by(Screening.next_attempt_at, Screening.id)
                .limit(self.batch)
                .with_for_update(skip_locked=True)
            ).all()
            for row in rows:
                row.next_attempt_at = now + LEASE
            db.commit()
            return [row.id for row in rows]

    # ----- One screening -----

    def screen(self, screening_id: int) -> None:
        with self.session_factory() as db:
            row = db.get(Screening, screening_id)
            application_id, traceparent = row.application_id, row.traceparent
        parent = propagate.extract({"traceparent": traceparent}) if traceparent else None
        with telemetry.tracer.start_as_current_span(
            "screening.screen", context=parent,
            attributes={"screening.id": screening_id, "application.id": application_id},
        ) as span:
            try:
                criteria, pass_mark, readings, cv_text = self._read(application_id)
                self._done(screening_id, criteria, pass_mark, readings, cv_text)
            except _Final as final:
                self._finish(screening_id, final.status, final.reason, final.outcome)
            except _Retry as retry:
                span.set_status(Status(StatusCode.ERROR, str(retry)[:200]))
                self._retry(screening_id, str(retry))
            except Exception as exc:  # a bug or a database hiccup: retry on the normal schedule, not after the lease
                logger.exception("Screening %s failed unexpectedly", screening_id)
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
                self._retry(screening_id, f"Unexpected error: {type(exc).__name__}")

    def _read(self, application_id: int):
        """Everything up to the model's answer. Raises _Final or _Retry."""
        try:
            data = self.recruitment.screening_input(application_id)
        except RecruitmentError as exc:
            if exc.retryable:
                raise _Retry(str(exc)) from exc
            raise _Final(ScreeningStatus.FAILED, f"Recruitment refused: {exc}", "failed") from exc
        trace.get_current_span().set_attributes({"job.code": data["job"]["job_code"], "screening.criteria": len(data["criteria"])})

        criteria = [Criterion.from_input(item) for item in data["criteria"]]
        if not criteria:
            raise _Final(ScreeningStatus.NO_CRITERIA, "The job has no resume criteria to screen against", "no_criteria")

        try:
            with self.documents.open(data["cv_key"]) as file:
                pdf = file.read()
        except DocumentNotFound as exc:  # perhaps not visible yet on a shared folder
            raise _Retry(f"The CV file {data['cv_key']} isn't there") from exc
        try:
            text = extract_text(pdf, self.max_chars)
        except UnreadableCv as exc:
            raise _Final(ScreeningStatus.UNREADABLE, str(exc), "unreadable") from exc
        candidate = data["candidate"]
        text = redact(text, candidate["first_name"], candidate["last_name"], candidate["email"], candidate["phone"])

        try:
            readings = self.reader.read(text, criteria, data["job"]["title"])
        except CvReaderError as exc:
            if exc.retryable:
                raise _Retry(str(exc)) from exc
            raise _Final(ScreeningStatus.FAILED, f"The AI model refused: {exc}", "failed") from exc
        return criteria, data["job"]["resume_pass_mark"], readings, text

    def _done(self, screening_id, criteria: list[Criterion], pass_mark, readings: dict[int, Reading], cv_text: str):
        scored: list[tuple[Criterion, Scored]] = []
        unverified = 0
        for criterion in criteria:
            reading = readings.get(criterion.resume_criteria_id) or Reading()  # skipped by the model: not found
            if _claims_something(reading) and not quote_is_in(reading.evidence, cv_text):
                unverified += 1  # a quote that isn't in the CV: made up, so it counts as not found
                reading = reading.without_evidence()
            scored.append((criterion, score_criterion(criterion, reading)))
        score = total_score(criteria, [s for _, s in scored])
        suggestion = suggest(score, pass_mark)

        with self.session_factory() as db:
            row = db.get(Screening, screening_id, with_for_update=True)
            row.status, row.score, row.pass_mark, row.suggestion = ScreeningStatus.DONE, score, pass_mark, suggestion
            row.model, row.reason = self.reader.model, None
            # A re-run replaces the old results. Delete them first: in one flush SQLAlchemy would insert
            # the new rows before deleting the old ones, and break the one-row-per-criterion key.
            row.results.clear()
            db.flush()
            row.results.extend(_result_row(criterion, result) for criterion, result in scored)
            self._close(db, row)
        SCREENINGS.labels("done").inc()
        SCREENING_SUGGESTIONS.labels(suggestion.value.lower() if suggestion else "none").inc()
        trace.get_current_span().set_attributes({"screening.score": float(score) if score is not None else -1,
                                                 "screening.unverified_quotes": unverified})
        logger.info(
            "Screened application %s: %s%s", row.application_id, score,
            f" ({suggestion.value} at pass mark {pass_mark})" if suggestion else "",
            extra={"event": "screening_done", "application_id": row.application_id, "job_code": row.job_code,
                   "score": float(score) if score is not None else None,
                   "suggestion": suggestion.value if suggestion else None, "unverified_quotes": unverified},
        )

    def _finish(self, screening_id: int, status: ScreeningStatus, reason: str, outcome: str) -> None:
        with self.session_factory() as db:
            row = db.get(Screening, screening_id, with_for_update=True)
            row.status, row.reason = status, reason[:500]
            row.score = row.suggestion = None
            row.results = []
            self._close(db, row)
        SCREENINGS.labels(outcome).inc()
        logger.info("Screening of application %s: %s (%s)", row.application_id, status.value, reason,
                    extra={"event": "screening_" + outcome, "application_id": row.application_id, "job_code": row.job_code})

    def _close(self, db: Session, row: Screening) -> None:
        """Final: stamp it, and tell Recruitment in the same transaction (the outbox)."""
        row.completed_at = self.clock()
        row.next_attempt_at = None
        row.set_audit_mixin_on_update(ACTOR)
        db.flush()
        record_event(db, ScreeningEventType.SCREENING_COMPLETED, AGGREGATE_TYPE, row.id, ScreeningCompleted(
            screening_id=row.id, application_id=row.application_id, job_code=row.job_code, status=row.status.value,
            score=row.score, pass_mark=row.pass_mark, suggestion=row.suggestion.value if row.suggestion else None,
            reason=row.reason,
        ))
        db.commit()

    def _retry(self, screening_id: int, error: str) -> None:
        with self.session_factory() as db:
            row = db.get(Screening, screening_id, with_for_update=True)
            row.attempts += 1
            row.last_error = error[:1000]
            if row.attempts > len(self.retry_seconds):
                db.rollback()
                self._finish(screening_id, ScreeningStatus.FAILED,
                             f"Gave up after {len(self.retry_seconds) + 1} tries: {error}", "failed")
                return
            wait = self.retry_seconds[row.attempts - 1]
            row.next_attempt_at = self.clock() + timedelta(seconds=wait)
            row.set_audit_mixin_on_update(ACTOR)
            db.commit()
        SCREENINGS.labels("retry").inc()
        logger.warning("Screening of application %s failed (try %d), again in %ss: %s",
                       row.application_id, row.attempts, wait, error,
                       extra={"event": "screening_retry", "application_id": row.application_id})


def _claims_something(reading: Reading) -> bool:
    """Does this answer say the CV shows something (so it needs a real quote)?"""
    return reading.level in ("FULL", "PARTIAL") or reading.value is not None or reading.answer in ("yes", "no")


def _result_row(criterion: Criterion, result: Scored) -> ScreeningResult:
    row = ScreeningResult(
        resume_criteria_id=criterion.resume_criteria_id, category=criterion.category[:100],
        question=criterion.question[:500], type=criterion.type, expected_min=criterion.expected_min,
        expected_max=criterion.expected_max, expected_yes_no=criterion.expected_yes_no,
        expected_answer=criterion.expected_answer, weightage=criterion.weightage,
        outcome=result.outcome, found=(result.found or None) and result.found[:255], evidence=result.evidence,
        note=result.note, points=result.points if result.points is not None else Decimal(0),
    )
    row.set_audit_mixin_on_create(ACTOR)
    return row
