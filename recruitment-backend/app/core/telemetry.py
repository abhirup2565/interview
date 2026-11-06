"""OpenTelemetry: sends the app's logs and traces to an OTel Collector, which forwards
logs to Loki and traces to Tempo.

Logs (step 5) – the same Python log records go two ways:

    logger.info(...) ──▶ root logger ─┬─▶ stdout handler   → JSON line (docker compose logs)
                                       └─▶ OTLP handler     → LoggerProvider → batch → POST /v1/logs

Traces (step 6) – a trace is the tree of steps one request went through:

    POST /api/v1/jobs/{job_id}/publish          ← FastAPI instrumentation (one span per request)
    ├─ SELECT user_sessions …                   ← instrument_engine() (one span per SQL query)
    └─ job.publish                              ← our own span (JobService, see traced())
       ├─ SELECT jobs … FOR UPDATE
       ├─ UPDATE jobs …
       └─ INSERT INTO outbox_events …

  Each box is a *span*: a name, a start and end time, attributes (job.code=…), and the id of
  its parent. All spans of one request share a *trace id*. Spans are batched and sent with
  POST /v1/traces, like logs.

The OTel pieces, the same for both signals:
- Resource:   who is sending (service.name, deployment.environment.name).
- Provider:   the SDK's entry point (LoggerProvider / TracerProvider); owns the processors.
- Batch processor: collects records in memory and sends them in the background, so the
  app never waits for the network.
- OTLP exporter: turns records into OTLP (protobuf) and POSTs them to the collector.

Nothing is set up unless OTEL_ENABLED is true; tracer.start_as_current_span() then does nothing.
"""

import functools
import logging
import re

from opentelemetry import trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import Decision, ParentBased, Sampler, SamplingResult
from opentelemetry.trace import SpanKind, Status, StatusCode
from sqlalchemy import event

from app.core.config import settings
from app.core.logging_config import RequestContextFilter

logger = logging.getLogger(__name__)

# Used for our own spans. Before setup (or with OTEL_ENABLED=false) it creates no-op spans.
tracer = trace.get_tracer("recruitment-backend")

# Record attributes that aren't useful in Loki.
_SKIP_ATTRIBUTES = frozenset({"color_message"})
# Requests not worth a trace: Prometheus' scrapes and Docker's health checks.
_UNTRACED_URLS = "metrics,health"

_logger_provider: LoggerProvider | None = None
_tracer_provider: TracerProvider | None = None


# ---------- Logs ----------

class OtlpLogHandler(LoggingHandler):
    """OTel's logging handler, minus empty values: OTel attributes can't be None, and every
    None (e.g. no employee_id outside a request) would otherwise produce a warning.
    The handler also attaches the current span, so each log record carries its trace id."""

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


# ---------- Traces ----------

class SkipBackgroundQueries(Sampler):
    """Decides, for spans that start a new trace, whether to keep the trace.

    The outbox loop checks for events every 2 s; each check is a SQL query with no request
    around it, so SQLAlchemy would start a new one-span trace each time: thousands a day,
    all the same. A trace that *starts* with a database query (span kind CLIENT) is such a
    background check, so it is dropped. Everything else is kept.

    Wrapped in ParentBased below: a span inside an existing trace simply follows its parent's
    decision, so queries made during a request are always kept with it."""

    def should_sample(self, parent_context, trace_id, name, kind=None, attributes=None, links=None, trace_state=None):
        if kind == SpanKind.CLIENT:
            return SamplingResult(Decision.DROP)
        return SamplingResult(Decision.RECORD_AND_SAMPLE, attributes)

    def get_description(self) -> str:
        return "SkipBackgroundQueries"


def traced(name: str):
    """Decorator: run the function inside a span called `name`, e.g. @traced("job.publish").
    An exception marks the span as failed and is recorded on it."""

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            with tracer.start_as_current_span(name):
                return fn(*args, **kwargs)

        return wrapper

    return decorator


# SQL spans are named "<OPERATION> <table>", e.g. "SELECT jobs".
_SQL_OPERATION = re.compile(r"^\s*(\w+)")
_SQL_TABLE = re.compile(r"\b(?:FROM|INTO|UPDATE|JOIN)\s+`?(\w+)`?", re.IGNORECASE)


