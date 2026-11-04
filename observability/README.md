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

Steps: **1. Python logging** · **2. Backend in Docker** · **3. Metrics** · 4. Grafana ·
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

---

## Step 2 – The backend in Docker

### Image, container, compose

| Word | What it is | Here |
|---|---|---|
| **Image** | A read-only package: an OS base, Python, the libraries and the code. Built once from a recipe. | `hr-recruitment/backend:dev`, built from `recruitment-backend/Dockerfile` |
| **Container** | A running copy of an image, isolated from your machine: its own files, network and processes. | `hr-recruitment-backend-1` |
| **Compose** | One file that describes several containers and how they connect; one command starts them all. | `docker-compose.yml` at the repo root |

Why bother: every service (and later Prometheus, Loki, Tempo, Grafana) runs the same way on
any machine, with versions pinned in files instead of "whatever is installed".

### The Dockerfile, layer by layer

Each instruction adds a **layer**. When you rebuild, Docker reuses every layer above the
first one that changed, so the order goes from "rarely changes" to "often changes":

```
FROM python:3.13.5-slim          ← base: Debian + Python (downloaded once)
ENV PYTHONUNBUFFERED=1 ...       ← logs reach `docker logs` immediately
COPY requirements.txt            ← only this file...
RUN pip install -r ...           ← ...so this slow step re-runs only when requirements change
RUN useradd app                  ← a normal user: the app doesn't run as root
COPY app/ seed/                  ← your code: changes most, so it's last (rebuilds take seconds)
USER app
HEALTHCHECK ... /api/v1/health   ← Docker asks every 30 s; `docker ps` shows healthy/unhealthy
CMD uvicorn ... --host 0.0.0.0   ← 0.0.0.0 = accept connections from outside the container
```

`.dockerignore` keeps `venv/`, `tests/`, `storage/` and **`.env`** out of the image, so a
shared image never contains your secrets.

### How the container reaches things

```
 your machine                               Docker network "observability"
 ───────────────────────────────            ──────────────────────────────────
 browser → localhost:5173 (Vite)
            └─ /api → localhost:8000 ──port mapping 8000:8000──▶ backend container :8000
                                                                   │
 MySQL :3306 ◀──────── host.docker.internal:3306 ──────────────────┘
 recruitment-backend/storage/ ◀──── volume ────── /app/storage (JD files)
```

- **Ports**: a container's ports are private. `8000:8000` publishes the container's port
  8000 on your machine's port 8000, so Vite's proxy works unchanged.
- **localhost means "this container"** inside a container. `host.docker.internal` is
  Docker's name for your machine, so the backend reaches MySQL there.
- **MySQL user**: to MySQL, a container is another computer, and `root` may only connect
  from `localhost`. The app uses its own user, `hr_app`, allowed only on `hr_db`. Apps
  shouldn't use root anyway: a bug can't drop other databases.
- **Volumes**: a container's files vanish when it is replaced. The volume maps
  `recruitment-backend/storage` on your disk to `/app/storage` inside, so JD files survive.
- **Networks**: containers on the same compose network reach each other **by service name**.
  In step 3 Prometheus will read `http://backend:8000/metrics`.

### Settings and secrets

- The container reads `recruitment-backend/.env` (`env_file`), the same file as running it
  locally.
- `environment:` in the compose file replaces single values: here `DATABASE_URL`, which
  must point at `host.docker.internal` and use `hr_app`.
- That URL holds a password, so it lives in the **repo-root `.env`** (git-ignored), and the
  compose file only says `${BACKEND_DATABASE_URL}`. `.env.example` shows what to put there.

### Logs in Docker

The app writes JSON lines to stdout; Docker stores them for each container. This is the
"twelve-factor" rule: **an app writes logs to stdout and never manages log files**. Whatever
runs it (Docker, Kubernetes) collects them.

### Commands

```bash
docker compose up --build -d       # build the image if needed, start in the background
docker compose ps                  # what's running, and whether it's healthy
docker compose logs -f backend     # follow the JSON logs (Ctrl+C stops following)
docker compose exec backend sh     # a shell inside the container (try: whoami, ls)
docker compose restart backend     # restart after changing .env
docker compose up --build -d       # after changing code or requirements: rebuild + replace
docker compose down                # stop and remove the containers (the volume's files stay)
```

Only one backend may run at a time: don't also start uvicorn locally, since both would
want port 8000 and both would run the outbox dispatcher.

---

## Step 3 – Metrics with Prometheus

### Logs vs metrics

