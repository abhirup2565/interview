"""Analyses screening calls: the loop that runs in the worker, next to the CV screener.

    call.completed ──▶ handle_call_completed: a call_analyses row, PENDING (fast; no AI)
                               │
    CallAnalyser.run_forever, every CALL_ANALYSER_POLL_SECONDS:
      claim the due PENDING rows (FOR UPDATE SKIP LOCKED + a lease, as the screener does)
      for each:  the transcript (comms_and_voice, service token) and the call input (Recruitment)
                 → the candidate's name and contacts removed → the AI model reads it (one call)
                 → quotes checked against the candidate's own lines → scored (scoring.py)
                 → saved, with call_analysis.completed in the outbox (same transaction)

Retries as for CVs: SCREENING_RETRY_SECONDS, then FAILED with the reason. No suggestion: a job
has a pass mark for CVs, not for calls. The score is one more input for HR; a person decides.

The score is out of the criteria the call covered. Criteria the interview skipped as the team's
own assessment (interview scores, rounds) are kept, marked as such, with no outcome or points.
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

from app.call_analysis.events import AGGREGATE_TYPE, CallAnalysisCompleted, CallCompleted, CallEventType
from app.call_analysis.reader import CANDIDATE, INTERVIEWER, Question, QuestionAnswer, TranscriptReader
from app.clients.recruitment import RecruitmentClient, RecruitmentError
from app.core import telemetry
from app.core.audit_mixin import utc_now
from app.core.metrics import CALL_ANALYSES
from app.events import EventEnvelope, record_event
from app.models.call_analysis import AnswerKind, CallAnalysis, CallAnalysisStatus, CallAnswer
from app.models.screening import CriterionType
from app.screening.cv_text import _comparable, quote_is_in, redact
from app.screening.reader import CvReaderError
from app.screening.scoring import Criterion, Reading, Scored, score_criterion, total_score

logger = logging.getLogger(__name__)

ACTOR = "CALL_ANALYSER"
EVENT_ACTOR = "COMMS_AND_VOICE"
LEASE = timedelta(minutes=10)


# ---------- The message handler ----------

def handle_call_completed(db: Session, envelope: EventEnvelope) -> None:
    """An invitation's calls are over: queue the analysis. Runs in the consumer's transaction."""
    event = CallCompleted.model_validate(envelope.payload)
    if db.scalar(select(CallAnalysis.id).where(CallAnalysis.invitation_id == event.invitation_id)) is not None:
        return  # already queued
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    row = CallAnalysis(
        invitation_id=event.invitation_id, application_id=event.application_id, job_code=event.job_code,
        call_ids=",".join(str(i) for i in event.call_ids)[:255], complete=event.complete,
        end_reason=event.end_reason[:20], status=CallAnalysisStatus.PENDING, next_attempt_at=utc_now(),
        traceparent=carrier.get("traceparent"),
    )
    row.set_audit_mixin_on_create(EVENT_ACTOR)
    db.add(row)
    logger.info("Call analysis queued for application %s (invitation %s)", event.application_id, event.invitation_id,
                extra={"event": "call_analysis_queued", "application_id": event.application_id,
                       "invitation_id": event.invitation_id})


# ---------- The transcript ----------

def skipped_criteria(transcript: dict, criteria: list[Criterion], question_count: int) -> set[int]:
    """The selection_criteria_ids the interview skipped (the team assesses them itself).

    comms_and_voice numbers its checklist 1… for the job's questions, then its selection criteria,
    both in the order of Recruitment's call input: the same input this analysis reads, so number
    question_count + k is criteria[k - 1]. A number outside that range is ignored."""
    skipped = set()
    for item in transcript.get("checklist") or []:
        index = item["number"] - question_count - 1
        if item.get("status") == "SKIPPED" and 0 <= index < len(criteria):
            skipped.add(criteria[index].resume_criteria_id)
    return skipped


def transcript_lines(transcript: dict) -> list[tuple[str, str]]:
    """(speaker, text) of every turn of every call, oldest first. BOT is the interviewer."""
    return [(CANDIDATE if turn["speaker"] == "CANDIDATE" else INTERVIEWER, turn["text"])
            for call in transcript["calls"] for turn in call["turns"]]


def candidate_said(quote: str | None, candidate_lines: list[str]) -> bool:
    """Are these the candidate's own words? In one of their lines, or a whole short line ("No.")."""
    if not quote:
        return False
    if quote_is_in(quote, "\n".join(candidate_lines)):
        return True
    wanted = _comparable(quote).strip(" .…\"'!?")
    return bool(wanted) and any(_comparable(line).strip(" .…\"'!?") == wanted for line in candidate_lines)


