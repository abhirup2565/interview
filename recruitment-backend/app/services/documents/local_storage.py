import os
import shutil
import tempfile
from pathlib import Path
from typing import BinaryIO

from app.services.documents.storage import DocumentNotFound, DocumentStorage, StoredDocument


class LocalDocumentStorage(DocumentStorage):
    """Keeps files on this machine under `root`, e.g. <root>/JD/JOB-2026-0001/v1_backend.pdf."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def save(self, key: str, stream: BinaryIO, content_type: str | None = None) -> StoredDocument:
        target = self._path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temp file in the same folder, then rename: readers never see half a file.
        fd, temp_name = tempfile.mkstemp(dir=target.parent, prefix=".upload-")
        try:
            with os.fdopen(fd, "wb") as temp:
                shutil.copyfileobj(stream, temp)
            os.replace(temp_name, target)
        except BaseException:
            Path(temp_name).unlink(missing_ok=True)
            raise
        return StoredDocument(key=key, size=target.stat().st_size, content_type=content_type)

    def open(self, key: str) -> BinaryIO:
        path = self._path(key)
        if not path.is_file():
            raise DocumentNotFound(key)
        return path.open("rb")

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def _path(self, key: str) -> Path:
        """The file for `key`. Refuses keys that would land outside the root (e.g. "../x")."""
        if not key or key.startswith(("/", "\\")):
            raise ValueError(f"Invalid document key: {key!r}")
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root) or path == self.root:
            raise ValueError(f"Invalid document key: {key!r}")
        return path
