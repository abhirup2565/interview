"""Settings of the Screening service, read from environment variables (and .env)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    APP_NAME: str = "HR Screening API"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"
    DATABASE_URL: str

    # Sign-in for people (HR): this service doesn't issue their tokens. It accepts the access
    # tokens issued by the Recruitment service (RS256), checked with Recruitment's public keys.
    AUTH_JWKS_URL: str = "http://localhost:8000/.well-known/jwks.json"
    AUTH_ISSUER: str = "hr-recruitment"  # the "iss" Recruitment puts in its tokens
    AUTH_JWKS_CACHE_SECONDS: float = Field(default=300, gt=0)
    AUTH_JWKS_MIN_REFRESH_SECONDS: float = Field(default=30, gt=0)

    # Calling Recruitment's /internal routes as a *service*: this service signs short-lived
    # service tokens with its own private key (a PEM file, git-ignored; make one with
    # `python -m app.core.signing_key`). Recruitment checks them with the public key served at
    # /.well-known/jwks.json (Recruitment's SERVICE_TOKEN_ISSUERS points there).
    JWT_PRIVATE_KEY_PATH: Path = BASE_DIR / "keys" / "screening_private.pem"
    SERVICE_TOKEN_ISSUER: str = "screening"           # "iss" and "sub" of our service tokens
    SERVICE_TOKEN_SECONDS: int = Field(default=60, gt=0, le=300)
    RECRUITMENT_AUDIENCE: str = "hr-recruitment"      # "aud": Recruitment accepts only tokens meant for it
    RECRUITMENT_INTERNAL_URL: str = "http://localhost:8000"  # http://backend:8000 in Docker
    RECRUITMENT_TIMEOUT_SECONDS: float = Field(default=5, gt=0)
    # comms_and_voice's /internal routes (a call's transcript), with the same kind of token.
    COMMS_AUDIENCE: str = "comms_and_voice"          # "aud" comms_and_voice accepts
    COMMS_INTERNAL_URL: str = "http://localhost:8003"  # http://comms-and-voice:8000 in Docker
    COMMS_TIMEOUT_SECONDS: float = Field(default=5, gt=0)

    # Event outbox, delivered to observers (and RabbitMQ) by a background loop.
    OUTBOX_DISPATCH_ENABLED: bool = True
    OUTBOX_POLL_SECONDS: float = Field(default=2, gt=0)
    OUTBOX_MAX_ATTEMPTS: int = Field(default=10, gt=0)

    # Messaging (RabbitMQ), as in the other services.
    MESSAGING_ENABLED: bool = False
    RABBITMQ_URL: str = "amqp://guest:guest@localhost:5672/%2F"
    EVENTS_EXCHANGE: str = "hr.events"
    MESSAGING_QUEUE: str = "screening.events"
    MESSAGING_DELIVERY_LIMIT: int = Field(default=5, gt=0)
    WORKER_METRICS_PORT: int = 9101

    # Reading CVs with Gemini (the worker's screener). Without a key the screener doesn't start
    # and screenings wait as PENDING. On the free tier Google may use what's sent to improve its
    # products: use made-up CVs only, or a paid tier for real candidates.
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.6-flash"  # a stable, free-tier Flash model (Nov 2026)
    GEMINI_TIMEOUT_SECONDS: float = Field(default=90, gt=0)
    SCREENER_POLL_SECONDS: float = Field(default=5, gt=0)
    SCREENING_RETRY_SECONDS: tuple[int, ...] = (30, 120, 600, 1800)  # waits after failures; then FAILED
    CV_MAX_CHARS: int = Field(default=30_000, gt=1000)  # longer CVs are cut (keeps the prompt small)
    # Analysing screening calls' transcripts (the worker's call analyser), with the same model.
    CALL_ANALYSER_POLL_SECONDS: float = Field(default=5, gt=0)
    TRANSCRIPT_MAX_CHARS: int = Field(default=40_000, gt=1000)

    # Documents: the CVs, in the folder shared with the other services (read only here).
    DOCUMENT_ROOT: Path = BASE_DIR / "storage"
    MAX_REQUEST_BYTES: int = Field(default=64 * 1024, gt=0)  # the API takes no uploads

    # Logging and OpenTelemetry
    SERVICE_NAME: str = "screening-backend"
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
