"""Settings of the Notification service, read from environment variables (and .env)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    APP_NAME: str = "HR Notification API"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"
    DATABASE_URL: str

    # Sign-in: this service doesn't issue tokens. It accepts the access tokens issued by the
    # Recruitment service (RS256), checking them with Recruitment's public keys from this URL.
    AUTH_JWKS_URL: str = "http://localhost:8000/.well-known/jwks.json"
    AUTH_ISSUER: str = "hr-recruitment"  # the "iss" Recruitment puts in its tokens
    AUTH_JWKS_CACHE_SECONDS: float = Field(default=300, gt=0)      # fetch the keys again after this
    AUTH_JWKS_MIN_REFRESH_SECONDS: float = Field(default=30, gt=0)  # but never more often than this

    # Event outbox, delivered to observers (and RabbitMQ) by a background loop.
    OUTBOX_DISPATCH_ENABLED: bool = True
    OUTBOX_POLL_SECONDS: float = Field(default=2, gt=0)
    OUTBOX_MAX_ATTEMPTS: int = Field(default=10, gt=0)

    # Messaging (RabbitMQ), as in the Recruitment service.
    MESSAGING_ENABLED: bool = False
    RABBITMQ_URL: str = "amqp://guest:guest@localhost:5672/%2F"
    EVENTS_EXCHANGE: str = "hr.events"
    MESSAGING_QUEUE: str = "notification.events"
    MESSAGING_DELIVERY_LIMIT: int = Field(default=5, gt=0)
    WORKER_METRICS_PORT: int = 9101

    # Reading application mails (IMAP). Off unless MAIL_INTAKE_ENABLED and the account is set.
    # For Gmail: imap.gmail.com, the address, and an *app password* (Google Account → Security →
    # 2-Step Verification → App passwords), never the account's normal password.
    MAIL_INTAKE_ENABLED: bool = False
    MAIL_IMAP_HOST: str = "imap.gmail.com"
    MAIL_IMAP_PORT: int = 993
    MAIL_USERNAME: str = ""
    MAIL_APP_PASSWORD: str = ""
    MAIL_FOLDER: str = "INBOX"
    MAIL_POLL_SECONDS: float = Field(default=60, ge=10)
    CV_MAX_BYTES: int = Field(default=5 * 1024 * 1024, gt=0)

    # Sending email (SMTP): invitations to a screening call. The same Gmail account and app password
    # as reading. Off unless MAIL_SEND_ENABLED and the account is set; queued emails wait meanwhile.
    MAIL_SEND_ENABLED: bool = False
    MAIL_SMTP_HOST: str = "smtp.gmail.com"
    MAIL_SMTP_PORT: int = 465                      # SMTP over SSL
    MAIL_FROM_NAME: str = "HR Recruitment"
    OUTBOUND_POLL_SECONDS: float = Field(default=10, gt=0)
    OUTBOUND_RETRY_SECONDS: tuple[int, ...] = (30, 120, 600, 1800)  # waits after temporary errors; then FAILED

    # Documents (CVs from mails). For now a folder shared with the Recruitment service.
    DOCUMENT_ROOT: Path = BASE_DIR / "storage"
    MAX_REQUEST_BYTES: int = Field(default=1024 * 1024, gt=0)

    # Logging and OpenTelemetry
    SERVICE_NAME: str = "notification-backend"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_FORMAT: Literal["json", "text"] = "json"
    OTEL_ENABLED: bool = False
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://localhost:4318"
    ENVIRONMENT: str = "development"

    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
