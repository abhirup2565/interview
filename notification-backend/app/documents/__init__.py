"""Document storage (copied from the Recruitment service). For now a local folder that both
services mount, so a CV saved here is readable there under the same key."""

from app.documents.local_storage import LocalDocumentStorage
from app.documents.storage import DocumentNotFound, DocumentStorage, StoredDocument

__all__ = ["DocumentNotFound", "DocumentStorage", "LocalDocumentStorage", "StoredDocument"]
