"""Jobs: create and edit drafts, upload the JD, submit for approval, publish.

Access (RBAC on JOB):
- READ: list, view, versions, history, download the JD
- CREATE: create a job
- UPDATE: edit a draft, selection and resume criteria, JD upload, submit, withdraw, new version
- PUBLISH: publish, hold, resume, cancel
What a job's status allows is decided by its state (app/services/job/states.py).
"""

from typing import Annotated
from urllib.parse import quote

from fastapi import Depends, File, Path, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import ActionCode, ResourceCode
from app.core.router import StandardAPIRouter
from app.models.job import JobStatusCode
from app.routes.dependencies import require_permission
from app.schemas.job.job import (
    CriteriaReplace,
    JobCreate,
    JobHistoryOut,
    JobOut,
    JobSummaryOut,
    JobUpdate,
    ReasonBody,
    ResumeCriteriaReplace,
    build_history_outs,
)
from app.services.job import JobService

router = StandardAPIRouter(prefix="/jobs", tags=["Jobs"])

IdPath = Annotated[int, Path(gt=0)]


def get_job_service(db: Session = Depends(get_db)) -> JobService:
    return JobService(db)


def allow(action: ActionCode):
    return [Depends(require_permission(action, ResourceCode.JOB))]


# ---------- Reading ----------

@router.get("", response_model=list[JobSummaryOut], message="Jobs fetched successfully", dependencies=allow(ActionCode.READ))
def list_jobs(
    status_filter: JobStatusCode | None = Query(None, alias="status"),
    search: str | None = Query(None, max_length=100),
    all_versions: bool = Query(False, description="Include older versions, not only the newest of each job"),
    service: JobService = Depends(get_job_service),
):
    jobs = service.list_jobs(status=status_filter, search=search, latest_only=not all_versions)
    return [JobSummaryOut.build(job) for job in jobs]


@router.get(
    "/code/{job_code}/versions",
    response_model=list[JobSummaryOut],
    message="Job versions fetched successfully",
    dependencies=allow(ActionCode.READ),
)
def list_versions(job_code: Annotated[str, Path(max_length=30)], service: JobService = Depends(get_job_service)):
    return [JobSummaryOut.build(job) for job in service.get_versions(job_code)]


@router.get("/{job_id}", response_model=JobOut, message="Job fetched successfully", dependencies=allow(ActionCode.READ))
def get_job(job_id: IdPath, service: JobService = Depends(get_job_service)):
    return JobOut.build(service.get_job(job_id))


@router.get(
    "/{job_id}/history",
    response_model=list[JobHistoryOut],
    message="Approval history fetched successfully",
    dependencies=allow(ActionCode.READ),
)
def get_history(job_id: IdPath, service: JobService = Depends(get_job_service)):
    return build_history_outs(service.db, service.get_history(job_id))


# ---------- Creating and editing a draft ----------

@router.post(
    "",
    response_model=JobOut,
    status_code=status.HTTP_201_CREATED,
    message="Job created successfully",
    dependencies=allow(ActionCode.CREATE),
)
def create_job(payload: JobCreate, service: JobService = Depends(get_job_service)):
    return JobOut.build(service.create_job(**payload.model_dump()))


@router.patch("/{job_id}", response_model=JobOut, message="Job updated successfully", dependencies=allow(ActionCode.UPDATE))
def update_job(job_id: IdPath, payload: JobUpdate, service: JobService = Depends(get_job_service)):
    return JobOut.build(service.update_job(job_id, **payload.model_dump(exclude_unset=True)))


@router.put(
    "/{job_id}/selection-criteria",
    response_model=JobOut,
    message="Selection criteria saved",
    dependencies=allow(ActionCode.UPDATE),
)
def set_selection_criteria(job_id: IdPath, payload: CriteriaReplace, service: JobService = Depends(get_job_service)):
    return JobOut.build(service.set_selection_criteria(job_id, [item.to_input() for item in payload.items]))


@router.put(
    "/{job_id}/resume-criteria",
    response_model=JobOut,
    message="Resume criteria saved",
    dependencies=allow(ActionCode.UPDATE),
)
def set_resume_criteria(job_id: IdPath, payload: ResumeCriteriaReplace, service: JobService = Depends(get_job_service)):
    return JobOut.build(service.set_resume_criteria(job_id, [item.to_input() for item in payload.items]))


# ---------- Job description file ----------

@router.post("/{job_id}/jd", response_model=JobOut, message="Job description uploaded", dependencies=allow(ActionCode.UPDATE))
def upload_jd(
    job_id: IdPath,
    file: UploadFile = File(..., description="PDF, DOC or DOCX"),
    service: JobService = Depends(get_job_service),
):
    try:
        job = service.upload_jd(job_id, file.file, file.filename or "", file.content_type)
    finally:
        file.file.close()
    return JobOut.build(job)


@router.get("/{job_id}/jd", dependencies=allow(ActionCode.READ), response_class=StreamingResponse)
def download_jd(job_id: IdPath, service: JobService = Depends(get_job_service)) -> StreamingResponse:
    document = service.download_jd(job_id)

    def chunks():
        with document.stream as stream:
            while chunk := stream.read(64 * 1024):
                yield chunk

    return StreamingResponse(
        chunks(),
        media_type=document.content_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(document.filename)}"},
    )


# ---------- Lifecycle ----------

@router.post("/{job_id}/submit", response_model=JobOut, message="Job sent for approval", dependencies=allow(ActionCode.UPDATE))
def submit(job_id: IdPath, service: JobService = Depends(get_job_service)):
    return JobOut.build(service.submit(job_id))


@router.post(
    "/{job_id}/withdraw",
    response_model=JobOut,
    message="Approval withdrawn; the job is a draft again",
    dependencies=allow(ActionCode.UPDATE),
)
def withdraw(job_id: IdPath, payload: ReasonBody, service: JobService = Depends(get_job_service)):
    return JobOut.build(service.withdraw(job_id, payload.reason))


@router.post(
    "/{job_id}/new-version",
    response_model=JobOut,
    status_code=status.HTTP_201_CREATED,
    message="New version created as a draft",
    dependencies=allow(ActionCode.UPDATE),
)
def create_new_version(job_id: IdPath, service: JobService = Depends(get_job_service)):
    return JobOut.build(service.create_new_version(job_id))


@router.post("/{job_id}/publish", response_model=JobOut, message="Job published", dependencies=allow(ActionCode.PUBLISH))
def publish(job_id: IdPath, service: JobService = Depends(get_job_service)):
    return JobOut.build(service.publish(job_id))


@router.post("/{job_id}/hold", response_model=JobOut, message="Job put on hold", dependencies=allow(ActionCode.PUBLISH))
def hold(job_id: IdPath, payload: ReasonBody, service: JobService = Depends(get_job_service)):
    return JobOut.build(service.hold(job_id, payload.reason))


@router.post("/{job_id}/resume", response_model=JobOut, message="Job published again", dependencies=allow(ActionCode.PUBLISH))
def resume(job_id: IdPath, service: JobService = Depends(get_job_service)):
    return JobOut.build(service.resume(job_id))


@router.post("/{job_id}/cancel", response_model=JobOut, message="Job cancelled", dependencies=allow(ActionCode.PUBLISH))
def cancel(job_id: IdPath, payload: ReasonBody, service: JobService = Depends(get_job_service)):
    return JobOut.build(service.cancel(job_id, payload.reason))
