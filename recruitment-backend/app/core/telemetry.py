"""OpenTelemetry: sends the app's logs to an OTel Collector, which forwards them to Loki.

The same Python log records now go two ways:

    logger.info(...) ──▶ root logger ─┬─▶ stdout handler   → JSON line (docker compose logs)
                                       └─▶ OTLP handler     → LoggerProvider → batch → HTTP POST
                                                             http://otel-collector:4318/v1/logs

The OTel pieces:
- Resource:        who is sending: service.name, deployment.environment.name. Loki turns
                   service.name into the `service_name` label.
- LoggerProvider:  the SDK's entry point for logs; owns the processors.
- BatchLogRecordProcessor: collects records in memory and sends them in the background
                   every few seconds, so logging never waits for the network.
- OTLPLogExporter: turns records into OTLP (protobuf) and POSTs them to the collector.
- Handler:         a logging.Handler that converts a Python LogRecord into an OTel LogRecord:
                   message → body, level → severity, extra fields → attributes.

Nothing here runs unless OTEL_ENABLED is true.
"""

import logging

from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource

from app.core.config import settings
from app.core.logging_config import RequestContextFilter

logger = logging.getLogger(__name__)

# Record attributes that aren't useful in Loki.
_SKIP_ATTRIBUTES = frozenset({"color_message"})

_provider: LoggerProvider | None = None


class OtlpLogHandler(LoggingHandler):
    """OTel's logging handler, minus empty values: OTel attributes can't be None, and every
    None (e.g. no employee_id outside a request) would otherwise produce a warning."""

    def _get_attributes(self, record):
        attributes, event_name = super()._get_attributes(record)
        cleaned = {k: v for k, v in attributes.items() if v is not None and k not in _SKIP_ATTRIBUTES}
        return cleaned, event_name


def build_resource() -> Resource:
    return Resource.create(
        {
            "service.name": settings.SERVICE_NAME,
            "deployment.environment.name": settings.ENVIRONMENT,
        }
    )


def build_log_handler(provider: LoggerProvider) -> logging.Handler:
    handler = OtlpLogHandler(level=settings.LOG_LEVEL, logger_provider=provider)
    handler.addFilter(RequestContextFilter())  # request_id / employee_id become attributes too
    return handler


def setup_telemetry() -> None:
    """Start sending logs over OTLP. Call after setup_logging(), which replaces root handlers."""
    global _provider
    if not settings.OTEL_ENABLED or _provider is not None:
        return
    _provider = LoggerProvider(resource=build_resource())
    exporter = OTLPLogExporter(endpoint=f"{settings.OTEL_EXPORTER_OTLP_ENDPOINT.rstrip('/')}/v1/logs", timeout=5)
    _provider.add_log_record_processor(BatchLogRecordProcessor(exporter))
    set_logger_provider(_provider)
    logging.getLogger().addHandler(build_log_handler(_provider))
    logger.info("Sending logs to %s", settings.OTEL_EXPORTER_OTLP_ENDPOINT)


def shutdown_telemetry() -> None:
    """Send whatever is still waiting in the batch, then stop. Called when the app stops."""
    global _provider
    if _provider is not None:
        _provider.shutdown()
        _provider = None
