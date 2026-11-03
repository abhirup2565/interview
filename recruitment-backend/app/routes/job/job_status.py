from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rbac import ActionCode, ResourceCode
from app.core.router import StandardAPIRouter
from app.routes.dependencies import require_permission
from app.schemas.job.job import JobStatusOut
from app.services.job import JobStatusService

router = StandardAPIRouter(prefix="/job-statuses", tags=["Jobs"])


@router.get(
    "",
    response_model=list[JobStatusOut],
    message="Job statuses fetched successfully",
    dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.JOB))],
)
def list_statuses(db: Session = Depends(get_db)):
    return JobStatusService(db).list_statuses()
