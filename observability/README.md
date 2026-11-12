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

Steps: **1. Python logging** · **2. Backend in Docker** · **3. Metrics** · **4. Grafana** ·
**5. Collector + Loki** · **6. Traces + Tempo** · **7. Connecting the three**

Questions asked along the way, with their answers, are at the end:
[Questions and answers](#questions-and-answers).

---

## Running it yourself

### Before you start (once per computer restart)

1. **Docker Desktop is running** (Start menu → Docker Desktop, wait for "Engine running").
2. **MySQL is running** on your machine (it usually starts with Windows).
3. **The repo-root `.env` exists** (`hr-recruitment/.env`) with `BACKEND_DATABASE_URL` and
   `GRAFANA_ADMIN_PASSWORD`. On a new machine: copy `.env.example` to `.env` and fill it in.

### Start

From the repo root (`hr-recruitment`):

```bash
docker compose up -d        # both services and their workers, RabbitMQ, collector, Loki, Tempo, Prometheus, Grafana
docker compose ps           # backend should say (healthy); the others "Up"
```

The API services publish no port: the app reaches them through the gateway on :8090. To open
Swagger (`/docs`) and raw `/metrics` on 127.0.0.1:8000 and :8001 while debugging:

```bash
docker compose -f docker-compose.yml -f docker-compose.debug.yml up -d backend notification
docker compose up -d backend notification      # closes them again
```

The frontend runs outside Docker, in a second terminal (stop it with Ctrl+C):

```bash
cd frontend
npm run dev
```

### Open

| What | URL | Sign in |
|---|---|---|
| The app | http://localhost:5173 | EMP001 / your admin password, or EMP002–EMP009 / `demo@123` |
| API docs (Swagger) | http://localhost:8000/docs, Notification :8001/docs: only with `docker-compose.debug.yml` (see below) | – |
| RabbitMQ | http://localhost:15672 | `RABBITMQ_USER` / `RABBITMQ_PASSWORD` from `.env` |
| Grafana | http://localhost:3000 | not needed to view; `admin` + `GRAFANA_ADMIN_PASSWORD` to edit |
| API gateway (what the app calls) | http://localhost:8090 | – |
| Gateway dashboard (Traefik) and its raw metrics | http://localhost:8081/dashboard/, http://localhost:8081/metrics | – |
| Prometheus | http://localhost:9090 | – |
| CV screening (what to watch) | [docs/cv-screening.md → Watching it](../docs/cv-screening.md#watching-it) | – |
| Raw metrics | http://localhost:8000/metrics: only with `docker-compose.debug.yml` | – |
| Loki (API only; browse logs in Grafana) | http://localhost:3100/ready | – |
| Tempo (API only; browse traces in Grafana) | http://localhost:3200/ready | – |

### Everyday commands (from the repo root)

| Task | Command |
|---|---|
| Follow the backend's logs (Ctrl+C stops following) | `docker compose logs -f backend` |
| Apply backend code changes | `docker compose up -d --build backend` |
| …if `ps` still shows the old container | `docker compose up -d --force-recreate backend` |
| Apply `.env` changes | `docker compose up -d` |
| Stop everything (data is kept) | `docker compose down` |
| Stop and delete Prometheus/Grafana data | `docker compose down -v` |

The backend in Docker doesn't reload on save like `uvicorn --reload`; rebuild it after
changing Python code.

**Run only one backend.** Don't also start uvicorn locally: both want port 8000 and both
would deliver the same outbox events. To run it locally for a while:
`docker compose stop backend`, start uvicorn, and later `docker compose start backend`.

### When something doesn't work

| Symptom | Likely cause |
|---|---|
| Backend `unhealthy` or restarting | MySQL not running, or a wrong `BACKEND_DATABASE_URL`: read `docker compose logs backend` |
| "port is already allocated" | Something else uses the port (often a local uvicorn on 8000): stop it, `docker compose up -d` again |
| The app loads, every request fails | The backend isn't running: `docker compose ps` |
| Grafana shows "No data" | Wait ~30 s after starting (Prometheus reads every 15 s) and use the app to make traffic |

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
            └─ /api → localhost:8090 ──▶ gateway container ──▶ backend container :8000
                                     (since the gateway's step 5, backend publishes no port)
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
docker compose up -d --force-recreate backend   # if `ps` shows the old container still running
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

Open http://localhost:8000/metrics (with the debug override, see "Running it yourself") to see the raw text Prometheus reads:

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
curl localhost:8000/metrics                         # what Prometheus reads (needs docker-compose.debug.yml)
curl -X POST localhost:9090/-/reload                # re-read prometheus.yml after editing it
```

---

## Step 4 – Grafana and the first dashboard

### What Grafana is (and isn't)

Grafana **stores no metrics**. It asks Prometheus (and, in later steps, Loki and Tempo)
and draws the answers. Each panel is one or more queries plus how to show them.

```
browser ──▶ Grafana :3000 ──PromQL──▶ prometheus:9090 ──▶ numbers ──▶ Grafana draws the panel
```

`access: proxy` means Grafana's **server** runs the queries; your browser never talks to
Prometheus directly, so Prometheus doesn't need to be reachable from outside.

### Provisioning: dashboards as files

Everything Grafana needs is created from files when it starts, instead of by clicking:

```
observability/grafana/
├─ provisioning/
│  ├─ datasources/datasources.yaml   → "Prometheus" data source, uid "prometheus"
│  └─ dashboards/dashboards.yaml     → "load every JSON file from /var/lib/grafana/dashboards"
└─ dashboards/
   └─ recruitment-backend.json       → the dashboard itself
```

Why: the setup is in git, reviewed like code, identical on every machine, and rebuilt
exactly if Grafana's data is lost. The compose file mounts these folders read-only into
the container.

**Editing a dashboard:** sign in as `admin` (password: `GRAFANA_ADMIN_PASSWORD` in the
root `.env`), change panels in the UI, then **Export → Export as JSON** and save it over
`recruitment-backend.json`. Grafana re-reads the folder every 30 s. Without that copy
back, UI changes live only in Grafana's own database (the `grafana-data` volume).

Anyone can **view** dashboards without signing in (anonymous Viewer role). That's
convenient for learning on your machine; on a shared server you'd turn it off.

### The dashboard: http://localhost:3000

| Section | Panels | Questions it answers |
|---|---|---|
| **Overview (RED)** | Up, Req/s, 5xx errors, 4xx share, p95 latency, In progress | Is it up? How busy? Failing? Slow? |
| **Traffic** | Requests/s by route, by status code | Which endpoints are used; what's failing |
| **Latency** | p50/p95/p99, p95 by route | How slow is the slow tail; which route is slowest |
| **Business** | Job status changes, Outbox events, Outbox deliveries | Jobs moving through the workflow; is the event outbox healthy |
| **Process** | Memory, CPU | Is the backend running out of resources |

- **The Route filter** at the top is a *variable*: its values come from
  `label_values(http_requests_total, route)`, and every query includes `route=~"$route"`.
  Pick one route to see only its traffic and latency.
- **`$__rate_interval`**: Grafana's choice of window for `rate()`, at least 4 scrapes
  wide. A window that's too short gives gaps; too long smooths spikes away.
- **Thresholds** colour the stat panels: e.g. 5xx turns orange at 1% and red at 5%.
- **`or vector(0)`** makes the error panel show 0% instead of "No data" while there
  have been no errors.

### Reading the numbers

- **Increase shows decimals** (1.23 jobs approved): `increase()` estimates from samples
  15 s apart and extrapolates to the window's edges. Over longer windows it's close to
  the real count. Metrics are for trends; exact counts come from the database.
- **Series that start at 0**: a labelled counter only exists after its first `.inc()`,
  so Prometheus would first see it at 1 and `increase()` would miss that first event.
  That's why `app/core/metrics.py` creates the known job transitions and outbox outcomes
  at start-up with value 0.
- **Counters reset on restart**: rebuilding the backend sets them back to 0; `rate()`
  and `increase()` handle that, raw values don't.

### Try it

1. Open http://localhost:3000. The home page is the Recruitment backend dashboard.
2. Use the app (open jobs, submit one) and watch the panels move (refresh: 10 s).
3. Pick a route in the **Route** filter.
4. Click a panel title → **Edit** (after signing in) to see its PromQL query.
5. **Explore** (compass icon) runs PromQL ad hoc, like Prometheus' own UI.

---

## Step 5 – OpenTelemetry Collector and logs in Loki

### Why logs need a store

Until now, logs lived only in `docker compose logs`: one container at a time, lost when the
container is removed, and only searchable with grep. With several services you need one
place that keeps every service's logs, can be searched by field, and sits next to the
metrics in Grafana. That's **Loki**. The **OpenTelemetry Collector** is the post office in
between.

### The flow

```
 backend container
 ┌──────────────────────────────────────────────────────────────────────┐
 │ logger.info("Job %s …", extra={...})                                  │
 │        │                                                              │
 │   root logger ──┬─▶ stdout handler → JSON line → docker compose logs   │  (still there)
 │                 └─▶ OtlpLogHandler (app/core/telemetry.py)             │
 │                        Python LogRecord → OTel LogRecord               │
 │                        → BatchLogRecordProcessor (waits ≤ a few s)     │
 │                        → OTLPLogExporter: POST /v1/logs (protobuf)     │
 └──────────────────────────────┬───────────────────────────────────────┘
                                ▼  http://otel-collector:4318
 otel-collector  receivers: otlp → processors: memory_limiter, batch → exporters: otlphttp/loki, debug
                                ▼  http://loki:3100/otlp
 loki            stores lines in streams (by label), compressed, 7 days
                                ▲  LogQL
 grafana         "Logs (Loki)" section of the dashboard, and Explore
```

### OpenTelemetry in four words: API, SDK, OTLP, Collector

| Piece | What it is | Here |
|---|---|---|
| **API** | What code calls to produce telemetry | Python's own `logging` (OTel plugs in as a handler) |
| **SDK** | Turns calls into records, batches them, hands them to an exporter | `LoggerProvider`, `BatchLogRecordProcessor` |
| **OTLP** | The standard wire format (protobuf over HTTP or gRPC) | `OTLPLogExporter` → `:4318/v1/logs` |
| **Collector** | A separate program: receive → process → export | `otel-collector` container |

The same four pieces carry traces in step 6. **Vendor-neutral:** services only know "send
OTLP to the collector". Changing where data goes (Loki today, a cloud service tomorrow) is
a collector config change, with no code changes in any service.

### What a log line becomes

A Python record is translated field by field (`OtlpLogHandler` in `app/core/telemetry.py`):

| Python | OTel log record | In Loki |
|---|---|---|
| `getMessage()` | body | the line: `GET /api/v1/jobs 200 225.1ms` |
| `levelname` (WARNING) | severity (WARN, number 13) | `detected_level="WARN"` |
| `extra={...}` + request_id, employee_id | attributes | **structured metadata** next to the line |
| `service.name`, `deployment.environment.name` | resource (who sent it) | **labels** `service_name`, `deployment_environment_name` |
| exception | `exception.type`, `exception.stacktrace` attributes | structured metadata |

The handler is a small subclass of OTel's: it drops attributes whose value is `None`
(OTel attributes can't be empty) and adds `request_id`/`employee_id` with the same
`RequestContextFilter` the JSON logs use.

### Loki: labels, structured metadata, the line

Loki's trick for staying cheap: it **indexes only labels**, not the text.

- **Labels** (`service_name`, `deployment_environment_name`, `service_instance_id`) pick the
  **stream**. Every label combination is one stream, so labels must have few values, like
  Prometheus labels. (`service_instance_id` is a new id each time the backend starts: one
  new stream per restart, which is fine.)
- **Structured metadata** (`request_id`, `employee_id`, `status`, `job_code`, …) is stored
  next to each line, not indexed, and can still be filtered on. Perfect for values that are
  unique per request.
- **The line** is the message itself.

A query first picks streams by label (fast, via the index), then scans only those lines.

### LogQL

```logql
{service_name="recruitment-backend"}                                  # stream selector: all lines of the service
{service_name="recruitment-backend"} |= "JOB-2026-0011"               # line filter: message contains the text
{service_name="recruitment-backend"} != "/health"                     # line filter: message doesn't contain it
{service_name="recruitment-backend"} | detected_level="WARN"          # field filter on the level
{service_name="recruitment-backend"} | request_id="c8c77d7b…"         # field filter: one request
{service_name="recruitment-backend"} | employee_id="EMP002" | status>=400   # combine; numeric compare
sum by (detected_level) (count_over_time({service_name="recruitment-backend"}[5m]))  # lines per level: a metric from logs
```

**Line filter vs field filter**: `|= "x"` searches only the message text; `| field="x"`
checks structured metadata. A request id is metadata, not in the message, so `|=` doesn't
find it. That's why the dashboard has two boxes: *Message contains* (line filter) and
*Request id* (field filter).

### The Collector's config (`observability/otel-collector.yaml`)

- **receivers** `otlp`: listens on 4317 (gRPC) and 4318 (HTTP).
- **processors**: `memory_limiter` refuses data before running out of memory; `batch` groups
  records into fewer requests.
- **exporters**: `otlphttp/loki` → `http://loki:3100/otlp`; `debug` prints a summary of each
  batch to the collector's own output (`docker compose logs otel-collector`).
- **pipelines**: `logs: otlp → [memory_limiter, batch] → [otlphttp/loki, debug]`.
- Its own metrics are on `:8888`, and Prometheus reads them (job `otel-collector`).

### Is it working? Three places to look

```promql
otelcol_receiver_accepted_log_records_total        # received from the services
otelcol_exporter_sent_log_records_total            # sent on, per exporter (loki, debug)
otelcol_exporter_send_failed_log_records_total     # failed: Loki down or rejecting
```

- `docker compose logs otel-collector`: the `debug` exporter's summaries and any errors.
- `curl localhost:3100/ready` → `ready`; `curl localhost:3100/loki/api/v1/labels` lists labels.
- If the collector is down, the backend keeps working: the batch processor drops records
  after retrying, and the stdout JSON logs are unaffected.

### Settings

| Setting | Default | In Docker |
|---|---|---|
| `OTEL_ENABLED` | `false` (tests and local runs send nothing) | `true` |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `http://localhost:4318` | `http://otel-collector:4318` |
| `ENVIRONMENT` | `development` | `docker` (becomes `deployment_environment_name`) |

To send logs from a backend running locally (uvicorn), set `OTEL_ENABLED=true` in
`recruitment-backend/.env`: the collector's port 4318 is published on your machine.

### Try it

1. Use the app, or make an error: sign in with a wrong password.
2. Grafana dashboard → **Logs (Loki)** section at the bottom: lines per level, warnings and
   errors, all logs. Expand a line to see its fields.
3. Copy an `X-Request-ID` from the browser's Network tab into **Request id**.
4. **Explore** → data source **Loki** → try the LogQL above. **Drilldown → Logs** groups
   lines by level and pattern without writing queries.

---

## Step 6 – Traces in Tempo

### What a trace adds

- **Metrics** say `POST /jobs/{job_id}/hold` has a p95 of 70 ms.
- **Logs** say the hold happened, who did it and the response status.
- **A trace** shows **where the 70 ms went** inside that one request.

A real trace from this app, holding job JOB-2026-0011:

```
POST /api/v1/jobs/{job_id}/hold ............................ 63.8 ms   ← one span per request (FastAPI)
├─ SELECT user_sessions  0.8 ms                                          ← auth middleware: session valid?
├─ SELECT users / actions / resources / user_role_mappings / role_permissions   ← permission check
├─ job.hold ............................................... 36.5 ms   ← our span (@traced in JobService)
│    attributes: job.id=21, job.code=JOB-2026-0011, job.version=1
│    event: job.status_changed {from_status: PUBLISHED, to_status: ON_HOLD}
│  ├─ SELECT jobs … FOR UPDATE   1.6 ms                                  ← one span per SQL query
│  ├─ SELECT job_selection_criteria / job_resume_criteria / job_statuses / …
│  ├─ INSERT outbox_events       1.7 ms
│  └─ UPDATE jobs                1.9 ms
└─ SELECT selection_criteria ×3, …                                       ← building the response
```

That last line is a real finding: `selection_criteria` is loaded once per criterion while
the response is built (the "N+1 queries" pattern). Only a trace shows that.

### The words

| Word | Meaning |
|---|---|
| **Trace** | Everything that happened for one request; all its spans share one **trace id** (32 hex characters). |
| **Span** | One step: a name, a start, a duration, a parent. |
| **Parent / child** | `job.hold` is a child of the request span; the SQL spans are children of `job.hold`. That makes the tree. |
| **Root span** | The first span, with no parent: here, the HTTP request. |
| **Span kind** | SERVER (we answered a request), CLIENT (we called something, e.g. the database), INTERNAL (our own step). |
| **Attributes** | Key/values on a span: `job.code`, `http.route`, `db.query.text`. |
| **Events** | Timestamped marks inside a span: `job.status_changed`; an error records an `exception` event. |
| **Status** | OK, or ERROR (e.g. a failed submit: the span is red and holds the exception). |

### How the spans are made

| Spans | Made by | Code |
|---|---|---|
| One per HTTP request | OTel's FastAPI instrumentation | `FastAPIInstrumentor.instrument_app(...)` in `instrument_app()` |
| One per SQL query | SQLAlchemy events, our own hooks | `instrument_engine()` in `app/core/telemetry.py` |
| Job operations | our decorator | `@traced("job.publish")` on `JobService` methods |
| Job details + status event | `record_job_event()` | `set_span_attributes(...)`, `add_event("job.status_changed")` |
| Outbox deliveries | the dispatcher | `outbox.dispatch` → `outbox.deliver <event type>` |

How does a SQL query know its parent? The current span is kept in a **context variable**,
exactly like the request id from step 1. Starting a span makes it current; anything started
inside it, even in the thread pool, becomes its child.

Why our own SQL hooks? OTel's SQLAlchemy instrumentation doesn't support SQLAlchemy 2.1 yet
(it silently does nothing). `instrument_engine()` does the same job in about 30 lines:
`before_cursor_execute` starts a span, `after_cursor_execute` ends it, `handle_error` marks
it failed. The SQL text keeps its placeholders (`%(job_id)s`), never the values.

### Sampling: which traces to keep

The outbox loop checks for events every 2 s. Each check is one SQL query with no request
around it, so it would become its own one-span trace: about 43,000 a day, all the same.

The **sampler** (`SkipBackgroundQueries` inside `ParentBased`) decides when a trace
starts:

- a trace that would **start** with a database query (CLIENT span, no parent) is dropped
- everything else is kept
- a span inside an existing trace follows its parent, so queries made during a request are
  always kept

The dispatcher also starts an `outbox.dispatch` span only when there are events, so real
deliveries are traced.

Production systems usually sample by percentage (e.g. keep 10% of traces) or keep all slow
or failed ones. This app keeps everything except the background checks, which is right for
learning.

### Where traces go

```
backend: BatchSpanProcessor → OTLPSpanExporter ── POST :4318/v1/traces ──▶ otel-collector
otel-collector: traces pipeline  otlp → memory_limiter → batch → otlp/tempo ── gRPC :4317 ──▶ tempo
tempo: WAL → blocks (Parquet files) on the tempo-data volume, 7 days   ◀── Grafana (TraceQL)
```

The same Collector, a second pipeline. The backend didn't learn about Tempo: it only sends
OTLP to the collector, like its logs.

### TraceQL

```traceql
{resource.service.name="recruitment-backend"}                                # all traces of the service
{resource.service.name="recruitment-backend" && kind=server && duration > 100ms}   # slow requests
{name="job.publish"}                                                          # traces with a publish
{span.job.code="JOB-2026-0011"}                                               # everything that touched one job
{status=error}                                                                # traces with a failed span
{name=~"SELECT.*" && duration > 10ms}                                         # slow queries
```

`resource.` = attributes of the sender, `span.` = attributes of a span; `name`, `kind`,
`duration`, `status` are built in.

### Try it

1. Use the app: open a job, put a published one on hold, try to submit an incomplete draft.
2. Grafana dashboard → **Traces (Tempo)** at the bottom: *Recent requests* and *Job
   operations*. Click a trace id.
3. In the trace view, the bars show when each span started and how long it took. Click a
   span to see its attributes and events; a failed submit shows the exception.
4. **Explore** → **Tempo** → *Search* or *TraceQL*, e.g. `{span.job.code="JOB-2026-0011"}`.

In step 7 every log line gets its trace id, so you can jump from a log line to its trace
and back.

---

## Step 7 – Connecting the three signals

### Why connect them

Each signal answers one question well; an investigation needs all three, in this order:

1. **Metrics** notice *that* something is wrong: "p99 latency jumped at 11:44".
2. **Traces** show *where* in one slow request the time went: "45 ms in job.hold".
3. **Logs** say *what* happened there: "Job JOB-2026-0011: PUBLISHED -> ON_HOLD, by EMP002".

Without links you copy timestamps between three tools and guess. With them you click. The
glue is one value: the **trace id**.

```
           exemplar (trace_id on a histogram bucket)
 metrics ─────────────────────────────────────────▶ trace (Tempo)
                                                    │  ▲
                        "Logs for this span"        │  │ "View trace" (trace_id field)
                    (query Loki by trace_id)        ▼  │
                                                    logs (Loki)
```

### 1. The trace id on every log line

- **Logs sent to Loki over OTLP** already carried it: OTel's log handler attaches the current
  span to each record, and Loki stores `trace_id` and `span_id` as structured metadata.
- **The JSON lines on stdout** now carry it too: `JsonFormatter` reads the current span
  (`app/core/logging_config.py`):

```json
{"message": "Job JOB-2026-0011 v1: PUBLISHED -> ON_HOLD", "request_id": "step7-hold",
 "trace_id": "b251a335d66606f438eaf74caff118c4", "span_id": "fdd6e6c76ca428b7", ...}
```

`request_id` and `trace_id` look alike but differ: the request id is ours (one per HTTP
request, readable, returned to the caller); the trace id is OTel's (one per trace, which
can cover more than one request or service).

### 2. Exemplars: from a chart to a trace

A histogram only stores counts per bucket, so a slow point on the latency chart can't say
*which* request was slow. An **exemplar** fixes that: when a request is observed, its bucket
also remembers the trace id of a recent request that landed there.

```python
# app/core/metrics.py – observe_request()
HTTP_DURATION.labels(method, route).observe(duration_seconds, exemplar={"trace_id": "8b8979a6…"})
```

On `/metrics` it appears after the bucket, in the **OpenMetrics** format:

```
http_request_duration_seconds_bucket{le="0.05",method="GET",route="/jobs"} 12.0 # {trace_id="8b8979a6…"} 0.0424 1793945089.86
```

What makes it work end to end:

| Where | What |
|---|---|
| `metrics_endpoint()` | Answers in OpenMetrics when Prometheus asks for it (its `Accept` header); the classic text format has no exemplars |
| `docker-compose.yml` | Prometheus runs with `--enable-feature=exemplar-storage` |
| Prometheus data source | `exemplarTraceIdDestinations`: a `trace_id` opens that trace in Tempo |
| Latency panels | `"exemplar": true` on their queries: they draw the exemplars as dots |

Only traces that were kept (sampled) are used as exemplars, so every dot opens a real trace.

### 3. From a trace to its logs, and back

Both links are set in `observability/grafana/provisioning/datasources/datasources.yaml`:

- **Tempo → Loki** (`tracesToLogsV2`): every span gets a **Logs for this span** button, which
  runs `{service_name="recruitment-backend"} | trace_id="<this trace>"` in Loki, a minute
  either side of the span.
- **Loki → Tempo** (`derivedFields`): a log line's `trace_id` field becomes a **View trace**
  link.

(In that file `$$` means a literal `$`: Grafana would otherwise treat `${...}` as an
environment variable.)

### 4. Following an event across the outbox

So far a request's trace ended when the response was sent. The outbox dispatcher delivered
its events a moment later, in a separate trace, so "what did this request cause?" had no
answer. Now:

1. `record_event()` (`app/events/outbox.py`) writes the current trace context into the event
   envelope, as the standard W3C header:
   `"trace_context": {"traceparent": "00-b251a335…-fdd6e6c7…-01"}`
   (version – trace id – parent span id – flags; `01` = sampled).
2. The dispatcher reads it back (`propagate.extract`) and starts the `outbox.deliver …` span
   **inside that trace**, with a *link* to its own dispatch run.

The hold trace now contains the request, `job.hold`, its SQL, and, about a second later,
`outbox.deliver job.status_changed` and everything the observers did. The dispatcher's log
line for the event carries the same trace id, so it shows up under "Logs for this span"
too.

This is exactly how a trace will cross services later: the envelope (or a RabbitMQ message
header) carries `traceparent`, and the receiving service continues the trace.

### Try it: one investigation, start to finish

1. Dashboard → **Latency percentiles**: hover a dot (exemplar) → **Query with Tempo**.
2. In the trace, find the slow span. Click it → **Logs for this span**.
3. In the logs, expand a line → **View trace** brings you back.
4. Or start from a problem: **Warnings and errors** panel → expand a line → **View trace**.

---

## Questions and answers

### Step 1 – logging

**How does a log record travel from `logger.info(...)` to the JSON line?**

1. **Level check.** `app.services.job.states` has no level of its own, so it uses its
   parents' up to the root (`LOG_LEVEL`). A `logger.debug(...)` below that stops here and
   costs almost nothing.
2. **A LogRecord is made**: message template, arguments, time, file, line, logger name, and
   each `extra` key as an attribute (`record.job_code`).
3. **It travels up the tree** looking for handlers: `app.services.job.states` →
   `app.services.job` → `app.services` → `app` → root. Only the root has one (modules never
   add handlers), which is why one `setup_logging()` covers everything.
4. **The handler's filter** (`RequestContextFilter`) adds `request_id` and `employee_id`
   from the context variables.
5. **The formatter** (`JsonFormatter`) joins template and arguments (`getMessage()`),
   builds a dict of standard fields + request fields + extras + traceback, and dumps JSON.
6. **The handler writes** one line to stdout, which Docker collects.

**Why do context variables work when many requests run at the same time?**
Uvicorn runs many requests on **one thread**, switching between them while they wait on the
database or network, so a thread-local value would be shared. A `ContextVar` belongs to the
**asyncio task**, and each request runs in its own task, so each sees only its own value.
`set()` affects only the current request; `reset()` in `finally` restores it.
Synchronous endpoints run in a thread pool, and Starlette **copies** the context into that
thread, so services deep in the code still see the id. Copies flow down, not back up: the
employee id set inside `AuthMiddleware` is reset before the outer middleware logs, which is
why `RequestInfo` is a mutable object both can see. The outbox loop runs outside any
request, so its lines correctly have no `request_id`.

**Why must the request-log middleware be the outermost layer?**
The last `add_middleware` call wraps everything else:
`RequestLog → CORS → BodySizeLimit → Auth → route`. Outermost, it sees responses that never
reach a route (401 from Auth, 413 from the body limit, CORS preflights), sets the request id
before anything else logs, measures the full duration and adds `X-Request-ID` to every
response. One gap: Starlette's own error middleware sits outside it, so an unhandled crash
is logged (status 500) but its response lacks the `X-Request-ID` header.

**Why `%s` arguments instead of f-strings in log calls?**

1. *Lazy*: the text is only built if the record passes the level check; an f-string is
   always built.
2. *Grouping*: the template (`"Job %s v%s: %s -> %s"`) is the same for every job, so tools
   can group lines by it.
3. *Safety*: if turning an argument into text fails, logging reports it instead of
   crashing your code. (Linters flag f-strings in log calls: Ruff `G004`.)

**What should be logged, and at which level?**

| Level | Use for | Examples |
|---|---|---|
| DEBUG | Details while developing, off in production | which state handled an action, health checks |
| INFO | Normal business events and state changes | job submitted/approved, email sent, one line per request |
| WARNING | Odd but handled | outbox event retried, stale event ignored, 4xx |
| ERROR | Failed, needs a look | gave up after retries, provider down, unhandled exception |
| CRITICAL | Service can't work | database unreachable at start-up |

Log once, where the error is handled (not at every layer). Log ids (`job_code`,
`candidate_id`, `request_id`), not content (CV text, transcripts, phone numbers, emails;
mask them if needed). Use a stable `event` field. Logs aren't the audit trail (that's the
database) and aren't metrics (counts belong in Prometheus). Across services, pass the
request id (later the trace id) in message headers.

**Why aren't request and response bodies logged?**

1. *Secrets*: sign-in bodies hold passwords; refresh responses hold tokens.
2. *Personal data*: CVs, salaries and transcripts would be copied into a system with weaker
   access control and longer retention (privacy laws such as India's DPDP Act and the GDPR
   expect minimal, deletable personal data).
3. *Size and cost*: JD uploads are up to 5 MB, lists return hundreds of rows.
4. *Performance*: logging a body means buffering it in memory, which breaks streaming.
5. *Log injection*: bodies are user-controlled text.

Safer ways to debug: ids and outcomes in `extra` fields, validation errors by field name
(without values), traces (step 6), and the request id to find the request and read the
data in the database. If needed, a development-only switch can log redacted JSON bodies at
DEBUG for 4xx/5xx responses only.

### Step 2 – Docker

**How do the database user and password reach the app?**

| Backend runs… | File | URL | MySQL user |
|---|---|---|---|
| Locally (uvicorn) | `recruitment-backend/.env` → `DATABASE_URL` | `root@localhost` | `root` |
| In Docker | repo-root `.env` → `BACKEND_DATABASE_URL` | `hr_app@host.docker.internal` | `hr_app` |

`docker compose` fills `${BACKEND_DATABASE_URL}` from the root `.env` into the container's
`DATABASE_URL`. pydantic-settings reads environment variables before `.env` files, so it
overrides the `root@localhost` value from `recruitment-backend/.env`. The password was
generated randomly and is only in the git-ignored root `.env`.

**Why can't the container use `root`, and why `hr_app`?**
A MySQL account is a user **plus where it connects from**. `'root'@'localhost'` only accepts
connections from your machine itself; a container looks like another computer.
`'hr_app'@'%'` accepts any address, and `GRANT ALL ON hr_db.*` limits it to `hr_db`: it
can't touch other databases or create users. This is **least privilege**: if the app is
tricked into running SQL or its password leaks, only `hr_db` is at risk. With microservices
it becomes one database user per service, which enforces "each service owns its data".

- Tests still run locally as `root`, because they create `hr_db_test`, which `hr_app` may not.
- `%` means MySQL's port must not be reachable from your network (Windows' firewall blocks
  it by default).
