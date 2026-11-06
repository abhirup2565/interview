from datetime import datetime

from pydantic import ConfigDict

from app.core.schemas import AuditOut
from app.models.intake import InboundEmailStatus


class InboundEmailOut(AuditOut):
    model_config = ConfigDict(from_attributes=True)

    id: int
    message_id: str
    from_address: str
    subject: str
    received_at: datetime
    job_code: str | None
    first_name: str | None
    last_name: str | None
    phone: str | None
    cv_filename: str | None
    status: InboundEmailStatus
    reason: str | None
    candidate_id: int | None
    application_id: int | None
    decided_at: datetime | None
