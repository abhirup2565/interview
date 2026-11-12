from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    APP_NAME: str = "HR Recruitment API"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"
    DATABASE_URL: str

    # Auth
    # Tokens are signed with RS256: the private key is a PEM file (git-ignored; make one with
    # `python -m app.core.signing_key`), the public key is served at /.well-known/jwks.json.
    JWT_PRIVATE_KEY_PATH: Path = BASE_DIR / "keys" / "jwt_private.pem"
    JWT_ISSUER: str = "hr-recruitment"  # the "iss" claim; the other services check it
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, gt=0)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, gt=0)
    # Services allowed to call the /internal routes, with the URL of their public keys (JWKS),
    # e.g. {"screening": "http://screening:8000/.well-known/jwks.json"}. Each signs short-lived
    # service tokens with its own private key (app/core/service_tokens.py). Empty: none allowed.
    SERVICE_TOKEN_ISSUERS: dict[str, str] = {}
    SERVICE_JWKS_CACHE_SECONDS: float = Field(default=300, gt=0)
    SERVICE_JWKS_MIN_REFRESH_SECONDS: float = Field(default=30, ge=0)

    # Event outbox: events are delivered to observers by a background loop.
    OUTBOX_DISPATCH_ENABLED: bool = True
    OUTBOX_POLL_SECONDS: float = Field(default=2, gt=0)
    OUTBOX_MAX_ATTEMPTS: int = Field(default=10, gt=0)

    # Messaging (RabbitMQ). With MESSAGING_ENABLED the outbox also publishes every event to the
    # EVENTS_EXCHANGE; the worker (python -m app.worker) consumes this service's queue.
    MESSAGING_ENABLED: bool = False
    RABBITMQ_URL: str = "amqp://guest:guest@localhost:5672/%2F"
    EVENTS_EXCHANGE: str = "hr.events"
    MESSAGING_QUEUE: str = "recruitment.events"
    MESSAGING_DELIVERY_LIMIT: int = Field(default=5, gt=0)  # failed deliveries before dead-lettering
    WORKER_METRICS_PORT: int = 9101

    # Documents (e.g. job descriptions). "local" saves under DOCUMENT_ROOT; other
    # backends (S3, Google Cloud Storage) can be registered in DocumentStorageFactory.
    DOCUMENT_STORAGE_BACKEND: str = "local"
    DOCUMENT_ROOT: Path = BASE_DIR / "storage"
    # "s3" backend: MinIO in Docker (S3_ENDPOINT_URL=http://minio:9000), AWS S3 with no endpoint.
    S3_ENDPOINT_URL: str = ""
    S3_BUCKET: str = "hr-documents"
    S3_REGION: str = "us-east-1"
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    JD_MAX_BYTES: int = Field(default=5 * 1024 * 1024, gt=0)
    JD_ALLOWED_EXTENSIONS: tuple[str, ...] = (".pdf", ".doc", ".docx")
    # Largest request body the API accepts (a JD upload plus form overhead).
    MAX_REQUEST_BYTES: int = Field(default=6 * 1024 * 1024, gt=0)

    # Jobs
    JOB_DEFAULT_AUTHORISATION_TEMPLATE: str = "JOB_PUBLISH"

    # Logging. "json" gives one JSON object per line (for Loki and other tools);
    # "text" is easier to read in a terminal while developing.
    SERVICE_NAME: str = "recruitment-backend"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_FORMAT: Literal["json", "text"] = "json"

    # OpenTelemetry: also send logs (later traces) to an OTel Collector over OTLP/HTTP.
    # Off by default (tests, local runs); docker-compose.yml turns it on.
    OTEL_ENABLED: bool = False
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://localhost:4318"
    ENVIRONMENT: str = "development"

    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
