"""Where documents are kept. Services only see this interface, so the backend
(local disk today, S3 or Google Cloud Storage later) can change without touching them."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import BinaryIO


@dataclass(frozen=True)
class StoredDocument:
    key: str  # backend-neutral path, e.g. "JD/JOB-2026-0001/v1_backend.pdf"
    size: int
    content_type: str | None


class DocumentNotFound(Exception):
    pass


class DocumentStorage(ABC):
    """Stores files under keys made of "/"-separated parts."""

    @abstractmethod
    def save(self, key: str, stream: BinaryIO, content_type: str | None = None) -> StoredDocument:
        """Write the stream to `key`, replacing any existing file."""

    @abstractmethod
    def open(self, key: str) -> BinaryIO:
        """Open the file for reading. Raises DocumentNotFound. The caller closes it."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Remove the file; does nothing if it isn't there."""

    @abstractmethod
    def exists(self, key: str) -> bool: ...