# ---------- The analyser ----------

class _Retry(Exception):
    pass


class _Final(Exception):
    def __init__(self, status: CallAnalysisStatus, reason: str, outcome: str):
        super().__init__(reason)
        self.status, self.reason, self.outcome = status, reason, outcome


class CallAnalyser:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        recruitment: RecruitmentClient,
        comms: RecruitmentClient,  # a CommsClient (same interface)
        reader: TranscriptReader,
        retry_seconds: tuple[int, ...],
        max_chars: int,
        batch: int = 5,
        clock: Callable[[], datetime] = utc_now,
    ):
        self.session_factory, self.recruitment, self.comms, self.reader = session_factory, recruitment, comms, reader
        self.retry_seconds, self.max_chars, self.batch, self.clock = retry_seconds, max_chars, batch, clock

    def run_forever(self, stop: threading.Event, poll_seconds: float) -> None:
        logger.info("Call analyser started (model %s)", self.reader.model)
        while not stop.is_set():
            try:
                self.run_once()
            except Exception:
                logger.exception("Call analyser run failed")
            stop.wait(poll_seconds)

    def run_once(self) -> int:
        ids = self._claim()
        for analysis_id in ids:
            self.analyse(analysis_id)
        return len(ids)

    def _claim(self) -> list[int]:
        now = self.clock()
        with self.session_factory() as db:
            rows = db.scalars(
                select(CallAnalysis)
                .where(CallAnalysis.status == CallAnalysisStatus.PENDING, CallAnalysis.next_attempt_at <= now)
                .order_by(CallAnalysis.next_attempt_at, CallAnalysis.id)
                .limit(self.batch)
                .with_for_update(skip_locked=True)
            ).all()
            for row in rows:
                row.next_attempt_at = now + LEASE
            db.commit()
            return [row.id for row in rows]

    def analyse(self, analysis_id: int) -> None:
        with self.session_factory() as db:
            row = db.get(CallAnalysis, analysis_id)
            invitation_id, application_id, traceparent = row.invitation_id, row.application_id, row.traceparent
        parent = propagate.extract({"traceparent": traceparent}) if traceparent else None
        with telemetry.tracer.start_as_current_span(
            "call_analysis.analyse", context=parent,
            attributes={"call_analysis.id": analysis_id, "application.id": application_id, "invitation.id": invitation_id},
        ) as span:
            try:
                self._done(analysis_id, *self._read(invitation_id, application_id))
            except _Final as final:
                self._finish(analysis_id, final.status, final.reason, final.outcome)
            except _Retry as retry:
                span.set_status(Status(StatusCode.ERROR, str(retry)[:200]))
                self._retry(analysis_id, str(retry))
            except Exception as exc:
                logger.exception("Call analysis %s failed unexpectedly", analysis_id)
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
                self._retry(analysis_id, f"Unexpected error: {type(exc).__name__}")

    @staticmethod
    def _fetch(fetch, what: str):
        try:
            return fetch()
        except RecruitmentError as exc:
            if exc.retryable:
                raise _Retry(str(exc)) from exc
            raise _Final(CallAnalysisStatus.FAILED, f"{what} refused: {exc}", "failed") from exc

    def _read(self, invitation_id: int, application_id: int):
        transcript = self._fetch(lambda: self.comms.transcript(invitation_id), "comms_and_voice")
        data = self._fetch(lambda: self.recruitment.call_input(application_id), "Recruitment")
        trace.get_current_span().set_attribute("job.code", data["job"]["job_code"])

        criteria = [Criterion(resume_criteria_id=item["selection_criteria_id"], category="", question=item["question"],
                              type=CriterionType(item["type"]), expected_min=_dec(item.get("expected_min")),
                              expected_max=_dec(item.get("expected_max")), expected_yes_no=item.get("expected_yes_no"),
                              expected_answer=item.get("expected_answer"), weightage=item.get("weightage"))
                    for item in data["selection_criteria"]]
        questions = [Question(item["question_id"], item["question"]) for item in data["questions"]]
        if not criteria and not questions:
            raise _Final(CallAnalysisStatus.NO_CRITERIA, "The job has no selection criteria or questions", "no_criteria")
        skipped = skipped_criteria(transcript, criteria, len(questions))
        covered = [c for c in criteria if c.resume_criteria_id not in skipped]

        candidate = data["candidate"]
        lines = [(speaker, redact(text, candidate["first_name"], candidate["last_name"], candidate["email"], candidate["phone"]))
                 for speaker, text in transcript_lines(transcript)]
        candidate_lines = [text for speaker, text in lines if speaker == CANDIDATE]
        if not any(text.strip() for text in candidate_lines):
            raise _Final(CallAnalysisStatus.NO_TRANSCRIPT, "The candidate didn't say anything in the call", "no_transcript")
        text = "\n".join(f"{speaker}: {line}" for speaker, line in lines)[-self.max_chars:]
        trace.get_current_span().set_attributes({"call_analysis.turns": len(lines), "call_analysis.criteria": len(criteria)})

        try:
            # Skipped criteria aren't read: the call never asked them.
            reading = self.reader.read(text, covered, questions, data["job"]["title"])
        except CvReaderError as exc:
            if exc.retryable:
                raise _Retry(str(exc)) from exc
            raise _Final(CallAnalysisStatus.FAILED, f"The AI model refused: {exc}", "failed") from exc
        return criteria, skipped, questions, reading, candidate_lines

    def _done(self, analysis_id, criteria, skipped, questions, reading, candidate_lines) -> None:
        unverified = 0
        scored: list[tuple[Criterion, Scored | None]] = []  # None: assessed by the team, not scored here
        for criterion in criteria:
            if criterion.resume_criteria_id in skipped:
                scored.append((criterion, None))
                continue
            r = reading.criteria.get(criterion.resume_criteria_id) or Reading()
            if _claims_something(r) and not candidate_said(r.evidence, candidate_lines):
                unverified += 1  # not the candidate's words (made up, or the interviewer's): not found
                r = r.without_evidence()
            scored.append((criterion, score_criterion(criterion, r)))
        answers: list[tuple[Question, QuestionAnswer]] = []
        for question in questions:
            a = reading.questions.get(question.question_id) or QuestionAnswer()
            if a.answer and not candidate_said(a.evidence, candidate_lines):
                unverified += 1
                a = QuestionAnswer()
            answers.append((question, a))
        # Out of the criteria the call covered: the ones it skipped (e.g. interview rounds) are for
        # the team, and would otherwise cap a perfect call far below 100.
        covered = [(c, s) for c, s in scored if s is not None]
        score = total_score([c for c, _ in covered], [s for _, s in covered])

        with self.session_factory() as db:
            row = db.get(CallAnalysis, analysis_id, with_for_update=True)
            row.status, row.score, row.model, row.reason = CallAnalysisStatus.DONE, score, self.reader.model, None
            row.answers.clear()
            db.flush()
            row.answers.extend(_criterion_row(c, s) for c, s in scored)
            row.answers.extend(_question_row(q, a) for q, a in answers)
            self._close(db, row)
        CALL_ANALYSES.labels("done").inc()
        trace.get_current_span().set_attributes({"call_analysis.score": float(score) if score is not None else -1,
                                                 "call_analysis.unverified_quotes": unverified})
        logger.info("Analysed the call of application %s: %s", row.application_id, score,
                    extra={"event": "call_analysis_done", "application_id": row.application_id, "job_code": row.job_code,
                           "score": float(score) if score is not None else None, "complete": row.complete,
                           "unverified_quotes": unverified})

    def _finish(self, analysis_id: int, status: CallAnalysisStatus, reason: str, outcome: str) -> None:
        with self.session_factory() as db:
            row = db.get(CallAnalysis, analysis_id, with_for_update=True)
            row.status, row.reason, row.score = status, reason[:500], None
            row.answers = []
            self._close(db, row)
        CALL_ANALYSES.labels(outcome).inc()
        logger.info("Call analysis of application %s: %s (%s)", row.application_id, status.value, reason,
                    extra={"event": "call_analysis_" + outcome, "application_id": row.application_id})

    def _close(self, db: Session, row: CallAnalysis) -> None:
        row.completed_at, row.next_attempt_at = self.clock(), None
        row.set_audit_mixin_on_update(ACTOR)
        db.flush()
        record_event(db, CallEventType.CALL_ANALYSIS_COMPLETED, AGGREGATE_TYPE, row.id, CallAnalysisCompleted(
            analysis_id=row.id, invitation_id=row.invitation_id, application_id=row.application_id,
            job_code=row.job_code, status=row.status.value, score=row.score, complete=row.complete, reason=row.reason,
        ))
        db.commit()

    def _retry(self, analysis_id: int, error: str) -> None:
        with self.session_factory() as db:
            row = db.get(CallAnalysis, analysis_id, with_for_update=True)
            row.attempts += 1
            row.last_error = error[:1000]
            if row.attempts > len(self.retry_seconds):
                db.rollback()
                self._finish(analysis_id, CallAnalysisStatus.FAILED,
                             f"Gave up after {len(self.retry_seconds) + 1} tries: {error}", "failed")
                return
            wait = self.retry_seconds[row.attempts - 1]
            row.next_attempt_at = self.clock() + timedelta(seconds=wait)
            row.set_audit_mixin_on_update(ACTOR)
            db.commit()
        CALL_ANALYSES.labels("retry").inc()
        logger.warning("Call analysis of application %s failed (try %d), again in %ss: %s",
                       row.application_id, row.attempts, wait, error,
                       extra={"event": "call_analysis_retry", "application_id": row.application_id})


