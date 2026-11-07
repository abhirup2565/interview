# How a request travels

One click, followed from the browser to the database and back, with every stop it makes and
what each stop leaves behind in the logs, metrics and traces. The example is real: an HR
recruiter (EMP005) opening **Incoming mails**, right after the Notification service had restarted.

```
Browser (localhost:5173)
  │  GET /api/notification/v1/inbound-emails?skip=0&limit=25
  │  Authorization: Bearer <access token>
  ▼
Vite dev server ── proxy: /api/* ──▶ localhost:8090
  ▼
GATEWAY (Traefik, container "gateway", 172.30.0.10)                        gateway/
  1 router         PathPrefix(/api/notification/) → router "notification"
  2 rate limit     a token from this IP's bucket (429 if none left)
  3 headers        security headers added to the answer on its way out
  4 body limit     reads the body; over 1 MiB → 413
  5 path rewrite   /api/notification/v1/... → /api/v1/...
  6 trace          starts the trace, adds traceparent; X-Forwarded-For = the client
  7 service        http://notification:8000 (only if its health check passes, else 503)
  ▼
NOTIFICATION (uvicorn :8000, no port on your machine)                      notification-backend/
  8 client IP      X-Forwarded-For is believed: it comes from 172.30.0.10
  9 request log    request id (taken from X-Request-ID or new), timer starts
 10 trace          continues the gateway's trace (traceparent)
 11 sign-in        token: kid → Recruitment's public key (cached JWKS), RS256, iss, expiry
 12 permission     "INBOUND_EMAIL:READ" in the token's perms, else 403
 13 the route      SQL on notification_db
  ▼
answer: JSON, X-Request-ID ─▶ gateway adds headers, writes the access log ─▶ browser
```

## The stops, one by one

### Browser and Vite

The frontend calls relative URLs (`/api/notification/v1/...`). In development, Vite's proxy
(`frontend/vite.config.ts`) forwards everything under `/api` to the gateway, so the browser
sees one origin and no CORS is involved. The access token comes from the axios interceptor
(`frontend/src/services/api/client.ts`). On a 401 it refreshes the token once and retries, and
gateway errors (429, 413, 502–504) become readable messages.

### The gateway

[gateway/README.md](../gateway/README.md) explains each part. In order:

| | What happens | If it fails |
|---|---|---|
| Router | the path's prefix picks the service | no match → **404** (e.g. `/docs`, `/metrics`) |
| `api-rate-limit` / `signin-rate-limit` | a token per request from this IP's bucket | **429** + `Retry-After` |
| `security-headers` | `nosniff`, `DENY`, CSP, `no-store`, no `Server` | – |
| `*-body-limit` | whole body read first | **413** |
| `*-prefix` | `/api/notification/v1/x` → `/api/v1/x` | – |
| tracing | trace starts, `traceparent` sent on | – |
| load balancer | to a server passing its health check | none healthy → **503**; no answer → **502** |

The gateway drops any `X-Forwarded-For` the browser sent and writes the address it sees.

### The service

Both API services have the same layers (`app/main.py`), outermost first:

| Layer | Where | Does |
|---|---|---|
| uvicorn proxy headers | `FORWARDED_ALLOW_IPS=172.30.0.10` | the real client into `request.client`, only from the gateway |
| `RequestLogMiddleware` | `app/core/request_logging.py` | request id, one log line at the end, HTTP metrics |
| CORS | – | not needed through the gateway (same origin); kept for direct calls |
| `BodySizeLimitMiddleware` | `app/core/body_limit.py` | its own size limit, in case the gateway is skipped |
| `AuthMiddleware` | `app/core/auth_middleware.py` | the token, else **401** |
| OpenTelemetry | `app/core/telemetry.py` | a span for the request and each SQL query |
| the route | `app/routes/...` | permission check (**403**), then the work |

