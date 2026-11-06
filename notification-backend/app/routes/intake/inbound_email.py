"""Received application mails, for HR: which arrived, and why any were rejected."""

from fastapi import Depends, Path, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import NotFoundException
from app.core.response import APIResult
from app.core.router import StandardAPIRouter
from app.models.intake import InboundEmail, InboundEmailStatus
from app.routes.dependencies import require_permission
from app.schemas.intake import InboundEmailOut

router = StandardAPIRouter(
    prefix="/inbound-emails",
    tags=["Inbound emails"],
    dependencies=[require_permission("INBOUND_EMAIL", "READ")],
)


@router.get("", response_model=list[InboundEmailOut], message="Inbound emails fetched successfully")
def list_inbound_emails(
    status: InboundEmailStatus | None = Query(None),
    job_code: str | None = Query(None, max_length=20),
    search: str | None = Query(None, max_length=100, description="Sender, name or subject contains"),
    skip: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = select(InboundEmail)
    if status is not None:
        query = query.where(InboundEmail.status == status)
    if job_code:
        query = query.where(InboundEmail.job_code == job_code.strip().upper())
    if search and search.strip():
        like = f"%{search.strip()}%"
        query = query.where(or_(InboundEmail.from_address.ilike(like), InboundEmail.first_name.ilike(like),
                                InboundEmail.last_name.ilike(like), InboundEmail.subject.ilike(like)))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.order_by(InboundEmail.received_at.desc(), InboundEmail.id.desc()).offset(skip).limit(limit)
    ).all()
    return APIResult(data=list(rows), total_records=total)


@router.get("/{inbound_email_id}", response_model=InboundEmailOut, message="Inbound email fetched successfully")
def get_inbound_email(inbound_email_id: int = Path(ge=1), db: Session = Depends(get_db)):
    row = db.get(InboundEmail, inbound_email_id)
    if row is None:
        raise NotFoundException(f"Inbound email {inbound_email_id} not found")
    return row