def _dec(value) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _claims_something(reading: Reading) -> bool:
    return reading.level in ("FULL", "PARTIAL") or reading.value is not None or reading.answer in ("yes", "no")


TEAM_ASSESSED = "Assessed by the team: not asked in the call"


def _criterion_row(criterion: Criterion, result: Scored | None) -> CallAnswer:
    """`result` None: a criterion the call skipped (the team assesses it): no outcome, no points."""
    row = CallAnswer(
        kind=AnswerKind.CRITERION, item_id=criterion.resume_criteria_id, question=criterion.question[:500],
        type=criterion.type, expected_min=criterion.expected_min, expected_max=criterion.expected_max,
        expected_yes_no=criterion.expected_yes_no, expected_answer=criterion.expected_answer,
        weightage=criterion.weightage,
        outcome=result.outcome if result else None, points=result.points if result else None,
        note=result.note if result else TEAM_ASSESSED,
        answer=(result.found or None) and result.found[:255] if result else None,
        evidence=result.evidence if result else None,
    )
    row.set_audit_mixin_on_create(ACTOR)
    return row


def _question_row(question: Question, answer: QuestionAnswer) -> CallAnswer:
    row = CallAnswer(kind=AnswerKind.QUESTION, item_id=question.question_id, question=question.question[:500],
                     answer=answer.answer, evidence=answer.evidence)
    row.set_audit_mixin_on_create(ACTOR)
    return row
