"""Document storage (local backend), its factory, and the JD upload rules. No database needed."""

import io

import pytest

from app.core.config import settings
from app.core.exceptions import BadRequestException, NotFoundException
from app.services.documents import DocumentService, DocumentStorageFactory, LocalDocumentStorage


@pytest.fixture
def service(tmp_path):
    return DocumentService(LocalDocumentStorage(tmp_path))


def test_upload_saves_under_jd_job_code_and_reads_back(service, tmp_path):
    stored = service.upload_jd("JOB-2026-0001", 1, io.BytesIO(b"%PDF data"), "../My JD (final).PDF", None)
    assert stored.key == "JD/JOB-2026-0001/v1_My_JD_final_.PDF"
    assert stored.size == 9 and stored.content_type == "application/pdf"
    assert (tmp_path / "JD" / "JOB-2026-0001" / "v1_My_JD_final_.PDF").read_bytes() == b"%PDF data"
    assert not list((tmp_path / "JD" / "JOB-2026-0001").glob(".upload-*"))  # no temp files left

    download = service.download(stored.key)
    with download.stream as stream:
        assert stream.read() == b"%PDF data"
    assert (download.filename, download.content_type) == ("v1_My_JD_final_.PDF", "application/pdf")

    service.upload_jd("JOB-2026-0001", 1, io.BytesIO(b"new"), "My JD (final).PDF")  # same name: replaced
    assert (tmp_path / stored.key).read_bytes() == b"new"
    service.delete(stored.key)
    with pytest.raises(NotFoundException):
        service.download(stored.key)


@pytest.mark.parametrize("data, filename, message", [
    (b"x", "jd.exe", "must be one of"),
    (b"x", "jd", "must be one of"),
    (b"", "jd.pdf", "empty"),
    (b"x" * (settings.JD_MAX_BYTES + 1), "jd.pdf", "larger than"),
    (b"x", "...", "name"),
])
def test_upload_rules(service, data, filename, message):
    with pytest.raises(BadRequestException, match=message):
        service.upload_jd("JOB-2026-0001", 1, io.BytesIO(data), filename)


def test_local_storage_refuses_keys_outside_its_root(tmp_path):
    storage = LocalDocumentStorage(tmp_path / "root")
    for key in ("../escape.pdf", "/abs.pdf", "JD/../../x.pdf", ""):
        with pytest.raises(ValueError):
            storage.save(key, io.BytesIO(b"x"))
    assert not (tmp_path / "escape.pdf").exists()
    assert storage.exists("JD/missing.pdf") is False
    with pytest.raises(NotFoundException):
        DocumentService(storage).download("../secret.txt")


def test_factory_builds_the_configured_backend(tmp_path):
    local = settings.model_copy(update={"DOCUMENT_STORAGE_BACKEND": "LOCAL", "DOCUMENT_ROOT": tmp_path})
    storage = DocumentStorageFactory.create(local)
    assert isinstance(storage, LocalDocumentStorage) and storage.root == tmp_path.resolve()

    with pytest.raises(ValueError, match="Unknown DOCUMENT_STORAGE_BACKEND 'gcs'"):
        DocumentStorageFactory.create(settings.model_copy(update={"DOCUMENT_STORAGE_BACKEND": "gcs"}))

    # A new backend is one register() call; services don't change.
    class MemoryStorage(LocalDocumentStorage):
        pass

    DocumentStorageFactory.register("memory", lambda s: MemoryStorage(tmp_path / "mem"))
    try:
        memory = settings.model_copy(update={"DOCUMENT_STORAGE_BACKEND": "memory"})
        assert isinstance(DocumentService(settings=memory).storage, MemoryStorage)
    finally:
        DocumentStorageFactory._creators.pop("memory")
