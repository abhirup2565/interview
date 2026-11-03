"""Factory method for document storage.

`DocumentStorageFactory.create(settings)` builds the backend named by
DOCUMENT_STORAGE_BACKEND. To add one later (e.g. AWS S3 or Google Cloud Storage):

    class S3DocumentStorage(DocumentStorage): ...
    DocumentStorageFactory.register("s3", lambda s: S3DocumentStorage(bucket=s.S3_BUCKET))

No service code changes: services only use the DocumentStorage interface.
"""

from collections.abc import Callable

from app.core.config import Settings
from app.services.documents.local_storage import LocalDocumentStorage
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