- To change the password: `ALTER USER 'hr_app'@'%' IDENTIFIED BY '...';`, edit the root
  `.env`, then `docker compose up -d` (a plain `restart` keeps the old value).

**What is a network in Docker Compose?**
A private virtual switch for containers. Compose creates `hr-recruitment_observability`
(address range `172.22.0.0/16`) and plugs in every service that lists it. It gives:

1. *Name lookup*: Docker's DNS turns service names into addresses, so Prometheus reads
   `http://backend:8000/metrics`. Container IPs change on restart; names don't.
2. *Isolation*: only containers on the network reach each other's ports.
3. *Addresses*: requests from your machine arrive through the gateway, which is why logs
   show `client_ip: 172.22.0.1`.

| Need | How |
|---|---|
| Container → container | service name on a shared network (`backend:8000`) |
| Your machine → container | `ports:` (e.g. the gateway's `"8090:80"`) |
| Container → your machine | `host.docker.internal` |

A container can join several networks to separate tiers (e.g. only the gateway on a
`public` network, the database only on a `data` network). Explore with
`docker network ls` and `docker network inspect hr-recruitment_observability`.

### Step 4 – Grafana

**How does Grafana turn a panel's query into a graph?**

```
browser                Grafana server                         Prometheus
open dashboard ──▶ for each panel:
                    1. fill in variables: $route, $__rate_interval, time range
                    2. choose the step (one point every N s) from the time range
                       and the panel's width (about one point per pixel, never
                       less than the 15 s scrape interval)
                    3. GET /api/v1/query_range?query=…&start&end&step ──▶ evaluates the
                                                                         query at every step
                    4. ◀── series: labels + [(time, value), …] ◀──────────┘
                    5. turn them into data frames, apply units and thresholds
draw panel ◀──── 6. send frames to the browser; the panel type (time series, stat) draws them
```

Stat panels use an *instant* query: one value at "now" instead of a range.

**Why does Grafana never talk to Prometheus from the browser?**
The data source uses `access: proxy`: the **Grafana server** runs every query. So
Prometheus (which has no login of its own) needn't be reachable from outside, data source
credentials stay on the server, there are no browser CORS problems, and Grafana's own
permissions decide who may query what. Alerts (later) also run on the server, with no
browser open.

**What does provisioning do when Grafana starts?**

1. Reads `provisioning/datasources/*.yaml` and creates or updates each data source in its
   own database (the `grafana-data` volume), matched by `uid`. `editable: false` blocks
   changes in the UI.
2. Reads `provisioning/dashboards/*.yaml`: each *provider* points at a folder. Grafana loads
   every JSON file there into its database, marks them as provisioned, and re-checks the
   folder every `updateIntervalSeconds` (30 s); a changed file replaces the stored copy.
3. `disableDeletion: true` stops the dashboards being deleted in the UI.

**What happens if I edit a provisioned dashboard in the UI?**
With `allowUiUpdates: true`, saving works, but the change goes into Grafana's database, not
into the JSON file. The file stays the source of truth: when it changes, it overwrites
your UI edit, and a fresh Grafana (or `docker compose down -v`) never had your edit. To keep
a change: **Export → Export as JSON**, save over
`observability/grafana/dashboards/recruitment-backend.json`, and commit it.

**How do `rate()`'s window and `$__rate_interval` change what a chart shows?**
`rate(x[w])` = how much the counter grew over the last `w`, divided by the seconds: the
**average** per-second rate over that window, at every point on the chart.

| Window | Effect |
|---|---|
| Too short (under 2 scrapes, e.g. `[15s]`) | Fewer than 2 samples: gaps and "No data" |
| Short (`[1m]`) | Shows spikes, jumpy |
| Long (`[1h]`) | Smooth, slow to react, hides short spikes |

The window should also be at least the chart's step, or samples between points are never
looked at. `$__rate_interval` does this for you: it's the larger of 4 × the scrape interval
(here 60 s) and the step plus one scrape interval. Zoomed in (last 15 minutes) it's about
1 minute; zoomed out to 7 days it grows to many minutes, so the chart stays correct as you
zoom.

**Why does `increase()` give decimals, and why is that fine?**
`increase(x[w])` is `rate(x[w]) × w`. Samples are 15 s apart and rarely sit exactly on the
window's edges, so Prometheus scales what it saw up to the whole window: a +1 seen over 45 s
of a 60 s window becomes 1 × 60 / 45 = 1.33. It also only sees values at scrape times.
Metrics are for **trends, rates and alerts**, where ±0.3 doesn't matter; exact counts come
from the database (job history) or logs. Longer windows get closer to whole numbers.

**How does the Route filter (a dashboard variable) work?**
It's defined under `templating` in the dashboard JSON:

1. When the dashboard loads (and when the time range changes) Grafana runs
   `label_values(http_requests_total, route)` against Prometheus; the result is the list
   in the dropdown.
2. `multi` allows several values and `includeAll` adds "All". The choice is kept in the URL
   (`var-route=…`), so a link shows the same view.
3. Before running a panel's query, Grafana replaces `$route`. One value is inserted escaped
   for a regex. Several become `(/jobs|/users/\{employee_id\})`, and "All" becomes
   `allValue`, `.*`.
4. Queries use `route=~"$route"` (`=~` means "matches the regex"), so every panel follows
   the filter.

**How would I add a panel, e.g. "candidates shortlisted per hour"?**

1. **Count it in code**, where shortlisting happens:
   ```python
   CANDIDATES_SHORTLISTED = Counter(
       "candidates_shortlisted_total", "Candidates shortlisted from their resumes.", ["source"])
   for source in ("auto", "manual"):          # start at 0 so the first one is seen
       CANDIDATES_SHORTLISTED.labels(source)
   CANDIDATES_SHORTLISTED.labels("auto").inc()
   ```
   Keep labels small: a `source` is fine; a candidate id is not (a `job_code` label is fine
   only while jobs number in the hundreds).
2. **Rebuild** the backend and check the metric appears at `/metrics`.
3. **Add the panel**: sign in → dashboard → **Edit → Add → Visualization** → data source
   Prometheus → query `sum by (source) (increase(candidates_shortlisted_total[1h]))`. Under
   **Query options** set *Min interval* to `1h`, so each point is one hour. Choose
   *Bar chart* or *Time series* with bars, set the unit to "none", and add a title and
   description.
4. **Save**, then **Export as JSON** into the dashboard file, and commit.

When shortlisting moves to the Screening service, that service exposes its own `/metrics`
and gets its own scrape job in `prometheus.yml`; the panel stays the same.

### Putting it together

**How do logging, Prometheus and Grafana work together? (Example: one job being published)**

Priya (EMP002) clicks **Publish** on job `JOB-2026-0011` (id 21). One click produces three
kinds of records, and each tool handles a different one.

```
 click Publish
     │  POST /api/v1/jobs/21/publish
     ▼
 ┌─ backend container ─────────────────────────────────────────────────────────────┐
 │ RequestLogMiddleware   request_id = c8c77d…, timer starts, in_progress +1        │
 │ AuthMiddleware         token ok → employee_id = EMP002                           │
 │ route → JobService.publish → ApprovedState.publish → change_status(PUBLISHED)    │
 │   └─ record_job_event():                                                         │
 │        ① outbox row            (event for other services / observers)            │
 │        ② counter +1  ──────────────▶ kept in memory ◀── Prometheus reads /metrics │
 │        ③ log line    ──▶ stdout                              every 15 s          │
 │ RequestLogMiddleware   ④ HTTP metrics + ⑤ request log line (200, 98 ms)           │
 │ outbox loop (≈40 ms later) ⑥ delivers the event, logs it, delivered +1           │
 └──────────────┬──────────────────────────────────────────────▲──────────────────┘
                │ logs (stdout)                                  │ GET /metrics
                ▼                                                │
     docker compose logs backend                   Prometheus: stores (time, value)
     (step 5: → Loki → Grafana)                                  ▲
                                                                 │ PromQL every 10 s
                                                   Grafana: "Job status changes" panel
```

**1. The code that runs, in order**

| # | Where | Code | Produces |
|---|---|---|---|
| a | `app/core/request_logging.py` | `RequestLogMiddleware.__call__` | request id `c8c77d…` in a context variable; `http_requests_in_progress` +1; timer |
| b | `app/core/auth_middleware.py` → `app/core/context.py` | `request_context(claims["sub"], …)` | `employee_id = EMP002` for every log line of this request |
| c | `app/routes/job/job.py` | `publish()` → `JobService.publish()` | starts the transaction |
| d | `app/services/job/states.py` | `ApprovedState.publish()` → `ctx.change_status(PUBLISHED)` | the status changes |
| e | same file | `record_job_event()` | the three records below |

`record_job_event()` is the one place every status change passes through:

```python
def record_job_event(db, job, before, reason=None):
    record_event(db, JobEventType.STATUS_CHANGED, ...)               # ① outbox: for other services
    JOB_STATUS_CHANGES.labels(before or "NEW", job.status.code).inc()  # ② metric: a number
    logger.info("Job %s v%s: %s -> %s", job.job_code, job.version,   # ③ log: the details
                before or "new", job.status.code,
                extra={"event": "job_status_changed", "job_code": job.job_code, ...})
```

Then, when the response is sent, the middleware's `finally` block runs:

```python
observe_request(info.method, route_template(scope), status, duration)   # ④ HTTP metrics
self._log(info, scope, status, duration * 1000)                         # ⑤ request log line
```

**2. Logging: the story of this one event**

`logger.info(...)` → `RequestContextFilter` adds `request_id` and `employee_id` →
`JsonFormatter` → one line on stdout → Docker keeps it. The three real lines from this
click:

```json
{"logger": "app.services.job.states", "message": "Job JOB-2026-0011 v1: APPROVED -> PUBLISHED",
 "request_id": "c8c77d7b…", "employee_id": "EMP002", "event": "job_status_changed",
 "job_code": "JOB-2026-0011", "from_status": "APPROVED", "to_status": "PUBLISHED"}
{"logger": "app.events.dispatcher", "message": "Event job.status_changed ae1e5be3…: {... 'to_status': 'PUBLISHED', 'changed_by': 'EMP002' ...}"}
{"logger": "app.request", "message": "POST /api/v1/jobs/21/publish 200 98.0ms",
 "request_id": "c8c77d7b…", "employee_id": "EMP002", "status": 200, "duration_ms": 98.0}
```

The first and third share `request_id`, so you know they're the same click. The second has
none, because the outbox loop runs in the background, outside the request.

Logs answer: **what happened to this job, who did it, when, and did the request succeed?**

**3. Prometheus: the count, not the story**

`JOB_STATUS_CHANGES.labels("APPROVED", "PUBLISHED").inc()` only changes a number in the
backend's memory, from 0 to 1. Nothing is sent anywhere. Within 15 s, Prometheus (told by
`observability/prometheus.yml` to read `backend:8000/metrics`) fetches the page, which now
contains:

