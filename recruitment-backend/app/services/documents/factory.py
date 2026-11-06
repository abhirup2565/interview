"""Factory method for document storage.

`DocumentStorageFactory.create(settings)` builds the backend named by
DOCUMENT_STORAGE_BACKEND: "local" (a folder on this machine) or "s3" (MinIO or AWS S3).
To add another (e.g. Google Cloud Storage):

    class GcsDocumentStorage(DocumentStorage): ...
    DocumentStorageFactory.register("gcs", lambda s: GcsDocumentStorage(bucket=s.GCS_BUCKET))

No service code changes: services only use the DocumentStorage interface.
"""

from collections.abc import Callable

from app.core.config import Settings
from app.services.documents.local_storage import LocalDocumentStorage
from app.services.documents.s3_storage import S3DocumentStorage
from app.services.documents.storage import DocumentStorage

StorageCreator = Callable[[Settings], DocumentStorage]


class DocumentStorageFactory:
    _creators: dict[str, StorageCreator] = {}

    @classmethod
    def register(cls, backend: str, creator: StorageCreator) -> None:
        cls._creators[backend.strip().lower()] = creator

    @classmethod
    def backends(cls) -> list[str]:
        return sorted(cls._creators)

    @classmethod
    def create(cls, settings: Settings) -> DocumentStorage:
        backend = settings.DOCUMENT_STORAGE_BACKEND.strip().lower()
        creator = cls._creators.get(backend)
        if creator is None:
            raise ValueError(
                f"Unknown DOCUMENT_STORAGE_BACKEND {settings.DOCUMENT_STORAGE_BACKEND!r};"
                f" available: {', '.join(cls.backends())}"
            )
        return creator(settings)


DocumentStorageFactory.register("local", lambda settings: LocalDocumentStorage(settings.DOCUMENT_ROOT))
DocumentStorageFactory.register("s3", S3DocumentStorage.from_settings)
