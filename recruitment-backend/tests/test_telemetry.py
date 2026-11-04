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