```
job_status_changes_total{from_status="APPROVED",to_status="PUBLISHED"} 1.0
http_requests_total{method="POST",route="/jobs/{job_id}/publish",status_code="200"} 1.0
http_request_duration_seconds_bucket{method="POST",route="/jobs/{job_id}/publish",le="0.1"} 1.0
```

It stores each as `(time, value)`: 0 at the previous read, 1 at this one. The metric has
**no job code and no user**, on purpose (labels must stay few). It can't tell you *which*
job; it tells you *how many*, over any period, cheaply.

Prometheus answers: **how many jobs were published per hour/day, is that changing, is
publishing slow or failing?**

**4. Grafana: the picture**

Grafana stores nothing. Every 10 s the dashboard's panels send their PromQL to
Prometheus (data source from `provisioning/datasources/datasources.yaml`, panels from
`dashboards/recruitment-backend.json`):

| Panel | Query | Shows after this click |
|---|---|---|
| Job status changes | `sum by (to_status) (increase(job_status_changes_total[$__rate_interval]))` | a PUBLISHED bar of about 1 |
| Requests per second by route | `sum by (route) (rate(http_requests_total{route=~"$route"}[$__rate_interval]))` | a blip on `/jobs/{job_id}/publish` |
| p95 latency by route | `histogram_quantile(0.95, sum by (le, route) (rate(http_request_duration_seconds_bucket…)))` | about 0.1 s for publish |
| Outbox deliveries | `sum by (outcome) (rate(outbox_deliveries_total[$__rate_interval]))` | a blip on `delivered` |

