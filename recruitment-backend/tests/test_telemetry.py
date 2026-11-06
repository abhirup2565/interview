"""Logs over OpenTelemetry: what a Python log record becomes when it is sent to the collector."""

import logging

from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import InMemoryLogRecordExporter, SimpleLogRecordProcessor

from app.core.context import RequestInfo, current_request
from app.core.telemetry import build_log_handler, build_resource


def capture(log):
    """Send through the OTLP handler into memory instead of the network; return what was sent."""
    exporter = InMemoryLogRecordExporter()
    provider = LoggerProvider(resource=build_resource())
    provider.add_log_record_processor(SimpleLogRecordProcessor(exporter))
    test_logger = logging.getLogger("app.test.otel")
    test_logger.propagate = False
    test_logger.setLevel(logging.INFO)
    handler = build_log_handler(provider)
    test_logger.addHandler(handler)
    try:
        log(test_logger)
    finally:
        test_logger.removeHandler(handler)
    return exporter.get_finished_logs()


def test_a_log_line_becomes_an_otel_record():
    token = current_request.set(RequestInfo("req-7", "POST", "/jobs/1/publish", employee_id="EMP002"))
    try:
        [sent] = capture(lambda log: log.warning("Job %s: %s -> %s", "JOB-1", "APPROVED", "PUBLISHED",
                                                 extra={"job_code": "JOB-1", "from_status": None}))
    finally:
        current_request.reset(token)

    record = sent.log_record
    assert record.body == "Job JOB-1: APPROVED -> PUBLISHED"   # the message, with arguments filled in
    assert record.severity_text == "WARN"                       # OTel's name for WARNING
    attributes = dict(record.attributes)
    assert attributes["job_code"] == "JOB-1"                    # extra fields → attributes
    assert attributes["request_id"] == "req-7"                  # added by RequestContextFilter
    assert attributes["employee_id"] == "EMP002"
    assert "from_status" not in attributes                      # None values are dropped
    assert sent.resource.attributes["service.name"] == "recruitment-backend"


def test_exceptions_are_sent_with_their_stack_trace():
    def log(test_logger):
        try:
            raise ValueError("boom")
        except ValueError:
            test_logger.exception("Could not save")

    [sent] = capture(log)
    attributes = dict(sent.log_record.attributes)
    assert attributes["exception.type"] == "ValueError"
    assert "boom" in attributes["exception.stacktrace"]


# ---------- Traces ----------

import pytest  # noqa: E402
from opentelemetry.sdk.trace import TracerProvider  # noqa: E402
from opentelemetry.sdk.trace.export import SimpleSpanProcessor  # noqa: E402
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter  # noqa: E402
from opentelemetry.sdk.trace.sampling import ParentBased  # noqa: E402
from opentelemetry.trace import SpanKind  # noqa: E402

from app.core import telemetry  # noqa: E402
from app.core.telemetry import SkipBackgroundQueries  # noqa: E402
from tests.job_helpers import make_job, submit, world  # noqa: E402,F401  (fixture)