A log line describes **one event**. A metric is **a number kept over time**: "requests
answered so far", "requests in progress now". Numbers are tiny to store and fast to add
up, so metrics answer questions across millions of requests ("p95 latency of
`/jobs/{job_id}` this week") that would be slow and costly to answer from logs.

### The pull model

```
backend container                               prometheus container
┌────────────────────────────┐   every 15 s    ┌──────────────────────────────┐
│ counters in memory          │◀── GET /metrics ─│ scrape → store (time, value) │
│ http_requests_total{...} 42 │──── text ──────▶│ time-series database (7 days)│
└────────────────────────────┘                 │ PromQL queries · UI :9090     │
                                                └──────────────────────────────┘
```

- The app only **keeps numbers in memory** and shows them at `/metrics`
  (`app/core/metrics.py`). It never sends anything.
- **Prometheus decides** what to read and how often (`observability/prometheus.yml`).
  If a target can't be read, Prometheus records `up == 0`; that alone tells you the
  service is down.
- Because the numbers live in the process, they **start from zero on restart**. That's
  fine: queries use `rate()`, which understands counter resets.
- `/metrics` needs no token. It's only for Prometheus, and the API gateway will never
  route it to the outside.

Open http://localhost:8000/metrics to see the raw text Prometheus reads:

```
# HELP http_requests_total HTTP requests answered, by method, route template and status code.
# TYPE http_requests_total counter
http_requests_total{method="GET",route="/jobs/{job_id}",status_code="200"} 15.0
http_requests_total{method="GET",route="/jobs/{job_id}",status_code="404"} 15.0
```

### The metric types

| Type | Behaviour | Here | Query it with |
|---|---|---|---|
| **Counter** | Only goes up | `http_requests_total`, `job_status_changes_total`, `outbox_deliveries_total` | `rate(x[5m])`: per second |
| **Gauge** | Up and down | `http_requests_in_progress`, `outbox_events{status}` | the value itself |
| **Histogram** | Counts observations into buckets | `http_request_duration_seconds` | `histogram_quantile(0.95, ...)` |

A histogram is really several counters: `_bucket{le="0.1"}` (how many took ≤ 0.1 s),
`_count` (how many in total) and `_sum` (total seconds). Prometheus estimates percentiles
from the buckets, so the bucket edges (5 ms … 10 s) decide how precise the answer is.

`outbox_events` is a **custom collector**: instead of being updated in code, it counts the
outbox rows in the database each time Prometheus scrapes. PENDING climbing means the
dispatcher is stuck; any FAILED needs a look.

### Labels and cardinality

Labels split one metric into **series**: every combination of label values is stored as
its own series. So labels must have few possible values:

| Good label | Bad label | Why |
|---|---|---|
| `route="/jobs/{job_id}"` | `path="/jobs/14"` | one series per job id → unlimited series |
| `status_code="404"` | `request_id="..."` | unique per request |
| `to_status="PUBLISHED"` | `employee_id="EMP005"` | grows with users |

This is why the route label is the **template** (taken from Starlette's matched route)
and why unknown paths all share `route="unmatched"`. Per-request detail belongs in
logs and traces, not in labels. (Route templates don't include the shared `/api/v1`.
Requests rejected before routing, such as a missing token, are also `unmatched`.)

### RED: the three numbers for any service

- **Rate**: requests per second.
- **Errors**: the share that failed.
- **Duration**: how long they took, as percentiles (p50 typical, p95/p99 the slow tail).

Averages hide problems: 99 fast requests and 1 that takes 10 s average to "fine". p99
shows the 10 s.

### PromQL to try (http://localhost:9090 → Query)

```promql
up                                                           # 1 = target readable
sum by (route) (rate(http_requests_total[1m]))               # requests per second per route
sum by (status_code) (rate(http_requests_total[5m]))         # traffic by status
sum(rate(http_requests_total{status_code=~"5.."}[5m]))
  / sum(rate(http_requests_total[5m]))                       # share of 5xx (empty until one happens)
histogram_quantile(0.95,
  sum by (le, route) (rate(http_request_duration_seconds_bucket[5m])))   # p95 latency per route
sum(http_requests_in_progress)                               # requests being handled now
increase(job_status_changes_total[1h])                       # job status changes in the last hour
outbox_events{status="PENDING"}                              # events waiting
process_resident_memory_bytes                                # memory used by the backend
```

- `rate(x[5m])`: per-second rate over the last 5 minutes. `increase(x[1h])`: how much it
  grew in the hour.
- `sum by (label)`: add series together, keeping only that label.
- A query can return **nothing** when no series exists yet (no 5xx has happened). In
  Grafana, add `or vector(0)` to show 0 instead.
- **Status → Targets** in the UI shows each target, `up` or `down`, and its last error.

### Adding a metric

```python
from prometheus_client import Counter
CANDIDATES_SHORTLISTED = Counter("candidates_shortlisted_total", "...", ["job_code"])  # careful: one series per job
CANDIDATES_SHORTLISTED.labels(job.job_code).inc()
```

Define metrics once, at module level, with a `_total` suffix for counters and the unit
in the name (`_seconds`, `_bytes`).

### Commands

```bash
docker compose up -d --build                        # backend + prometheus
curl localhost:8000/metrics                         # what Prometheus reads
curl -X POST localhost:9090/-/reload                # re-read prometheus.yml after editing it
```
