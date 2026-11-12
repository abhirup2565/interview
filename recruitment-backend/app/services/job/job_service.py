from datetime import datetime
from decimal import Decimal
from typing import Any, BinaryIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit_mixin import utc_now
from app.core.config import settings
from app.core.database import transaction
from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.core.telemetry import traced
from app.models.authorisation import AuthorisationStatus, AuthorisationTemplate
from app.models.job import (
    Job,
    JobAuthorisationHistory,
    JobQuestionAnswer,
    JobResumeCriteria,
    JobSelectionCriteria,
    JobStatus,
    JobStatusCode,
    WorkMode,
)
from app.models.question_bank import SelectionCriteriaType
from app.services.authorisation.authorisation_request_service import AuthorisationRequestService
from app.services.authorisation.authorisation_template_service import AuthorisationTemplateService
from app.services.authorisation.authoriser_group_service import normalize_code
from app.services.documents.document_service import DocumentService, DownloadedDocument
from app.services.job.inputs import CriteriaInput, ResumeCriteriaInput
from app.services.job.job_status_service import JobStatusService
from app.services.job.states import JobContext, record_job_event, state_for
from app.services.question_bank.question_group_service import QuestionGroupService
from app.services.question_bank.selection_criteria_service import SelectionCriteriaService
from app.services.resume_criteria.services import ResumeCriteriaGroupService, ResumeCriteriaService

# Fields update_job may change. The rest (code, version, status, approval links) follow the lifecycle.
EDITABLE_FIELDS = {
    "title",
    "salary_min",
    "salary_max",
    "vacancy",
    "working_days",
    "work_mode",
    "location",
    "question_group_id",
    "resume_criteria_group_id",
    "resume_pass_mark",
    "authorisation_template_code",
}
OPEN_STATUSES = (JobStatusCode.DRAFT.value, JobStatusCode.PENDING_APPROVAL.value)