Grafana answers: **what does it look like over time, at a glance?**

**5. How they relate**

| | Logs | Prometheus metrics | Grafana |
|---|---|---|---|
| What it holds | one line per event, all the details | numbers over time, no details | nothing (it draws) |
| This click | "JOB-2026-0011 APPROVED → PUBLISHED by EMP002, request c8c77d…" | `job_status_changes_total{APPROVED→PUBLISHED}` 0 → 1 | a bar on the chart |
| Good for | "what happened to *this* job?" | "how many, how fast, trending?" | seeing it, alerting (later) |
| Travels by | app writes to stdout (push) | Prometheus reads `/metrics` (pull) | Grafana queries Prometheus |
| Code | `logging_config.py`, `request_logging.py`, `logger.info` in `states.py` | `metrics.py`, `.inc()` in `states.py`, `prometheus.yml` | `provisioning/*.yaml`, dashboard JSON |

The same event is written twice, once as a log line and once as a counter, because each
serves a different question. Neither reads the other: Prometheus never reads logs, and logs
never feed metrics. A typical investigation uses both: Grafana shows "publish errors
jumped at 10:05" (metrics), and the logs from 10:05 show which jobs and which error.

Since steps 5–7 the picture is complete: logs also go to Loki (searchable in Grafana next
to the charts), the request is traced in Tempo, and all three share the trace id, so you
can jump from the latency chart to the trace of a slow request, and from the trace to its
log lines and back. The job's outbox event is delivered inside the same trace.

