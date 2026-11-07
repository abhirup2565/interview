# API gateway (Traefik)

One address for the whole system. The browser only talks to the gateway; the gateway decides,
from the start of the path, which service gets the request.

```
Browser ─▶ Vite dev server :5173 ─▶ gateway (Traefik) :8090
                                       /api/recruitment/v1/...   ─▶ backend:8000        as /api/v1/...
                                       /api/notification/v1/...  ─▶ notification:8000   as /api/v1/...
                                       anything else             ─▶ 404 (stays internal)
```

| | |
|---|---|
| Gateway | http://localhost:8090 |
| Dashboard (routers, services, health) | http://localhost:8081/dashboard/ (this machine only) |
| Image | `traefik:v3.7.16` (released 20 Oct 2026) |
| Start / restart | `docker compose up -d gateway` / `docker compose restart gateway` |

**Port 8090, not 8080:** on this machine a Windows service (`ApplicationWebServer.exe`)
already listens on 8080. With both on 8080, `localhost` reached Traefik but `127.0.0.1`
reached that program, so the gateway moved.

## Step 1: routing

### The two files

| File | Traefik calls it | Read | Holds |
|---|---|---|---|
| `traefik.yml` | static configuration | once, at start-up (restart to change) | entry points (ports), the dashboard, where routes come from, logging |
| `dynamic.yml` | dynamic configuration | whenever it changes (but see below) | routers, middlewares, services |

### How one request is handled

`GET http://localhost:8090/api/notification/v1/inbound-emails?status=REJECTED`

1. **Entry point** `web` (port 80 in the container, 8090 on your machine) receives it.
2. **Routers** are checked: `notification` has the rule ``PathPrefix(`/api/notification/`)``, which matches.
   (When several match, the longest rule wins.)
3. **Middleware** `notification-prefix` rewrites the path to `/api/v1/inbound-emails`. The
   query string and headers, including `Authorization`, pass through unchanged.
4. **Service** `notification` sends it to `http://notification:8000`: the container's name on
   the Docker network. Traefik also adds `X-Forwarded-For`, `X-Forwarded-Host`,
   `X-Forwarded-Proto` and `X-Replaced-Path` (the original path).
5. The answer goes back to the browser as it is.

The services don't know about the prefixes: each still serves `/api/v1/...`. From your machine
you reach them only through the gateway (step 5 closed ports 8000 and 8001).

### Health checks

