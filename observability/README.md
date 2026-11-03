# Observability guide

How the recruitment backend reports what it is doing, built one step at a time.

| Signal | Question it answers | Tool |
|---|---|---|
| **Logs** | *What happened?* ("Job JOB-2026-0003 moved to APPROVED") | Python logging → Loki |
| **Metrics** | *How much, how fast?* (requests per second, p95 latency) | Prometheus |
| **Traces** | *Where did the time go in this one request?* | OpenTelemetry → Tempo |
| | *Show me all of it together* | Grafana |

Where we are going:

```
 browser ─▶ recruitment-backend ── logs, traces (OTLP) ─▶ OTel Collector ─┬─▶ Loki
                 ▲                                                     └─▶ Tempo
                 └── Prometheus reads /metrics every 15 s
                                       Grafana reads Prometheus, Loki and Tempo
```

Steps: **1. Python logging** · 2. Backend in Docker · 3. Metrics · 4. Grafana ·
5. Collector + Loki · 6. Traces + Tempo · 7. Connecting the three

---

## Step 1 – Python logging done properly

### The four parts of Python logging

```
logger.info("Job %s submitted", code, extra={"job_code": code})
   │
   ▼  LOGGER  – one per module: logging.getLogger(__name__) → "app.services.job.states"
   │           creates a LogRecord (message, level, time, file, line, extras)
   │           and passes it up to its parents: app.services.job → app.services → app → root
   ▼  ROOT LOGGER – level INFO: DEBUG records are dropped here
   ▼  HANDLER – decides where it goes (here: stdout)
   │    ├─ FILTER    – may change or drop a record (ours adds request_id, employee_id)
   │    └─ FORMATTER – turns the record into text (ours: one JSON object per line)
   ▼
 {"timestamp": "...", "level": "INFO", "message": "Job JOB-2026-0003 v1: DRAFT -> PENDING_APPROVAL", ...}
```

- **Modules only create loggers**; they never add handlers or formats. One function,
  `setup_logging()` in `app/core/logging_config.py`, configures the root logger at start-up,
  so every module and library (uvicorn, SQLAlchemy) prints the same way.
- **Levels**: DEBUG (details while developing) < INFO (normal events) < WARNING (something
  odd, the app carries on) < ERROR (something failed) < CRITICAL. `LOG_LEVEL` sets the floor.

### Why JSON lines instead of plain text

Plain text: `INFO app.request GET /api/v1/jobs 200 163.8ms` – a person can read it, but to
find "all slow requests by EMP005" a tool would have to parse the sentence.

JSON: every value is a named field, so tools can filter on it directly:

```json
{"timestamp": "2026-11-03T01:51:59.966+00:00", "level": "INFO", "logger": "app.request",
 "message": "GET /api/v1/jobs 200 163.8ms", "service": "recruitment-backend",
 "request_id": "demo-req-1", "employee_id": "EMP005", "event": "http_request",
 "method": "GET", "path": "/api/v1/jobs", "status": 200, "duration_ms": 163.8, "client_ip": "127.0.0.1"}
```

In step 5 Loki will query exactly these fields. For reading in a terminal, set
`LOG_FORMAT=text` in `.env`:
`01:51:59 INFO    [demo-req-1] app.request: GET /api/v1/jobs 200 163.8ms`

### The request id: following one request through the logs

Many requests run at the same time, so their log lines are mixed together. The request id
ties together every line written for one request.

1. `RequestLogMiddleware` (`app/core/request_logging.py`) is the outermost layer. For each
   request it takes the caller's `X-Request-ID` header (if it is short and plain) or makes a
   new id.
2. It stores the id in a **context variable** (`app/core/context.py`). A context variable is
   like a global, but each request (each asyncio task or thread) sees its own value. So any
   code, however deep, can log without passing the id around.
3. The **filter** (`RequestContextFilter`) copies the id, and the signed-in employee, into
   every record.
4. The id goes back to the caller in the `X-Request-ID` response header. When a user reports
   a problem, that id finds all its log lines.
5. When the request finishes, the middleware writes one summary line: method, path, status,
   duration, who called. Its level shows how it went: INFO for 2xx/3xx, WARNING for 4xx,
   ERROR for 5xx. Health checks and CORS preflights are DEBUG, so they don't flood the logs.

Later, the API gateway can create the id and pass it to every service, so one id follows a
request across services.

### Adding your own log lines

```python
import logging
logger = logging.getLogger(__name__)          # once, at the top of the module

logger.info("Job %s v%s: %s -> %s", code, version, before, after,      # %s, not f-strings:
            extra={"job_code": code, "from_status": before, "to_status": after})
logger.exception("Could not save the JD")     # inside `except`: logs the traceback too
```

- Use `%s` arguments rather than f-strings: the text is only built if the line is kept.
- Put values you'll want to filter on in `extra={...}`: they become their own JSON fields.
- Never log passwords, tokens or the `Authorization` header. The request line logs the
  path only, not the query string or body.

An example is in `record_job_event` (`app/services/job/states.py`): every job status
change writes a `job_status_changed` line.

### Settings (`.env`)

| Setting | Default | Meaning |
|---|---|---|
| `LOG_LEVEL` | `INFO` | Lowest level that is printed |
| `LOG_FORMAT` | `json` | `json` for tools, `text` for reading in a terminal |
| `SERVICE_NAME` | `recruitment-backend` | Added to every line; tells services apart later |

### Try it

1. Start the API as usual and use the app.
2. Watch the JSON lines; find one request's lines by its `request_id`.
3. In the browser dev tools (Network tab), every API response has an `X-Request-ID` header
   that matches a log line.