**6. Every file involved**

| File | Role |
|---|---|
| `app/main.py` | wiring: `setup_logging()`, `add_middleware(RequestLogMiddleware)`, `add_route("/metrics")`, `register_collectors()` |
| `app/core/logging_config.py` | how lines look (JSON) and where they go (stdout) |
| `app/core/context.py` | request id and employee id for the current request |
| `app/core/request_logging.py` | per request: id, log line, HTTP metrics |
| `app/core/metrics.py` | the metric definitions and the `/metrics` page |
| `app/services/job/states.py` | `record_job_event()`: outbox + counter + log for every status change |
| `app/events/dispatcher.py` | delivers outbox events; counts and logs deliveries |
| `observability/prometheus.yml` | tells Prometheus to read `backend:8000/metrics` every 15 s |
| `observability/grafana/provisioning/…` | connects Grafana to Prometheus; loads the dashboard |
| `observability/grafana/dashboards/recruitment-backend.json` | the panels and their queries |
| `docker-compose.yml` | runs backend, Prometheus and Grafana on one network |

**Where and how does Prometheus store the (time, value) samples?**

In its own **time-series database (TSDB)**: plain files in the container's `/prometheus`
folder. That folder is the named volume `prometheus-data` (see `docker-compose.yml`), so it
lives on Docker's disk (inside Docker Desktop's Linux VM, not in the repo) and survives
container restarts. `docker compose down -v` deletes it.

