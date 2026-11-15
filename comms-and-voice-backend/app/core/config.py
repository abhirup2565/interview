"""Settings of the comms_and_voice service, read from environment variables (and .env)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    APP_NAME: str = "HR Comms and Voice API"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"
    DATABASE_URL: str

    # People's sign-in (HR): tokens issued by the Recruitment service, checked with its public keys.
    AUTH_JWKS_URL: str = "http://localhost:8000/.well-known/jwks.json"
    AUTH_ISSUER: str = "hr-recruitment"
    AUTH_JWKS_CACHE_SECONDS: float = Field(default=300, gt=0)
    AUTH_JWKS_MIN_REFRESH_SECONDS: float = Field(default=30, gt=0)

    # Calling Recruitment's /internal routes as this service: service tokens signed with our own
    # private key (keys/comms_and_voice_private.pem, git-ignored; `python -m app.core.signing_key`),
    # whose public key we serve at /.well-known/jwks.json.
    JWT_PRIVATE_KEY_PATH: Path = BASE_DIR / "keys" / "comms_and_voice_private.pem"
    SERVICE_TOKEN_ISSUER: str = "comms_and_voice"
    SERVICE_TOKEN_SECONDS: int = Field(default=60, gt=0, le=300)
    RECRUITMENT_AUDIENCE: str = "hr-recruitment"
    RECRUITMENT_INTERNAL_URL: str = "http://localhost:8000"
    RECRUITMENT_TIMEOUT_SECONDS: float = Field(default=5, gt=0)

    # Our own /internal routes (the transcript, for Screening): the services we trust, with their
    # public keys. Our service tokens' audience is this service's name.
    JWT_ISSUER: str = "comms_and_voice"  # the "aud" other services' tokens must name to call us
    SERVICE_TOKEN_ISSUERS: dict[str, str] = {}
    SERVICE_JWKS_CACHE_SECONDS: float = Field(default=300, gt=0)
    SERVICE_JWKS_MIN_REFRESH_SECONDS: float = Field(default=30, ge=0)

    # Invitations: the link a candidate gets by email.
    PUBLIC_APP_URL: str = "http://localhost:5173"  # the frontend; links are <PUBLIC_APP_URL>/call/<token>
    INVITATION_DAYS: int = Field(default=7, gt=0, le=30)
    INVITATION_EXPIRY_POLL_SECONDS: float = Field(default=60, gt=0)

    # The call (Gemini Live). The same key as Screening's. FREE TIER: Google may use what's sent;
    # a voice can't be redacted: test with role-played, made-up candidates only.
    GEMINI_API_KEY: str = ""
    GEMINI_LIVE_MODEL: str = "models/gemini-3.8-live"
    GEMINI_LIVE_VOICE: str = "Aoede"
    # Browsers may only open a call's WebSocket from these pages (checked on the Origin header).
    ALLOWED_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:5173", "http://localhost:5174"]
    CALL_MAX_SECONDS: int = Field(default=900, gt=0)

    # Event outbox, delivered to observers (and RabbitMQ) by a background loop.
    OUTBOX_DISPATCH_ENABLED: bool = True
    OUTBOX_POLL_SECONDS: float = Field(default=2, gt=0)
    OUTBOX_MAX_ATTEMPTS: int = Field(default=10, gt=0)

    # Messaging (RabbitMQ), as in the other services.
    MESSAGING_ENABLED: bool = False
    RABBITMQ_URL: str = "amqp://guest:guest@localhost:5672/%2F"
    EVENTS_EXCHANGE: str = "hr.events"
    MESSAGING_QUEUE: str = "comms_and_voice.events"
    MESSAGING_DELIVERY_LIMIT: int = Field(default=5, gt=0)
    WORKER_METRICS_PORT: int = 9101

    MAX_REQUEST_BYTES: int = Field(default=64 * 1024, gt=0)  # no uploads

    # Logging and OpenTelemetry
    SERVICE_NAME: str = "comms-and-voice"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_FORMAT: Literal["json", "text"] = "json"
    OTEL_ENABLED: bool = False
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://localhost:4318"
    ENVIRONMENT: str = "development"

    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def _split(cls, value):
        return [part.strip() for part in value.split(",") if part.strip()] if isinstance(value, str) else value


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
