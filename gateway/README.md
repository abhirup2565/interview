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
| `dynamic.yml` | dynamic configuration | continuously: save and it's live | routers, middlewares, services |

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

The services don't know about the prefixes: each still serves `/api/v1/...`, and you can still
call them directly on 8000 and 8001 while we build (step 5 closes those ports).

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

Try editing `dynamic.yml` (e.g. rename a prefix), save, and call it again: no restart needed.
A mistake in the file shows up in `docker compose logs gateway` and the old routes stay.

### The frontend

- `VITE_API_BASE_URL` defaults to `/api/recruitment/v1`, and `VITE_NOTIFICATION_API_BASE_URL` to `/api/notification/v1`.
- The Vite proxy sends all of `/api` to the gateway; it no longer knows about services.
- **Restart `npm run dev`** after pulling this change: Vite reads its proxy only at start-up.

Sign-in, token refresh, uploads and downloads all go through the gateway unchanged; a
service's 401 or 403 reaches the browser as before.

## Next steps

2. Gateway rules (middlewares): rate-limit sign-in, security headers, request-size limit, client IP and request id.
3. Observability: Traefik metrics, traces that start at the gateway, access logs.
4. RS256 sign-in: Recruitment signs, the others verify with its public key.
5. Close ports 8000 and 8001, so the gateway is the only way in.
