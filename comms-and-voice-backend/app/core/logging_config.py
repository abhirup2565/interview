"""Logging for the whole app, set up once at start-up by `setup_logging()`.

How Python logging fits together:

    logger.info("Job submitted", extra={"job_id": 5})
      │  a *logger* (one per module, named like "app.services.job") creates a LogRecord
      ▼
    root logger ── level check (LOG_LEVEL): records below it are dropped
      ▼
    *handler* (here: one StreamHandler writing to stdout)
      ├─ *filter*    RequestContextFilter adds request_id / employee_id to the record
      └─ *formatter* JsonFormatter (or text) turns the record into one line

Module loggers have no handlers of their own: records "propagate" up to the root
logger, so configuring the root once covers every module and library.
"""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace

from app.core.config import settings
from app.core.context import get_current_employee_id, get_current_request

# Attributes every LogRecord has. Anything else on a record came from `extra={...}`
# and is copied into the JSON line as its own field.
_STANDARD_ATTRS = frozenset(vars(logging.LogRecord("", 0, "", 0, "", (), None))) | {
    "message",
    "asctime",
    "taskName",
    "color_message",  # uvicorn's copy of the message with terminal colour codes
}

# Fields the filter adds; they're printed in a fixed place, not as extras.
_CONTEXT_FIELDS = ("request_id", "employee_id")

# Libraries that are too chatty at INFO.
_QUIET_LOGGERS = ("multipart", "watchfiles", "httpx", "httpcore", "urllib3", "requests", "pika")  # urllib3/requests: the OTLP exporter; pika: RabbitMQ connection details


class RequestContextFilter(logging.Filter):
    """Adds the current request id and employee id to every record.

    They come from context variables (app/core/context.py), so code anywhere in a
    request gets them in its logs without passing anything around."""

    def filter(self, record: logging.LogRecord) -> bool:
        request = get_current_request()
        if not getattr(record, "request_id", None):
            record.request_id = request.request_id if request else None
        if not getattr(record, "employee_id", None):
            record.employee_id = get_current_employee_id() or (request.employee_id if request else None)
        return True  # never drops a record; it only adds to it


class JsonFormatter(logging.Formatter):
    """One JSON object per line. Machines (Loki, grep, jq) can filter on any field
    instead of parsing free text."""

    def __init__(self, service: str):
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        line: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "service": self.service,
        }
        for field in _CONTEXT_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                line[field] = value
        # The trace this line belongs to (step 7): the same ids Tempo stores, so a line can be
        # matched to its trace. (Logs sent over OTLP carry them natively.)
        span = trace.get_current_span().get_span_context()
        if span.is_valid:
            line["trace_id"] = format(span.trace_id, "032x")
            line["span_id"] = format(span.span_id, "016x")
        # Extra fields, e.g. extra={"job_id": 5} → "job_id": 5
        for key, value in vars(record).items():
            if key not in _STANDARD_ATTRS and key not in _CONTEXT_FIELDS and not key.startswith("_"):
                line[key] = value
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            line["stack"] = self.formatStack(record.stack_info)
        return json.dumps(line, default=str, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    """Readable lines for a terminal: time, level, request id, logger, message."""

    def __init__(self):
        super().__init__("%(asctime)s %(levelname)-7s [%(request_id)s] %(name)s: %(message)s", "%H:%M:%S")

    def format(self, record: logging.LogRecord) -> str:
        if getattr(record, "request_id", None) is None:
            record.request_id = "-"
        return super().format(record)


def setup_logging() -> None:
    """Send all logs (ours, uvicorn's, SQLAlchemy's) through one handler.
    Safe to call more than once: it replaces what it set before."""
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(RequestContextFilter())
    handler.setFormatter(JsonFormatter(settings.SERVICE_NAME) if settings.LOG_FORMAT == "json" else TextFormatter())

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(settings.LOG_LEVEL)

    # Uvicorn sets up its own handlers before loading the app; hand its logs to the root
    # handler instead, so they get the same format.
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = []
        uvicorn_logger.propagate = True
    # Uvicorn's access log is replaced by RequestLogMiddleware, which knows the request id,
    # the user and the duration.
    access = logging.getLogger("uvicorn.access")
    access.handlers = []
    access.propagate = False

    for name in _QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    _forward_pipecat_logs()


PIPECAT_LOG_LEVEL = "INFO"


def _forward_pipecat_logs() -> None:
    """Pipecat logs with loguru, not the logging module. At DEBUG it prints what is said in a call
    (every candidate turn) and the interviewer's whole instruction (the candidate's name, the job).
    Those words leave this service only through /internal (for Screening), never in logs, so only
    INFO and above are kept: none of those carry the words. They go through our handler too, as
    one JSON line with the trace id, like every other log."""
    try:
        from loguru import logger as loguru_logger
    except ImportError:  # pipecat (and loguru with it) isn't installed
        return

    def sink(message) -> None:
        record = message.record
        logging.getLogger(record["name"] or "pipecat").log(record["level"].no, record["message"])

    loguru_logger.remove()  # its default sink: stderr, everything from DEBUG up
    loguru_logger.add(sink, level=PIPECAT_LOG_LEVEL, format="{message}")
