"""Document storage (copied from the Notification service). The folder all services mount:
Notification saves each CV there, and Screening reads it under the same key (the cv_key
Recruitment hands over). Docker mounts it read-only here: this service never writes documents."""

from app.documents.local_storage import LocalDocumentStorage
from app.documents.storage import DocumentNotFound, DocumentStorage, StoredDocument

__all__ = ["DocumentNotFound", "DocumentStorage", "LocalDocumentStorage", "StoredDocument"]