def _sql_span_name(statement: str) -> str:
    operation = _SQL_OPERATION.match(statement)
    table = _SQL_TABLE.search(statement)
    name = operation.group(1).upper() if operation else "SQL"
    return f"{name} {table.group(1)}" if table else name


def instrument_engine(engine) -> None:
    """A span for every SQL query, using SQLAlchemy's own events. (OTel's SQLAlchemy
    instrumentation doesn't support SQLAlchemy 2.1 yet; this is what it does, in short.)

    before_cursor_execute starts a span, after_cursor_execute ends it, handle_error marks it
    failed. The span becomes a child of whatever span is current: the request, or job.publish.
    The SQL text has placeholders (%(job_id)s), never the values, so no data leaks into traces."""
    if getattr(engine, "_otel_instrumented", False):
        return
    engine._otel_instrumented = True

    @event.listens_for(engine, "before_cursor_execute")
    def _start(conn, cursor, statement, parameters, context, executemany):
        context._otel_span = tracer.start_span(
            _sql_span_name(statement),
            kind=SpanKind.CLIENT,  # a call to another system (the database)
            attributes={
                "db.system.name": engine.dialect.name,
                "db.namespace": engine.url.database or "",
                "db.query.text": statement[:2000],
            },
        )

    @event.listens_for(engine, "after_cursor_execute")
    def _end(conn, cursor, statement, parameters, context, executemany):
        span = getattr(context, "_otel_span", None)
        if span is not None:
            span.end()

    @event.listens_for(engine, "handle_error")
    def _failed(exception_context):
        span = getattr(exception_context.execution_context, "_otel_span", None)
        if span is not None:
            span.record_exception(exception_context.original_exception)
            span.set_status(Status(StatusCode.ERROR, type(exception_context.original_exception).__name__))
            span.end()


def set_span_attributes(**attributes) -> None:
    """Add attributes to the current span (ignored when there is none)."""
    span = trace.get_current_span()
    if span.is_recording():
        span.set_attributes({k: v for k, v in attributes.items() if v is not None})


# ---------- Set-up ----------

def setup_telemetry() -> None:
    """Start sending logs and traces over OTLP. Call after setup_logging(), which replaces
    root handlers. The app and the database engine are instrumented separately
    (instrument_app, called from create_app)."""
    global _logger_provider, _tracer_provider
    if not settings.OTEL_ENABLED or _logger_provider is not None:
        return
    endpoint = settings.OTEL_EXPORTER_OTLP_ENDPOINT.rstrip("/")
    resource = build_resource()

    _logger_provider = LoggerProvider(resource=resource)
    _logger_provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter(endpoint=f"{endpoint}/v1/logs", timeout=5)))
    set_logger_provider(_logger_provider)
    logging.getLogger().addHandler(build_log_handler(_logger_provider))

    _tracer_provider = TracerProvider(resource=resource, sampler=ParentBased(root=SkipBackgroundQueries()))
    _tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces", timeout=5)))
    trace.set_tracer_provider(_tracer_provider)

    logger.info("Sending logs and traces to %s", settings.OTEL_EXPORTER_OTLP_ENDPOINT)


def instrument_app(app, engine) -> None:
    """Automatic spans: one per HTTP request (FastAPI) and one per SQL query (instrument_engine)."""
    if _tracer_provider is None:
        return
    FastAPIInstrumentor.instrument_app(
        app,
        tracer_provider=_tracer_provider,
        excluded_urls=_UNTRACED_URLS,
        exclude_spans=["receive", "send"],  # skip a span per ASGI message: noise for us
    )
    instrument_engine(engine)


def shutdown_telemetry() -> None:
    """Send whatever is still waiting in the batches, then stop. Called when the app stops."""
    global _logger_provider, _tracer_provider
    if _tracer_provider is not None:
        _tracer_provider.shutdown()
        _tracer_provider = None
    if _logger_provider is not None:
        _logger_provider.shutdown()
        _logger_provider = None
