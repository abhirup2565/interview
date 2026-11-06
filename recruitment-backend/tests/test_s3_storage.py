"""S3DocumentStorage against a fake S3 client (the real one is exercised in Docker with MinIO)."""

import io

import pytest
from botocore.exceptions import ClientError

from app.core.config import Settings
from app.services.documents import DocumentNotFound, DocumentStorageFactory, S3DocumentStorage


class FakeS3:
    """Just enough of boto3's S3 client: objects kept in a dict."""

    def __init__(self):
        self.objects = {}

    def upload_fileobj(self, stream, bucket, key, ExtraArgs=None):
        self.objects[(bucket, key)] = (stream.read(), (ExtraArgs or {}).get("ContentType"))

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        data, content_type = self.objects[(Bucket, Key)]
        return {"ContentLength": len(data), "ContentType": content_type}

    def get_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)][0])}

    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)


def test_save_open_exists_delete():
    storage = S3DocumentStorage("hr-documents", FakeS3())
    stored = storage.save("CV/inbound/a.pdf", io.BytesIO(b"%PDF-1.4 hello"), "application/pdf")
    assert (stored.key, stored.size, stored.content_type) == ("CV/inbound/a.pdf", 14, "application/pdf")
    assert storage.exists("CV/inbound/a.pdf")
    with storage.open("CV/inbound/a.pdf") as stream:
        assert stream.read() == b"%PDF-1.4 hello"
    storage.delete("CV/inbound/a.pdf")
    storage.delete("CV/inbound/a.pdf")  # deleting twice is fine
    assert not storage.exists("CV/inbound/a.pdf")
    with pytest.raises(DocumentNotFound):
        storage.open("CV/inbound/a.pdf")


def test_factory_builds_s3_from_settings():
    settings = Settings(DOCUMENT_STORAGE_BACKEND="s3", S3_ENDPOINT_URL="http://minio:9000", S3_BUCKET="b",
                        S3_ACCESS_KEY="k", S3_SECRET_KEY="s")
    storage = DocumentStorageFactory.create(settings)
    assert isinstance(storage, S3DocumentStorage) and storage.bucket == "b"
    assert storage.client.meta.endpoint_url == "http://minio:9000"