*What one stored series looks like.* A **series** is a metric name plus one exact set of
labels. Prometheus adds `job` and `instance` (which target it read) to the labels from the
app. Each series is a list of samples, each sample being a timestamp (milliseconds) and a
float:

```
series: job_status_changes_total{from_status="APPROVED", to_status="PUBLISHED",
                                 job="recruitment-backend", instance="backend:8000",
                                 service="recruitment-backend"}
samples (one per scrape, 15 s apart):
  1793758552907 → 1     (07:45:52)
  1793758567903 → 1     (07:46:07)
  1793758582905 → 1     (07:46:22)
  …
```

The value is the counter's total at that moment, not "what happened since last time":
`rate()` and `increase()` work out the change by comparing samples. To see raw samples,
query with a range and no function, e.g. `job_status_changes_total[2m]` in the Prometheus
UI's *Table* tab.

*The folder layout* (`docker compose exec prometheus ls -la /prometheus`):

```
/prometheus
├─ wal/                        write-ahead log: every new sample is appended here first
│  ├─ 00000000                 (so nothing is lost if Prometheus crashes)
│  └─ 00000001
├─ chunks_head/                recent samples, compressed, being filled (the "head")
├─ 01M6J205MHM2XN50PTBMH4XX1W/ a finished block: about 2 hours of data, never changed again
│  ├─ meta.json                its time range and counts
│  ├─ index                    label → series lookup (find series by labels quickly)
│  ├─ chunks/000001            the compressed samples
│  └─ tombstones               deletions waiting to be applied
└─ lock, queries.active
```

