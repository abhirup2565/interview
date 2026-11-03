import io
import mimetypes
import re
from dataclasses import dataclass
from pathlib import PurePath
from typing import BinaryIO

from app.core.config import Settings, settings as app_settings
from app.core.exceptions import BadRequestException, NotFoundException
from app.services.documents.factory import DocumentStorageFactory
from app.services.documents.storage import DocumentNotFound, DocumentStorage, StoredDocument

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass
class DownloadedDocument:
    stream: BinaryIO  # the caller closes it
    filename: str
    content_type: str


class DocumentService:
    """Uploads and downloads documents through whichever storage backend is configured."""

    def __init__(self, storage: DocumentStorage | None = None, settings: Settings = app_settings):
        self.settings = settings
        self.storage = storage or DocumentStorageFactory.create(settings)

    def upload_jd(
        self, job_code: str, version: int, stream: BinaryIO, filename: str, content_type: str | None = None
    ) -> StoredDocument:
        """Save a job description as JD/<job_code>/v<version>_<filename>.
        Uploading again for the same version and name replaces the file."""
        name = self._clean_filename(filename)
        extension = PurePath(name).suffix.lower()
        allowed = tuple(ext.lower() for ext in self.settings.JD_ALLOWED_EXTENSIONS)
        if extension not in allowed:
            raise BadRequestException(f"Job description must be one of: {', '.join(allowed)}")
        data = self._read_limited(stream, self.settings.JD_MAX_BYTES)
        key = f"JD/{self._clean_filename(job_code)}/v{version}_{name}"
        content_type = content_type or mimetypes.guess_type(name)[0] or "application/octet-stream"
        return self.storage.save(key, data, content_type)

    def download(self, key: str) -> DownloadedDocument:
        try:
            stream = self.storage.open(key)
        except (DocumentNotFound, ValueError):
            raise NotFoundException("Document not found") from None
        filename = PurePath(key).name
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return DownloadedDocument(stream=stream, filename=filename, content_type=content_type)

    def delete(self, key: str) -> None:
        self.storage.delete(key)

    # ---------- Helpers ----------

    @staticmethod
    def _clean_filename(filename: str) -> str:
        """Keep the base name only, with safe characters (no folders, no spaces)."""
        base = PurePath((filename or "").replace("\\", "/")).name
        cleaned = _UNSAFE.sub("_", base).strip("._")
        if not cleaned:
            raise BadRequestException("Give the file a name")
        return cleaned[:150]

    @staticmethod
    def _read_limited(stream: BinaryIO, max_bytes: int) -> io.BytesIO:
        """Read at most max_bytes + 1, so a huge upload is refused without reading it all."""
        data = stream.read(max_bytes + 1)
        if not data:
            raise BadRequestException("The file is empty")
        if len(data) > max_bytes:
            raise BadRequestException(f"The file is larger than {max_bytes // (1024 * 1024)} MB")
        return io.BytesIO(data)
