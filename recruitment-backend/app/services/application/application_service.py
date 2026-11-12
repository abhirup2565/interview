"""Reading applications, and their resumes."""

from pathlib import PurePath
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import NotFoundException
from app.models.application import Application, ApplicationStatus, ApplicationStatusCode
from app.models.candidate import Candidate
from app.services.documents import DocumentService, DownloadedDocument


class ApplicationService:
    def __init__(self, db: Session, documents: DocumentService | None = None):
        self.db = db
        self._documents = documents

    @property
    def documents(self) -> DocumentService:
        if self._documents is None:
            self._documents = DocumentService()
        return self._documents

    def list(
        self,
        job_code: str | None = None,
        status: ApplicationStatusCode | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 25,
        suggestion: str | None = None,
        order: Literal["newest", "score"] = "newest",
    ) -> tuple[list[Application], int]:
        """`suggestion`: PASS or BELOW (the CV screening's). `order`: newest first, or highest
        screening score first (applications not scored yet come last, newest first)."""
        query = select(Application).join(Candidate, Candidate.id == Application.candidate_id)
        if suggestion:
            query = query.where(Application.screening_suggestion == suggestion)
        if job_code:
            query = query.where(Application.job_code == job_code.strip().upper())
        if status is not None:
            query = query.join(ApplicationStatus, ApplicationStatus.id == Application.application_status_id).where(
                ApplicationStatus.code == ApplicationStatusCode(status).value
            )
        if search and search.strip():
            like = f"%{search.strip()}%"
            query = query.where(or_(Candidate.first_name.ilike(like), Candidate.last_name.ilike(like),
                                    Candidate.email.ilike(like)))
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        newest = (Application.received_at.desc(), Application.id.desc())
        ordering = (Application.screening_score.is_(None), Application.screening_score.desc(), *newest) if order == "score" else newest
        items = self.db.scalars(
            query.options(joinedload(Application.candidate), joinedload(Application.job), joinedload(Application.status))
            .order_by(*ordering)
            .offset(skip).limit(limit)
        ).all()
        return list(items), total

    def get(self, application_id: int) -> Application:
        application = self.db.get(Application, application_id)
        if application is None:
            raise NotFoundException(f"Application {application_id} not found")
        return application

    def download_cv(self, application_id: int) -> DownloadedDocument:
        application = self.get(application_id)
        document = self.documents.download(application.cv_key)
        # Stored under a random name; download under the name the candidate sent.
        return DownloadedDocument(stream=document.stream, filename=PurePath(application.cv_filename).name or "resume.pdf",
                                  content_type="application/pdf")