*The lifecycle of a sample:*

1. **Scrape.** Every 15 s, Prometheus reads `/metrics` and gets one value per series.
2. **WAL.** Each sample is appended to the write-ahead log on disk. If Prometheus restarts,
   it replays the WAL to rebuild what was in memory.
3. **Head (memory).** The last ~2 hours are kept in memory, compressed into *chunks* of up
   to 120 samples per series. Recent queries are answered from here.
4. **Block.** Every 2 hours the head is written out as an immutable block folder (named by a
   ULID, a sortable id). Its `meta.json` here said: 731 series, 39,176 samples, 194 KiB.
5. **Compaction.** In the background, small blocks are merged into bigger ones (2 h → 6 h →
   …), which makes the index smaller and queries faster.
6. **Retention.** Blocks older than `--storage.tsdb.retention.time=7d` are deleted as a
   whole folder.

*Why it's small and fast.* Samples come at regular intervals, and values often barely
change, so Prometheus stores only the **differences** (delta-of-delta for timestamps, XOR
for values). That's about 1–2 bytes per sample instead of 16: 39,176 samples took about
106 KB of chunks. The `index` works like a book's index: from `to_status="PUBLISHED"` it
finds the matching series ids directly, without scanning everything.

*Commands to explore:*

```bash
docker compose exec prometheus ls -la /prometheus                    # the folders
docker compose exec prometheus du -sh /prometheus                    # total size
docker compose exec prometheus promtool tsdb list -r /prometheus     # blocks: time range, samples, size
curl localhost:9090/api/v1/status/tsdb                               # series in memory, top labels
```

(In Git Bash, prefix `MSYS_NO_PATHCONV=1` to commands that contain `/prometheus`, or Git Bash
rewrites the path to a Windows one.) The UI's **Status → TSDB Status** shows the same,
including which metrics and labels have the most series: the place to spot a
cardinality problem.

## The API gateway in the three signals

Since the gateway (Traefik, see [gateway/README.md](../gateway/README.md)), every request from
the browser passes through it first, and it reports like a service:

| Signal | From the gateway | Where |
|---|---|---|
| Metrics | `traefik_*`: requests, durations, bytes per entry point, router and service; servers up | Prometheus job `gateway`; Grafana dashboard **API gateway** |
| Logs | one access-log line per request, over OTLP | Loki, `{service_name="gateway"}` |
| Traces | the first spans of every request; the services' spans join them | Tempo, `{resource.service.name="gateway"}` |

So a trace now starts at the gateway, not at the service, and "Logs for this span" in Tempo
shows the gateway's line and the service's together (the query now covers every
`service_name`, not only `recruitment-backend`).

For one request followed through all of it, from the click to the SQL query, see
[docs/how-a-request-travels.md](../docs/how-a-request-travels.md).