Each service in `dynamic.yml` has a `healthCheck` (`/api/v1/health` every 10 s). A server that
fails it gets no more requests until it passes again; with only one server per service, that
means the gateway answers `503` instead of waiting on a broken container. The dashboard shows
each server as UP or DOWN. (Docker's own health check of the gateway calls `traefik
healthcheck --ping`.)

### Why routes are in a file, not Docker labels

Traefik can also read routes from labels on each container, by watching the Docker socket. We
use a file because:

- all routes are in one place you can read top to bottom;
- access to the Docker socket is access to all of Docker (start any container, mount any
  folder), which a gateway shouldn't need.

Labels suit setups where services come and go often; a handful of fixed services fits a file.

### `aliasHeadersStrategy: delete`

Some servers treat `X_Forwarded_For` and `X-Forwarded-For` as the same header. A client could
send the underscore version to fake a header the gateway sets. Traefik 3.7 warns until you choose
what to do; we drop such headers on both entry points.

### Check it yourself

```bash
curl -i http://localhost:8090/api/recruitment/v1/health      # 200, from Recruitment
curl -i http://localhost:8090/api/notification/v1/health     # 200, from Notification
curl -i http://localhost:8090/api/recruitment/v1/jobs        # 401 from Recruitment: routed, no token
curl -i http://localhost:8090/metrics                        # 404 from Traefik: not routed
curl -s http://localhost:8081/api/http/routers               # what Traefik has loaded
```

**Editing `dynamic.yml` on this machine:** Traefik is meant to notice a saved change by itself
(`watch: true`), but on Docker Desktop for Windows the file-change events from your D: drive
don't reach the container: it sees the new content but isn't told it changed. So after an edit:

```bash
docker compose restart gateway
```

A mistake in the file shows up in `docker compose logs gateway`, and that router or middleware
is missing from the dashboard.

### The frontend

- `VITE_API_BASE_URL` defaults to `/api/recruitment/v1`, and `VITE_NOTIFICATION_API_BASE_URL` to `/api/notification/v1`.
- The Vite proxy sends all of `/api` to the gateway; it no longer knows about services.
- **Restart `npm run dev`** after pulling this change: Vite reads its proxy only at start-up.

Sign-in, token refresh, uploads and downloads all go through the gateway unchanged; a
service's 401 or 403 reaches the browser as before.

## Step 2: gateway rules (middlewares)

A **middleware** sits between a router and its service, and can change the request, change the
answer, or answer itself without bothering the service. A router lists them in order:

```
recruitment-signin:  signin-rate-limit → api-common → recruitment-body-limit → recruitment-prefix → backend
recruitment:                             api-common → recruitment-body-limit → recruitment-prefix → backend
notification:                            api-common → notification-body-limit → notification-prefix → notification

api-common = chain of  api-rate-limit → security-headers
```

A `chain` is a middleware made of others, so the shared ones are listed once.

### Rate limits: a token bucket per client IP

Each client IP gets a bucket holding `burst` tokens. Every request takes one. The bucket refills
at `average` per `period`. With no token left, the gateway answers **429 Too Many Requests**
with `Retry-After` (seconds to wait), and the service never sees the request.

| Middleware | Where | Bucket | Meaning |
|---|---|---|---|
| `api-rate-limit` | every route | burst 100, refill 50/s | stops a runaway script, never a person |
| `signin-rate-limit` | `POST .../auth/signin` only | burst 5, refill 5/min | 5 tries at once, then 1 every 12 s: guessing passwords becomes very slow |

Sign-in has its own router (`recruitment-signin`), because a middleware applies to a whole
router. Its rule is longer than `recruitment`'s, and the longest matching rule wins.

Worth knowing:

- **Locally, everyone is one IP.** Requests from your machine reach Docker from one address,
  so all your tabs, and curl, share the buckets. On a server, each real client has its own.
- **The buckets live in Traefik's memory.** A restart empties them, and two gateways would each
  count separately (Traefik can keep them in Redis for that).
- **This doesn't replace locking an account after failed passwords.** That is per account
  and belongs to Recruitment; the gateway only sees IPs.

### Security headers

Added to every answer the services give:

| Header | Tells the browser |
|---|---|
| `X-Content-Type-Options: nosniff` | use the `Content-Type` as given; never guess (a "JSON" answer can't be run as a script) |
| `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'` | no other page may show this in a frame (clickjacking) |
| `Content-Security-Policy: default-src 'none'` | an API answer may load nothing: it's data, not a page |
| `Referrer-Policy: no-referrer` | don't tell other sites which of our URLs a link came from |
| `Cache-Control: no-store` | don't keep answers (personal data, CVs) in any cache |
| `Server` removed | don't advertise that uvicorn runs behind us |

These are for the **API's** answers. The frontend's own page gets its headers from wherever it's
served (Vite now, a web server later). **HSTS** ("always use HTTPS") comes with HTTPS: sent over
plain http it does nothing.

### Request size: `buffering`

The gateway reads the whole request body before passing it on, and answers **413** if it's over
`maxRequestBodyBytes`:

| Route | Limit | Matches |
|---|---|---|
| Recruitment | 6 MiB | its `MAX_REQUEST_BYTES` (a 5 MB JD plus form fields) |
| Notification | 1 MiB | its `MAX_REQUEST_BYTES` (its API takes no uploads) |

The services keep their own limits as well (they can be reached without the gateway, e.g. in
tests). The gateway's limit means an oversized or very slow upload ties up the gateway, which is
built for that, not a Python worker. The price is that answers are buffered too: a CV download
reaches the browser after the gateway has the whole file, which is fine for files of a few MB.

If you raise `JD_MAX_BYTES` in Recruitment, raise `recruitment-body-limit` too.

### Client IP: who may say who the client is

Behind a gateway, every request to a service comes *from the gateway*. Before this step,
Recruitment's log lines showed `client_ip: 172.22.0.12`: the gateway itself. The gateway knows the
real client and says so in `X-Forwarded-For`, but a client can send that header too, so each
side must decide whom to believe:

1. **Traefik** trusts nobody's `X-Forwarded-For` (no `forwardedHeaders.trustedIPs` on the
   entry point): it drops what the client sent and writes the address it actually sees.