@pytest.fixture
def spans(monkeypatch):
    """Our spans go to memory: a tracer with the app's sampler, swapped in for the app's tracer."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider(sampler=ParentBased(root=SkipBackgroundQueries()))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test")
    monkeypatch.setattr(telemetry, "tracer", tracer)
    return tracer, exporter


def test_background_queries_are_dropped_but_queries_in_a_request_are_kept(spans):
    tracer, exporter = spans
    with tracer.start_as_current_span("SELECT outbox_events", kind=SpanKind.CLIENT):
        pass  # a query with no request around it: dropped
    with tracer.start_as_current_span("GET /jobs", kind=SpanKind.SERVER):
        with tracer.start_as_current_span("SELECT jobs", kind=SpanKind.CLIENT):
            pass  # the same kind of span, inside a request: kept
    assert [s.name for s in exporter.get_finished_spans()] == ["SELECT jobs", "GET /jobs"]


def test_job_operations_get_a_span_with_the_job_on_it(world, spans):  # noqa: F811
    _, exporter = spans
    job = make_job(world)
    submit(world, job)

    by_name = {s.name: s for s in exporter.get_finished_spans()}
    span = by_name["job.submit"]
    assert span.attributes["job.code"] == job.job_code
    [event] = [e for e in span.events if e.name == "job.status_changed"]
    assert dict(event.attributes) == {"from_status": "DRAFT", "to_status": "PENDING_APPROVAL"}
    assert "job.create" in by_name


def test_sql_queries_get_a_span_inside_the_current_one(spans):
    from sqlalchemy import create_engine, text

    from app.core.telemetry import instrument_engine

    tracer, exporter = spans
    engine = create_engine("sqlite://")
    instrument_engine(engine)
    with tracer.start_as_current_span("GET /jobs", kind=SpanKind.SERVER):
        with engine.connect() as conn:
            conn.execute(text("CREATE TABLE jobs (id INTEGER)"))
            conn.execute(text("SELECT id FROM jobs WHERE id = :id"), {"id": 7})
            try:
                conn.execute(text("SELECT * FROM no_such_table"))
            except Exception:
                pass
    finished = {s.name: s for s in exporter.get_finished_spans()}
    request = finished["GET /jobs"]
    ok, failed = finished["SELECT jobs"], finished["SELECT no_such_table"]
    assert ok.parent.span_id == request.context.span_id     # a child of the request
    assert ok.kind == SpanKind.CLIENT
    assert failed.status.status_code.name == "ERROR"
    assert ok.attributes["db.system.name"] == "sqlite"
    assert "7" not in ok.attributes["db.query.text"]          # placeholders, never the values


# ---------- Step 7: connecting logs, traces and metrics ----------


def test_json_log_lines_carry_the_trace_id(spans):
    import json

    from app.core.logging_config import JsonFormatter

    tracer, _ = spans
    record = logging.LogRecord("app.test", logging.INFO, __file__, 1, "hello", (), None)
    with tracer.start_as_current_span("GET /jobs") as span:
        line = json.loads(JsonFormatter("svc").format(record))
    assert line["trace_id"] == format(span.get_span_context().trace_id, "032x")
    assert line["span_id"] == format(span.get_span_context().span_id, "016x")
    assert "trace_id" not in json.loads(JsonFormatter("svc").format(record))  # outside a trace


def test_latency_observations_keep_a_trace_id_as_exemplar(spans):
    from prometheus_client import REGISTRY
    from prometheus_client.openmetrics.exposition import generate_latest

    from app.core.metrics import observe_request

    tracer, _ = spans
    with tracer.start_as_current_span("GET /exemplar-test") as span:
        observe_request("GET", "/exemplar-test", 200, 0.42)
    trace_id = format(span.get_span_context().trace_id, "032x")
    text = generate_latest(REGISTRY).decode()
    # OpenMetrics shows it after the bucket: ...{le="0.5",...} 1.0 # {trace_id="..."} 0.42 <time>
    assert f'route="/exemplar-test"}} 1.0 # {{trace_id="{trace_id}"}} 0.42' in text


def test_event_delivery_continues_the_trace_that_recorded_the_event(world, spans):  # noqa: F811
    from tests.job_helpers import approve

    tracer, exporter = spans
    job = make_job(world)
    with tracer.start_as_current_span("POST /jobs/{job_id}/submit", kind=SpanKind.SERVER) as request:
        submit(world, job)
    approve(world, job)  # the dispatcher delivers the outbox events

    request_trace = request.get_span_context().trace_id
    deliveries = [s for s in exporter.get_finished_spans() if s.name == "outbox.deliver job.status_changed"]
    assert any(s.context.trace_id == request_trace for s in deliveries)  # same trace as the submit
    assert all(s.links for s in deliveries)                                # and linked to its dispatch run
