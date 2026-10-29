from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.candidate.candidate import Candidate
from app.schemas.candidate.candidate import CandidateCreate, CandidateUpdate
from app.core.exceptions import ConflictException, NotFoundException


class CandidateService:
    def __init__(self, db: Session, actor_id: str | None = None):
        self.db = db
        self.actor_id = actor_id  # employee_id written to the audit columns

    def list(self, skip: int = 0, limit: int = 20) -> tuple[list[Candidate], int]:
        total = self.db.scalar(select(func.count()).select_from(Candidate)) or 0
        items = self.db.scalars(
            select(Candidate).order_by(Candidate.id.desc()).offset(skip).limit(limit)
        ).all()
        return list(items), total

    def get(self, candidate_id: int) -> Candidate:
        candidate = self.db.get(Candidate, candidate_id)
        if candidate is None:
            raise NotFoundException(f"Candidate {candidate_id} not found")
        return candidate

    def create(self, payload: CandidateCreate) -> Candidate:
        self._ensure_email_free(payload.email)
        candidate = Candidate(**payload.model_dump())
        candidate.set_audit_mixin_on_create(self.actor_id)
        self.db.add(candidate)
        self.db.commit()
        self.db.refresh(candidate)
        return candidate

    def update(self, candidate_id: int, payload: CandidateUpdate) -> Candidate:
        candidate = self.get(candidate_id)
        changes = payload.model_dump(exclude_unset=True)
        if "email" in changes and changes["email"] != candidate.email:
            self._ensure_email_free(changes["email"])
        for field, value in changes.items():
            setattr(candidate, field, value)
        candidate.set_audit_mixin_on_update(self.actor_id)
        self.db.commit()
        self.db.refresh(candidate)
        return candidate

    def delete(self, candidate_id: int) -> None:
        candidate = self.get(candidate_id)
        self.db.delete(candidate)
        self.db.commit()

    def _ensure_email_free(self, email: str) -> None:
        exists = self.db.scalar(select(Candidate.id).where(Candidate.email == email))
        if exists:
            raise ConflictException(f"Candidate with email {email} already exists")