class JobService:
    """Jobs and their lifecycle. What each status allows lives in the state classes
    (app/services/job/states.py); this service loads, validates, locks and commits."""

    def __init__(self, db: Session, documents: DocumentService | None = None):
        self.db = db
        self._documents = documents
        self.statuses = JobStatusService(db)
        self.requests = AuthorisationRequestService(db)
        self.templates = AuthorisationTemplateService(db)
        self.question_groups = QuestionGroupService(db)
        self.criteria = SelectionCriteriaService(db)
        self.resume_groups = ResumeCriteriaGroupService(db)
        self.resume_criteria = ResumeCriteriaService(db)

    @property
    def documents(self) -> DocumentService:
        if self._documents is None:  # created on first use, so storage settings are only read when needed
            self._documents = DocumentService()
        return self._documents

    # ---------- Reading ----------

    def list_jobs(
        self, status: JobStatusCode | None = None, search: str | None = None, latest_only: bool = True
    ) -> list[Job]:
        """Jobs, newest first. `latest_only` shows only the newest version of each job code."""
        query = select(Job).join(JobStatus, JobStatus.id == Job.job_status_id).order_by(Job.id.desc())
        if latest_only:
            newest = select(Job.job_code, func.max(Job.version).label("version")).group_by(Job.job_code).subquery()
            query = query.join(newest, (newest.c.job_code == Job.job_code) & (newest.c.version == Job.version))
        if status is not None:
            query = query.where(JobStatus.code == JobStatusCode(status).value)
        if search and search.strip():
            term = search.strip()
            query = query.where(Job.title.contains(term) | Job.job_code.contains(term))
        return list(self.db.scalars(query))

    def get_job(self, job_id: int) -> Job:
        job = self.db.get(Job, job_id)
        if job is None:
            raise NotFoundException(f"Job {job_id} not found")
        return job

    def get_versions(self, job_code: str) -> list[Job]:
        jobs = list(self.db.scalars(select(Job).where(Job.job_code == job_code.strip().upper()).order_by(Job.version)))
        if not jobs:
            raise NotFoundException(f"Job {job_code} not found")
        return jobs

    def get_history(self, job_id: int) -> list[JobAuthorisationHistory]:
        return list(self.get_job(job_id).authorisation_history)

    def is_editable(self, job: Job) -> bool:
        return state_for(job).is_editable

    # ---------- Creating and editing (draft only) ----------

    @traced("job.create")
    def create_job(
        self,
        *,
        title: str,
        salary_min: Decimal,
        salary_max: Decimal,
        vacancy: int,
        working_days: int,
        work_mode: WorkMode,
        location: str | None = None,
        question_group_id: int | None = None,
        resume_criteria_group_id: int | None = None,
        resume_pass_mark: int | None = None,
        authorisation_template_code: str | None = None,
    ) -> Job:
        """A new job: version 1, in draft, with the next code of the year (JOB-2026-0001)."""
        template = self._template(authorisation_template_code or settings.JOB_DEFAULT_AUTHORISATION_TEMPLATE)
        if question_group_id is not None:
            self.question_groups.get_group(question_group_id)
        if resume_criteria_group_id is not None:
            self.resume_groups.get_group(resume_criteria_group_id)
        job = Job(
            title=self._title(title),
            salary_min=salary_min,
            salary_max=salary_max,
            vacancy=vacancy,
            working_days=working_days,
            work_mode=WorkMode(work_mode),
            location=self._location(location),
            question_group_id=question_group_id,
            resume_criteria_group_id=resume_criteria_group_id,
            resume_pass_mark=resume_pass_mark,
            authorisation_template_id=template.id,
            version=1,
        )
        self._validate_fields(job)
        draft = self.statuses.get_by_code(JobStatusCode.DRAFT)
        with transaction(self.db):
            job.job_code = self._next_job_code()
            job.job_status_id = draft.id
            job.status = draft
            job.set_audit_mixin_on_create()
            self.db.add(job)
            self.db.flush()
            record_job_event(self.db, job, None)
        return job

    @traced("job.update")
    def update_job(self, job_id: int, **changes: Any) -> Job:
        """Change a draft's fields. Changing a group drops the job's rows that don't belong to the new one
        (answers for the question group, expected answers for the resume criteria group)."""
        unknown = set(changes) - EDITABLE_FIELDS
        if unknown:
            raise BadRequestException(f"These fields can't be changed: {', '.join(sorted(unknown))}")
        with transaction(self.db):
            job, ctx = self._lock(job_id)
            state_for(job).edit(ctx)
            if "authorisation_template_code" in changes:
                template = self._template(changes.pop("authorisation_template_code"))
                job.authorisation_template_id = template.id
                job.authorisation_template = template
            if "title" in changes:
                job.title = self._title(changes.pop("title"))
            if "location" in changes:
                job.location = self._location(changes.pop("location"))
            if "work_mode" in changes:
                job.work_mode = WorkMode(changes.pop("work_mode"))
            if "question_group_id" in changes:
                group_id = changes.pop("question_group_id")
                if group_id != job.question_group_id:
                    allowed = set()
                    if group_id is not None:
                        self.question_groups.get_group(group_id)
                        allowed = self.question_groups.question_ids(group_id)
                    job.question_group_id = group_id
                    job.question_answers = [a for a in job.question_answers if a.question_id in allowed]
            if "resume_criteria_group_id" in changes:
                group_id = changes.pop("resume_criteria_group_id")
                if group_id != job.resume_criteria_group_id:
                    allowed = set()
                    if group_id is not None:
                        self.resume_groups.get_group(group_id)
                        allowed = set(self.resume_groups.criteria_ids(group_id))
                    job.resume_criteria_group_id = group_id
                    job.resume_criteria = [r for r in job.resume_criteria if r.resume_criteria_id in allowed]
            for name, value in changes.items():
                setattr(job, name, value)
            self._validate_fields(job)
            job.set_audit_mixin_on_update()
        self.db.refresh(job)
        return job

    @traced("job.set_selection_criteria")
    def set_selection_criteria(self, job_id: int, items: list[CriteriaInput]) -> Job:
        """Replace the draft's criteria. Fields that don't apply to a criterion's type are cleared."""
        ids = [item.selection_criteria_id for item in items]
        if len(ids) != len(set(ids)):
            raise BadRequestException("A criterion can only be added once")
        rows = []
        for item in items:
            criteria = self.criteria.get_criteria(item.selection_criteria_id)
            row = JobSelectionCriteria(selection_criteria_id=criteria.id, **self._expected_values(criteria, item))
            row.selection_criteria = criteria
            row.set_audit_mixin_on_create()
            rows.append(row)
        self._check_weightage([r.weightage for r in rows], "Criteria weightages", complete=False)
        with transaction(self.db):
            job, ctx = self._lock(job_id)
            state_for(job).edit(ctx)
            self._replace(job.selection_criteria, rows)
            job.set_audit_mixin_on_update()
        self.db.refresh(job)
        return job

    @traced("job.set_resume_criteria")
    def set_resume_criteria(self, job_id: int, items: list[ResumeCriteriaInput]) -> Job:
        """Replace the draft's expected answers for its resume criteria group.
        Each item must be a criterion of the job's group; some may be left for later."""
        ids = [item.resume_criteria_id for item in items]
        if len(ids) != len(set(ids)):
            raise BadRequestException("A resume criterion can only be set once")
        with transaction(self.db):
            job, ctx = self._lock(job_id)
            state_for(job).edit(ctx)
            if items and job.resume_criteria_group_id is None:
                raise BadRequestException("Choose a resume criteria group first")
            group_id = job.resume_criteria_group_id
            allowed = set(self.resume_groups.criteria_ids(group_id)) if group_id else set()
            outside = sorted(set(ids) - allowed)
            if outside:
                raise BadRequestException(f"Resume criteria {', '.join(map(str, outside))} are not in the job's group")
            rows = []
            for item in items:
                criteria = self.resume_criteria.get_criteria(item.resume_criteria_id)
                row = JobResumeCriteria(resume_criteria_id=criteria.id, **self._expected_values(criteria, item))
                row.resume_criteria = criteria
                row.set_audit_mixin_on_create()
                rows.append(row)
            self._check_weightage([r.weightage for r in rows], "Resume criteria weightages", complete=False)
            self._replace(job.resume_criteria, rows)
            job.set_audit_mixin_on_update()
        self.db.refresh(job)
        return job

    # ---------- Job description file ----------

    @traced("job.upload_jd")
    def upload_jd(self, job_id: int, stream: BinaryIO, filename: str, content_type: str | None = None) -> Job:
        """Save the JD under JD/<job_code>/ and remember its key. Draft only."""
        job = self.get_job(job_id)
        state_for(job).edit(self._context(job))  # quick check before storing the file
        stored = self.documents.upload_jd(job.job_code, job.version, stream, filename, content_type)
        old_key = job.jd_path
        try:
            with transaction(self.db):
                job, ctx = self._lock(job_id)
                state_for(job).edit(ctx)
                job.jd_path = stored.key
                job.set_audit_mixin_on_update()
        except Exception:
            if stored.key != old_key and not self._key_in_use(stored.key):
                self.documents.delete(stored.key)
            raise
        # The previous file goes unless an earlier version still points to it.
        if old_key and old_key != stored.key and not self._key_in_use(old_key):
            self.documents.delete(old_key)
        return job

    def download_jd(self, job_id: int) -> DownloadedDocument:
        job = self.get_job(job_id)
        if not job.jd_path:
            raise NotFoundException(f"Job {job.job_code} v{job.version} has no job description")
        return self.documents.download(job.jd_path)

    # ---------- Lifecycle (delegated to the job's state) ----------

    @traced("job.submit")
    def submit(self, job_id: int) -> Job:
        """Send a complete draft for approval with its template."""
        with transaction(self.db):
            job, ctx = self._lock(job_id)
            state = state_for(job)
            if state.is_editable:  # other states refuse in submit() with a clear message
                self._check_complete(job)
            state.submit(ctx)
        return self._reload(job)

    @traced("job.withdraw")
    def withdraw(self, job_id: int, reason: str | None = None) -> Job:
        """Cancel the pending approval and return the job to draft."""
        return self._act(job_id, lambda state, ctx: state.withdraw(ctx, self._reason(reason)))

    @traced("job.publish")
    def publish(self, job_id: int) -> Job:
        return self._act(job_id, lambda state, ctx: state.publish(ctx))

    @traced("job.hold")
    def hold(self, job_id: int, reason: str | None = None) -> Job:
        return self._act(job_id, lambda state, ctx: state.hold(ctx, self._reason(reason)))

    @traced("job.resume")
    def resume(self, job_id: int) -> Job:
        return self._act(job_id, lambda state, ctx: state.resume(ctx))

    @traced("job.cancel")
    def cancel(self, job_id: int, reason: str | None = None) -> Job:
        return self._act(job_id, lambda state, ctx: state.cancel(ctx, self._reason(reason)))

    @traced("job.create_new_version")
    def create_new_version(self, job_id: int) -> Job:
        """Copy an approved, published or on-hold job into the next version, as a draft."""
        with transaction(self.db):
            job, ctx = self._lock(job_id)
            new_job = state_for(job).create_new_version(ctx)
        return self._reload(new_job)

    @traced("job.apply_request_outcome")
    def apply_request_outcome(
        self,
        job_id: int,
        request_id: int,
        outcome: AuthorisationStatus,
        comment: str | None = None,
        completed_at: datetime | None = None,
    ) -> bool:
        """Called by JobApprovalObserver when a job's approval request finishes.
        Returns False (and changes nothing) when the event is stale or already applied."""
        with transaction(self.db):
            job = self._lock_or_none(job_id)
            if job is None or job.authorisation_request_id != request_id:
                return False
            ctx = self._context(job)
            history = ctx.current_history()
            if history is not None and history.outcome != AuthorisationStatus.PENDING:
                return False
            state = state_for(job)
            if state.code != JobStatusCode.PENDING_APPROVAL:
                return False
            if outcome == AuthorisationStatus.APPROVED:
                state.on_request_approved(ctx, completed_at)
            else:
                state.on_request_rejected(ctx, outcome, comment, completed_at)
        return True

    # ---------- Helpers ----------

    def _act(self, job_id: int, action) -> Job:
        with transaction(self.db):
            job, ctx = self._lock(job_id)
            action(state_for(job), ctx)
        return self._reload(job)

    def _context(self, job: Job) -> JobContext:
        return JobContext(
            db=self.db,
            job=job,
            requests=self.requests,
            statuses=self.statuses,
            copy_to_new_version=self._copy_to_new_version,
        )

    def _replace(self, collection: list, rows: list) -> None:
        """Swap a child list. The old rows are deleted first, so re-adding the same
        criterion or question doesn't trip the unique constraint."""
        collection.clear()
        self.db.flush()
        collection.extend(rows)

    def _lock_or_none(self, job_id: int) -> Job | None:
        return self.db.scalar(
            select(Job).where(Job.id == job_id).with_for_update().execution_options(populate_existing=True)
        )

    def _lock(self, job_id: int) -> tuple[Job, JobContext]:
        """Lock the job row and reload it, so two actions on one job run one at a time."""
        job = self._lock_or_none(job_id)
        if job is None:
            raise NotFoundException(f"Job {job_id} not found")
        self.db.refresh(job, attribute_names=["status", "selection_criteria", "resume_criteria", "question_answers"])
        return job, self._context(job)

    def _reload(self, job: Job) -> Job:
        self.db.refresh(job)
        return job

    def _next_job_code(self) -> str:
        """JOB-<year>-<0001>. Locks the year's last code so two creates can't pick the same one."""
        prefix = f"JOB-{utc_now().year}-"
        last = self.db.scalar(
            select(Job.job_code)
            .where(Job.job_code.like(f"{prefix}%"))
            .order_by(Job.job_code.desc())
            .limit(1)
            .with_for_update()
        )
        number = int(last.removeprefix(prefix)) + 1 if last else 1
        return f"{prefix}{number:04d}"

    def _copy_to_new_version(self, source: Job) -> Job:
        open_version = self.db.scalar(
            select(Job.version)
            .join(JobStatus, JobStatus.id == Job.job_status_id)
            .where(Job.job_code == source.job_code, JobStatus.code.in_(OPEN_STATUSES))
            .with_for_update()
        )
        if open_version is not None:
            raise ConflictException(f"{source.job_code} already has an open version (v{open_version})")
        latest = self.db.scalar(select(func.max(Job.version)).where(Job.job_code == source.job_code))
        draft = self.statuses.get_by_code(JobStatusCode.DRAFT)
        job = Job(
            job_code=source.job_code,
            version=latest + 1,
            title=source.title,
            jd_path=source.jd_path,  # reused until a new file is uploaded
            salary_min=source.salary_min,
            salary_max=source.salary_max,
            job_status_id=draft.id,
            vacancy=source.vacancy,
            question_group_id=source.question_group_id,
            resume_criteria_group_id=source.resume_criteria_group_id,
            resume_pass_mark=source.resume_pass_mark,
            working_days=source.working_days,
            work_mode=source.work_mode,
            location=source.location,
            authorisation_template_id=source.authorisation_template_id,
        )
        job.status = draft
        job.set_audit_mixin_on_create()
        for item in source.selection_criteria:
            copy = JobSelectionCriteria(
                selection_criteria_id=item.selection_criteria_id,
                expected_min=item.expected_min,
                expected_max=item.expected_max,
                expected_yes_no=item.expected_yes_no,
                expected_answer=item.expected_answer,
                weightage=item.weightage,
            )
            copy.set_audit_mixin_on_create()
            job.selection_criteria.append(copy)
        for item in source.resume_criteria:
            copy = JobResumeCriteria(
                resume_criteria_id=item.resume_criteria_id,
                expected_min=item.expected_min,
                expected_max=item.expected_max,
                expected_yes_no=item.expected_yes_no,
                expected_answer=item.expected_answer,
                weightage=item.weightage,
            )
            copy.set_audit_mixin_on_create()
            job.resume_criteria.append(copy)
        for item in source.question_answers:
            copy = JobQuestionAnswer(question_id=item.question_id, answer=item.answer)
            copy.set_audit_mixin_on_create()
            job.question_answers.append(copy)
        self.db.add(job)
        self.db.flush()
        record_job_event(self.db, job, None, f"New version of v{source.version}")
        return job

    @staticmethod
    def _needs_weightage(type_: SelectionCriteriaType, expected_yes_no: bool | None) -> bool:
        """Every criterion that scores points has a weightage: WEIGHTED, RANGE and a YES_NO
        expecting yes. A YES_NO expecting no means "not required": it scores nothing."""
        return not (type_ == SelectionCriteriaType.YES_NO and expected_yes_no is False)

    @classmethod
    def _expected_values(cls, criteria, item) -> dict:
        """The expected-answer fields an item sets for its criterion's type (the rest stay empty).
        Works for selection and resume criteria alike."""
        label = f"Criterion {criteria.id} ({criteria.question})"
        if criteria.type == SelectionCriteriaType.RANGE:
            if item.expected_min is None or item.expected_max is None:
                raise BadRequestException(f"{label} needs an expected min and max")
            if item.expected_min > item.expected_max:
                raise BadRequestException(f"{label}: the min can't be more than the max")
            values = {"expected_min": item.expected_min, "expected_max": item.expected_max}
        elif criteria.type == SelectionCriteriaType.YES_NO:
            if item.expected_yes_no is None:
                raise BadRequestException(f"{label} needs an expected yes or no")
            values = {"expected_yes_no": item.expected_yes_no}
        else:
            values = {"expected_answer": (item.expected_answer or "").strip() or None}

        if not cls._needs_weightage(criteria.type, item.expected_yes_no):
            if item.weightage is not None:
                raise BadRequestException(f"{label}: an expected 'no' means not required, so it takes no weightage")
        elif item.weightage is None or not 1 <= item.weightage <= 100:
            raise BadRequestException(f"{label} needs a weightage from 1 to 100")
        else:
            values["weightage"] = item.weightage
        return values

    @staticmethod
    def _check_weightage(weights: list[int | None], label: str, complete: bool = True) -> None:
        """While editing, weightages may add up to less than 100 (criteria are set one at a time)
        but never more. To send the job for approval they must add up to exactly 100."""
        given = [weight for weight in weights if weight is not None]
        total = sum(given)
        if total > 100:
            raise BadRequestException(f"{label} can't add up to more than 100 (now {total})")
        if complete and given and total != 100:
            raise BadRequestException(f"{label} must add up to 100 (now {total})")

    @classmethod
    def _check_weights_given(cls, rows: list[tuple[SelectionCriteriaType, bool | None, int | None, str]]) -> None:
        """Rows saved before RANGE and YES_NO took a weightage (a draft from then) need one now."""
        missing = [question for type_, yes_no, weight, question in rows
                   if weight is None and cls._needs_weightage(type_, yes_no)]
        if missing:
            raise BadRequestException(
                "Give these criteria a weightage (range and yes criteria score points too now): " + ", ".join(missing)
            )

    def _check_complete(self, job: Job) -> None:
        """What a job needs before it can be sent for approval. (Questions are only attached;
        their answers come from elsewhere.)"""
        self._check_weights_given(
            [(row.selection_criteria.type, row.expected_yes_no, row.weightage, row.selection_criteria.question)
             for row in job.selection_criteria]
        )
        self._check_weightage([row.weightage for row in job.selection_criteria], "Criteria weightages")
        if job.resume_criteria_group_id is not None:
            needed = self.resume_groups.criteria_ids(job.resume_criteria_group_id)
            have = {row.resume_criteria_id for row in job.resume_criteria}
            missing = [criteria_id for criteria_id in needed if criteria_id not in have]
            if missing:
                raise BadRequestException(
                    f"Set the expected answer of every resume criterion first (missing: {', '.join(map(str, missing))})"
                )
            self._check_weights_given(
                [(row.resume_criteria.type, row.expected_yes_no, row.weightage, row.resume_criteria.question)
                 for row in job.resume_criteria]
            )
            self._check_weightage([row.weightage for row in job.resume_criteria], "Resume criteria weightages")
            if job.resume_pass_mark is None:
                raise BadRequestException("Set the resume pass mark (1 to 100) first")

    @staticmethod
    def _validate_fields(job: Job) -> None:
        """Friendly messages for the rules the database also enforces."""
        if job.salary_min is None or job.salary_max is None or job.salary_min < 0:
            raise BadRequestException("Give a salary range starting at 0 or more")
        if job.salary_min > job.salary_max:
            raise BadRequestException("The minimum salary can't be more than the maximum")
        if job.vacancy is None or job.vacancy < 1:
            raise BadRequestException("Vacancy must be at least 1")
        if job.working_days is None or not 1 <= job.working_days <= 7:
            raise BadRequestException("Working days must be from 1 to 7 per week")
        if job.work_mode != WorkMode.REMOTE and not job.location:
            raise BadRequestException("Give a location for an on-site or hybrid job")
        if job.resume_pass_mark is not None and not 1 <= job.resume_pass_mark <= 100:
            raise BadRequestException("The resume pass mark must be from 1 to 100")

    def _template(self, code: str) -> AuthorisationTemplate:
        template = self.templates.get_by_code(code)
        if template is None:
            raise NotFoundException(f"Authorisation template {normalize_code(code)} not found")
        return template

    def _key_in_use(self, key: str) -> bool:
        return self.db.scalar(select(func.count()).select_from(Job).where(Job.jd_path == key)) > 0

    @staticmethod
    def _title(title: str) -> str:
        title = (title or "").strip()
        if not title:
            raise BadRequestException("Give the job a title")
        return title

    @staticmethod
    def _location(location: str | None) -> str | None:
        return location.strip() if location and location.strip() else None

    @staticmethod
    def _reason(reason: str | None) -> str | None:
        return reason.strip() if reason and reason.strip() else None
