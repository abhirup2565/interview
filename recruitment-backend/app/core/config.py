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
    SECRET_KEY: str = Field(min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, gt=0)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, gt=0)

    # Event outbox: events are delivered to observers by a background loop.
    OUTBOX_DISPATCH_ENABLED: bool = True
    OUTBOX_POLL_SECONDS: float = Field(default=2, gt=0)
    OUTBOX_MAX_ATTEMPTS: int = Field(default=10, gt=0)

    # Documents (e.g. job descriptions). "local" saves under DOCUMENT_ROOT; other
    # backends (S3, Google Cloud Storage) can be registered in DocumentStorageFactory.
    DOCUMENT_STORAGE_BACKEND: str = "local"
    DOCUMENT_ROOT: Path = BASE_DIR / "storage"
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