**Checking the token is different in each service.** Recruitment holds the private key and
checks the session row too: a signed-out session is refused at once. Notification has only the
public key, fetched from `http://backend:8000/.well-known/jwks.json`, and can't see sessions:
a signed-out token keeps working there until it expires (15 minutes).

## What it leaves behind

The same request in each signal. **The trace id joins them all**:

**Trace** (Tempo, trace `12b1b856...`):

```
+0.0 ms  62.8 ms  gateway               GET
+0.1 ms  62.3 ms  gateway               ReverseProxy
+5.7 ms  56.6 ms  notification-backend  GET /api/v1/inbound-emails
+56.1 ms  1.1 ms  notification-backend    SELECT inbound_emails   (the page)
+58.7 ms  2.2 ms  notification-backend    SELECT inbound_emails   (the total)
```

**Logs** (Loki: `{service_name=~".+"} | trace_id="12b1b856..."`):

| service_name | line |
|---|---|
| notification-backend | `Fetched 1 token key(s) from http://backend:8000/.well-known/jwks.json` |
| notification-backend | `GET /api/v1/inbound-emails 200 58.9ms`, with `client_ip 172.30.0.128`, `employee_id EMP005`, `request_id 9da08efc...` |
| gateway | the access log: `DownstreamStatus 200`, `Duration 62.6 ms`, `OriginDuration 62.4 ms`, `Overhead 0.24 ms`, `downstream_X-Request-Id 9da08efc...` |

Reading them together:

- **The gateway cost 0.24 ms** (`Overhead`), and the service's 56.6 ms is nearly all of it.
- **Most of the 50 ms before the first SQL query was the key fetch.** This was the first
  request after Notification restarted, so it had no public key yet. The next requests use the
  cached key and take a few ms. The fetch has no span of its own (plain `urllib`, not traced),
  but its log line carries the trace id. That's how you find it.
- **`client_ip` is the browser's address, not the gateway's**, because the service believed the
  gateway's `X-Forwarded-For`.

**Metrics** (Prometheus):

- `traefik_router_requests_total{router="notification@file", code="200"}`: at the gateway
- `http_requests_total{route="/inbound-emails", status_code="200"}`: in Notification
- `http_request_duration_seconds` and `traefik_service_request_duration_seconds`: the same
  request timed from inside and from outside

## When it goes wrong: who answered?

The status alone doesn't say who answered. The access log does: **`OriginStatus` 0 means the
gateway answered itself**, and the service never saw the request.

| Status | `OriginStatus` | Who | Usually |
|---|---|---|---|
| 404, text body | 0 | gateway | the path has no router (a typo, or an internal path) |
| 429 | 0 | gateway | rate limit; see `RouterName` for which |
| 413 | 0 | gateway | body over the router's limit |
| 502 / 503 | 0 | gateway | service down or failing its health check |
| 401 | 401 | service | no token, expired, wrong key, or (Recruitment) signed-out session |
| 403 | 403 | service | signed in, but the role lacks the permission |
| 404, JSON body | 404 | service | the route exists, the record doesn't |
| 500 | 500 | service | a bug: open the trace from the access log line |

## The only way in

The API services publish no port on your machine any more: `http://localhost:8000` and `:8001`
don't answer. Everything from outside goes through the gateway on `:8090`. Inside Docker, the
services still reach each other by name: Prometheus reads `backend:8000/metrics`, and
Notification fetches `backend:8000/.well-known/jwks.json`.

To reach a service directly while debugging (Swagger, raw metrics):

```bash
docker compose -f docker-compose.yml -f docker-compose.debug.yml up -d backend notification   # opens 127.0.0.1:8000 and :8001
docker compose up -d backend notification                                                       # closes them again
```

Direct requests skip everything the gateway does: limits, headers, the gateway's span and access
log line.

Still published, for the tools (Grafana 3000, Prometheus 9090, RabbitMQ 15672 and 5672, Loki
3100, Tempo 3200, the collector 4317/4318): these are a local learning setup's
conveniences, not part of the app's way in.
