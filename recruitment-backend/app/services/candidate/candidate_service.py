"""Reading candidates. Candidates are only created from application mails
(app/services/application/intake.py), never through the API."""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import NotFoundException
from app.models.application import Application
from app.models.candidate import Candidate


class CandidateService:
    def __init__(self, db: Session):
        self.db = db

    def list(self, skip: int = 0, limit: int = 25, search: str | None = None) -> tuple[list[Candidate], int]:
        query = select(Candidate)
        if search and search.strip():
            like = f"%{search.strip()}%"
            query = query.where(or_(Candidate.first_name.ilike(like), Candidate.last_name.ilike(like),
                                    Candidate.email.ilike(like), Candidate.phone.ilike(like)))
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        items = self.db.scalars(
            query.options(selectinload(Candidate.applications).selectinload(Application.status))
            .order_by(Candidate.id.desc()).offset(skip).limit(limit)
        ).all()
        return list(items), total

    def get(self, candidate_id: int) -> Candidate:
        candidate = self.db.get(Candidate, candidate_id)
        if candidate is None:
            raise NotFoundException(f"Candidate {candidate_id} not found")
        return candidate