2. **The gateway has a fixed address**, `172.30.0.10`. In `docker-compose.yml` that is
   `x-gateway-ip`, the gateway's `ipv4_address`, and the network's fixed range (other containers
   get `.128` and up, so they can't take `.10`).
3. **Uvicorn** in both API services has `FORWARDED_ALLOW_IPS=172.30.0.10`: it believes
   `X-Forwarded-For` only on requests from that address, and then puts the real client in
   `request.client`, which the request log writes as `client_ip`.

Checked:

| Request | `client_ip` logged |
|---|---|
| through the gateway | `172.30.0.128`: your machine as Docker sees it (correct) |
| through the gateway, with a made-up `X-Forwarded-For: 6.6.6.6` | `172.30.0.128`: Traefik dropped it |
| straight to :8000, with `X-Forwarded-For: 6.6.6.6` | `172.30.0.128`: not from the gateway, so uvicorn ignored it |

Changing the network's address range meant Docker had to rebuild the network once
(`docker compose down` and `up -d`). Volumes and the MySQL data weren't touched.

### Request id

Traefik has no built-in "request id" middleware, and doesn't need one here: each service already
takes the caller's `X-Request-ID` if it's short and plain (letters, digits, `.`, `_`, `-`, at most
64 characters), or makes a new one, writes it in every log line, and sends it back in the answer.
The gateway passes the header through unchanged in both directions. In step 3 the gateway also
starts the trace, so its `trace_id` joins the gateway's access log with the services' logs.

### What the frontend shows

The gateway's own answers (429, 413, 502–504) are plain text, not the services' JSON with a
`message`. `toApiError` in `frontend/src/services/api/client.ts` gives those statuses a readable
message, e.g. *"Too many requests. Wait a minute and try again."* on the sign-in page. A
service's own message, when there is one, still wins.

### Check it yourself

```bash
# security headers on every answer
curl -si http://localhost:8090/api/recruitment/v1/health

# 6 quick wrong sign-ins: 401 ×5, then 429 with Retry-After
for i in 1 2 3 4 5 6; do curl -s -o /dev/null -w "%{http_code} " -X POST -H "Content-Type: application/json" -d '{"employee_id":"NOBODY","password":"x"}' http://localhost:8090/api/recruitment/v1/auth/signin; done

# your request id comes back
curl -si -H "X-Request-ID: my-test-1" http://localhost:8090/api/notification/v1/health | grep -i x-request-id
```

The dashboard's **HTTP → Middlewares** page lists each middleware and the routers that use it.

## Step 3: observability

The gateway sees every request, including the ones it answers itself (429, 413, 502–504) that
no service ever hears about. It now reports all three signals into the stack the services
already use:

```
                ┌─ metrics: GET gateway:8080/metrics ◀── Prometheus (job "gateway") ──▶ Grafana "API gateway"
gateway ────────┼─ traces:  OTLP ─▶ otel-collector ─▶ Tempo
(Traefik)       └─ access log: OTLP ─▶ otel-collector ─▶ Loki  {service_name="gateway"}
```

All three are set in `traefik.yml` (static configuration, so a change needs a restart).

### Metrics

`metrics.prometheus` makes Traefik serve Prometheus' format on its own entry point, `traefik`
(`:8080` in the container; `http://localhost:8081/metrics` from your machine). The main ones:

| Metric | Labels | Answers |
|---|---|---|
| `traefik_entrypoint_requests_total` | `code`, `method` | everything the browser got back, including the gateway's own 429/413 |
| `traefik_router_requests_total` | `router`, `code` | which route: e.g. 429s are all on `recruitment-signin` |
| `traefik_service_request_duration_seconds` | `service`, `le` | how long each service took, measured from the gateway |
| `traefik_entrypoint_request_duration_seconds` | `le` | the whole request as the browser waited for it |
| `traefik_service_server_up` | `service`, `url` | the health check's verdict: 1 up, 0 down |
| `traefik_open_connections` | `entrypoint` | connections open now |

*Gateway vs service numbers.* The service's `http_request_duration_seconds` is its own work;
the gateway's adds the network hop and buffering. A big gap between them points at the
gateway or the network, not the code.

**Grafana → Dashboards → Recruitment → API gateway**
(`observability/grafana/dashboards/gateway.json`): up, requests per second, 5xx share,
refused (429/413) in the chosen time range, p95, servers up; traffic per router and per
status; latency; connections and bytes; the access log; recent and slow traces.

### Traces: they start at the gateway now

The browser sends no trace header, so before this step each trace started inside the service.
Now:

1. Traefik starts the trace (`tracing:`, `sampleRate: 1.0` = every request) and records its
   spans: `GET` for the whole request at the gateway, `ReverseProxy` for the call to the service.
2. It passes the trace on in the **`traceparent`** header (W3C Trace Context:
   `00-<trace id>-<span id>-01`).
3. The service's `FastAPIInstrumentor` reads that header and makes its spans children of the
   gateway's, so it needed no change.

One request from the Candidates page, as Tempo shows it:

```
+0.0 ms  99.0 ms  gateway              GET
+0.2 ms  98.5 ms  gateway              ReverseProxy
+3.3 ms  95.3 ms  recruitment-backend  GET /api/v1/candidates
+58 ms    3.5 ms  recruitment-backend    SELECT user_sessions      (token check)
 ...                                     SELECT ... (permissions)
+94 ms    2.3 ms  recruitment-backend    SELECT jobs
```

The gateway's own share is the gap between its span and the service's: here about 3 ms.

Entry point `traefik` (dashboard, `/ping` every 10 s, Prometheus' scrapes) has
`observability: {tracing: false, accessLogs: false}`, so they don't flood Tempo and Loki.
Traefik's own health checks of the services aren't traced either.

### Access log

`accessLog:` writes one line per request, as OTLP log records to the collector (marked
experimental in Traefik, hence `experimental.otlpLogs: true`). `serviceName: gateway` makes it
`service_name="gateway"` in Loki. Each line has:

- `RouterName`, `ServiceName`, `ServiceURL`: where it went;
- `DownstreamStatus` (what the browser got) and `OriginStatus` (what the service said; `0`
  when the gateway answered itself);
- `Duration`, `OriginDuration`, `Overhead` (nanoseconds): total, the service's part, the gateway's;
- `ClientHost`, `RequestMethod`, `RequestPath`, `request_User-Agent`;
- `request_X-Request-Id` (the client's, if any) and **`downstream_X-Request-Id`** (the id the
  service used and sent back);
- `trace_id`, `span_id`: the access log line, the trace and the service's log lines share one id.

**Headers are dropped by default** (`defaultMode: drop`), so `Authorization` (the token) is never
logged; only `User-Agent` and `X-Request-Id` are kept.

**The path includes the query string**, e.g. `/api/notification/v1/inbound-emails?status=REJECTED`,
and so would a search typed into a list (a candidate's name). The services' own log lines keep
the path only. Traefik can't log the path without the query; dropping `RequestPath` would hide
the path too. **Decision: keep it.** Which page was called is worth more here than keeping
search text out of a local log store. Revisit before real candidate data goes on a server
(drop `RequestPath` and `RequestLine` under `accessLog.fields.names`).

LogQL to try in Grafana → Explore → Loki:

```logql
{service_name="gateway"} | DownstreamStatus="429"                      # refused by a rate limit
{service_name="gateway"} | OriginStatus="0"                            # answered by the gateway itself
{service_name=~".+"} | trace_id="<a trace id>"                         # gateway + service lines of one request
```

### Check it yourself

```bash
curl -s http://localhost:8081/metrics | grep '^traefik_router_requests_total'
curl -si -H "X-Request-ID: my-trace-test" http://localhost:8090/api/recruitment/v1/jobs >/dev/null
# then in Grafana → Explore → Loki:  {service_name="gateway"} |= "my-trace-test"
# open the line, click "View trace": gateway spans first, Recruitment's below them
```

## Step 4: RS256 sign-in (public-key tokens)

### Before: one shared secret

Tokens were signed with **HS256**: an HMAC made with a secret (`SECRET_KEY`). Checking an HS256
signature needs *the same secret*, so Notification had a copy (`AUTH_SECRET_KEY`). Whoever holds
that secret can also *make* tokens: a leak from Notification (or any future service) would let
someone sign in as anyone, with any permissions.

### Now: Recruitment signs, the others only verify

```
Recruitment                                         Notification
  keys/jwt_private.pem ── signs ──▶ token ──────────▶ checks with the public key
  /.well-known/jwks.json  ◀── GET (cached 5 min) ───  RemoteKeySet (app/core/security.py)
     (the public key)        over the Docker network, not through the gateway
```

**RS256** signs with an RSA **private key** and checks with the matching **public key**. The
public key can't make a signature, so it isn't a secret: Recruitment publishes it, and
Notification now holds no secret at all.

| | Where | Secret? |
|---|---|---|
| Private key | `recruitment-backend/keys/jwt_private.pem`, mounted read-only into the `backend` container only | yes, git-ignored and kept out of the image (`.dockerignore`) |
| Public key | `GET http://backend:8000/.well-known/jwks.json` (a **JWK Set**) | no |

Make a key once (it refuses to replace an existing one, because that would sign everyone out):

```bash
cd recruitment-backend
python -m app.core.signing_key
```

Recruitment won't start without it, and its error message names that command.

### What's in a token now

```
header   {"alg": "RS256", "kid": "3S1Adypf...", "typ": "JWT"}
payload  {"sub": "EMP005", "sid": "...", "jti": "...", "type": "access", "perms": [...],
          "iss": "hr-recruitment", "iat": ..., "exp": ...}
```

- **`kid` (key id)** names the public key that checks the token. It is the key's RFC 7638
  thumbprint (a hash of the public key), so a new key gets a new `kid` automatically.
- **`iss` (issuer)** is new: both services accept only `hr-recruitment`.

### How Notification checks a token

1. It reads the `kid` from the header (not trusted yet: it only picks the key).
2. It looks the key up in its cached key set. It fetches the JWKS again when the cache is older
   than 5 minutes or the `kid` is unknown (Recruitment may have a new key), **but at most once
   every 30 s**. Tokens with made-up `kid`s can't make it flood Recruitment.
3. It checks the signature with **RS256 only**, plus `iss`, `type` and expiry.
   - Listing only RS256 blocks the classic attack where a token says `"alg": "HS256"` and is
     signed with the *public* key as an HMAC secret. Recruitment's tests build such a token by
     hand and check that it's refused.
4. **If Recruitment can't be reached, the keys Notification already has stay in use.** Tested:
   with Recruitment stopped, Notification still answered 200.

The fetch runs in a thread, so it never blocks other requests. Metric:
`jwks_fetches_total{outcome="ok"|"failed"}`. Log lines: `jwks_fetched` / `jwks_fetch_failed`.

### Why the JWKS isn't on the gateway

Only services read it, and they're on the Docker network, so the gateway doesn't route it
(`/.well-known/jwks.json` on :8090 → 404). Publishing it there would do no harm, since it's
public, and is the way to go if a service outside this network ever needs it.

### Changing the key later ("rotation")

Because every token names its `kid`, keys can change without signing anyone out:

1. Make a new key, and list **both** public keys in the JWKS.
2. Sign new tokens with the new key. Notification sees an unknown `kid` and fetches the set
   again, while tokens signed with the old key still check out.
3. Once the old tokens have expired (7 days for refresh tokens), drop the old public key.

Today the JWKS serves only the current key. Step 1 needs a list of old public keys added in
`app/core/signing_key.py` (`jwks()`), and Notification's tests already cover picking up a new key.

### What changed for you

- **Everyone had to sign in once.** Old HS256 tokens are refused, the refresh fails too, and the
  app goes to the sign-in page by itself.
- **Not used any more:** `AUTH_SECRET_KEY` in the root `.env`, and `SECRET_KEY` in
  `recruitment-backend/.env` and `notification-backend/.env`. They're ignored and can be deleted.
- **Running Notification on your machine:** `AUTH_JWKS_URL=http://localhost:8000/.well-known/jwks.json`
  (the default), with Recruitment running.

### Check it yourself

```bash
# the public key, as Notification fetches it
docker compose exec notification python -c "import urllib.request; print(urllib.request.urlopen('http://backend:8000/.well-known/jwks.json').read().decode())"
# sign in, then look at the token's header: alg RS256 and the kid
curl -s -X POST -H "Content-Type: application/json" -d '{"employee_id":"EMP005","password":"demo@123"}' \
  http://localhost:8090/api/recruitment/v1/auth/signin | python -c "import sys,json,jwt; print(jwt.get_unverified_header(json.load(sys.stdin)['data']['access_token']))"
docker compose exec notification python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/metrics').read().decode())" | grep jwks_fetches_total
```

## Step 5: the only way in

`backend` and `notification` publish no port any more (no `ports:` in `docker-compose.yml`).
From your machine, `localhost:8000` and `:8001` don't answer, and every API call goes through
the gateway, with its limits, headers, trace and access log. Inside Docker nothing changed:
containers reach each other by name (`backend:8000`), so Prometheus' scrapes and Notification's
key fetch work as before.

**Debugging** (Swagger, raw metrics): `docker-compose.debug.yml` opens the two ports again, on
127.0.0.1 only:

```bash
docker compose -f docker-compose.yml -f docker-compose.debug.yml up -d backend notification
docker compose up -d backend notification     # closes them again
```

Checked: closed ports don't answer; with the override `:8000/docs` and `:8001/metrics` answer
200, and without it they're closed again; the app, sign-in, the token check in Notification,
Prometheus' scrapes and the RabbitMQ consumers all still work.

**The whole path of one request**, from the click to the SQL query and back, with what each stop
logs, counts and traces: [docs/how-a-request-travels.md](../docs/how-a-request-travels.md).
