"""Documents in S3-compatible object storage: MinIO in Docker, AWS S3 in the cloud.

Object storage keeps files as *objects* in a *bucket*, each under a key, e.g.
"JD/JOB-2026-0001/v1_backend.pdf" in bucket "hr-documents". There are no real folders: the
"/" in a key is just part of its name. Every service that has the bucket's credentials can
read the same object, which is how a CV saved by the Notification service reaches
Recruitment (only its key travels in the event).

Only the endpoint changes between MinIO and AWS: S3_ENDPOINT_URL=http://minio:9000 locally,
empty (AWS' default) in the cloud.
"""

from typing import BinaryIO

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.services.documents.storage import DocumentNotFound, DocumentStorage, StoredDocument

_MISSING = {"404", "NoSuchKey", "NotFound"}


class S3DocumentStorage(DocumentStorage):
    def __init__(self, bucket: str, client):
        self.bucket = bucket
        self.client = client

    @classmethod
    def from_settings(cls, settings) -> "S3DocumentStorage":
        client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL or None,
            region_name=settings.S3_REGION,
            aws_access_key_id=settings.S3_ACCESS_KEY or None,
            aws_secret_access_key=settings.S3_SECRET_KEY or None,
            # MinIO wants "path style" URLs (http://minio:9000/<bucket>/<key>).
            config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 3, "mode": "standard"}),
        )
        return cls(settings.S3_BUCKET, client)

    def save(self, key: str, stream: BinaryIO, content_type: str | None = None) -> StoredDocument:
        extra = {"ContentType": content_type} if content_type else {}
        # upload_fileobj streams the file in parts, so a large file isn't held in memory at once.
        self.client.upload_fileobj(stream, self.bucket, key, ExtraArgs=extra)
        head = self.client.head_object(Bucket=self.bucket, Key=key)
        return StoredDocument(key=key, size=head["ContentLength"], content_type=head.get("ContentType"))

    def open(self, key: str) -> BinaryIO:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=key)["Body"]  # a readable stream
        except ClientError as error:
            if _error_code(error) in _MISSING:
                raise DocumentNotFound(key) from None
            raise

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)  # no error if it's already gone

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as error:
            if _error_code(error) in _MISSING:
                return False
            raise


def _error_code(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code", ""))
