# Messaging between services (RabbitMQ)

How the services tell each other what happened, without calling each other. Built for
candidate intake: the Notification service reads application mails, Recruitment creates
the candidates.

## The idea: events, not calls

Each service owns its own data. When something happens it records an **event**
("resume.received", "application.status_changed"). Other services react to the events they
care about and keep their own copies of what they need, so none of them waits for another
to answer.

```
 Notification                       RabbitMQ                          Recruitment
 ────────────                       ────────                          ───────────
 mail read → outbox row ──publish──▶ exchange hr.events ──route──▶ queue recruitment.events
            (same transaction                (topic: by event type)        │
             as its own data)                                              ▼
                                                                   worker: handle, ack
```

## The pieces

| Piece | What it is | Here |
|---|---|---|
| **Exchange** | Where messages are sent. Stores nothing; routes copies to bound queues. | `hr.events`, type *topic* |
| **Routing key** | The label used for routing. | The event type, e.g. `resume.received` |
| **Queue** | Stores messages until a consumer acknowledges them. One per service. | `recruitment.events` |
| **Binding** | "Send messages with this key to this queue." | One per event type the service handles |
| **Quorum queue** | A durable, replicated queue that also counts failed deliveries. | All our queues |
| **Dead-letter queue** | Where a message goes after failing too often, for a person to inspect. | `recruitment.events.dead` |
| **Worker** | A separate process that consumes the service's queue. | `python -m app.worker`, container `recruitment-worker` |

The exchanges and queues are declared by code (`app/messaging/topology.py`) every time a
service starts, so every environment has the same setup.

## Sending safely: the transactional outbox

The classic bug: save to the database, then publish to RabbitMQ, and crash in between. The
event is lost. Or publish first, then the database save fails: an event for something that
never happened.

The fix, already used for jobs:

1. In the **same transaction** as the change, insert the event into the `outbox_events` table.
   Both are committed together, or neither.
2. The **outbox dispatcher** (every 2 s) hands pending rows to its observers. One of them is
   `RabbitMqPublisher` (`app/messaging/publisher.py`).
3. The publisher uses **publisher confirms**: `basic_publish` returns only once RabbitMQ has
   stored the message. If it fails, the row stays PENDING and is retried.

Result: every event is published **at least once**. Messages are *persistent* (written to
disk), carry the event id as `message_id`, and the W3C `traceparent` header, so the
consumer continues the same trace.

An event nobody subscribed to (e.g. `job.status_changed` today) is dropped by the
exchange. That's normal publish/subscribe.

## Receiving safely: the inbox and acknowledgements

"At least once" means a message can arrive twice (a retry after a lost acknowledgement, a
worker restart). The consumer (`app/messaging/consumer.py`) makes that harmless:

```
message ─▶ "consume <type>" span (continues the sender's trace)
            BEGIN
              INSERT processed_events (event_id)   ← already there? a repeat: skip, ack
              handler(db, envelope)                ← e.g. create the candidate
            COMMIT
          ─▶ ack: RabbitMQ deletes the message
```

- **Ack after commit.** If the worker dies between the two, the message comes back, and the
  inbox row makes the second run a no-op.
- **Failure → nack with requeue.** The message goes back on the queue and the quorum queue
  counts the failure. After `MESSAGING_DELIVERY_LIMIT` (5) failures it moves to
  `recruitment.events.dead`.
- **Handlers** are listed in `app/messaging/handlers.py`: `{"resume.received": handle_resume_received}`.
  The queue is bound only to those event types.

## Why a separate worker process

The API answers HTTP requests; the worker consumes messages. Same code and image, different
command. A slow or failing message never holds up a web request, and each can be restarted
or scaled on its own. The worker serves its own metrics on port 9101.

## Settings

| Setting | Default | In Docker |
|---|---|---|
| `MESSAGING_ENABLED` | `false` (tests and local runs publish nothing) | `true` |
| `RABBITMQ_URL` | `amqp://guest:guest@localhost:5672/%2F` | user and password from the root `.env` |
| `EVENTS_EXCHANGE` | `hr.events` | |
| `MESSAGING_QUEUE` | `recruitment.events` | |
| `MESSAGING_DELIVERY_LIMIT` | `5` | |
| `WORKER_METRICS_PORT` | `9101` | |

## Watching it

- **RabbitMQ UI**: http://localhost:15672 (user `RABBITMQ_USER`, password `RABBITMQ_PASSWORD`
  from the root `.env`): *Exchanges → hr.events*, *Queues → recruitment.events* (messages
  ready / unacknowledged) and `recruitment.events.dead`.
- **Metrics**: `messages_published_total{event_type}` (API), `messages_consumed_total{event_type,outcome}`
  (worker), and RabbitMQ's own (`rabbitmq_queue_messages_ready`, ...).
- **Traces**: `publish <type>` (producer) → `consume <type>` (consumer) in the same trace.
- **Logs**: the worker logs as `service_name="recruitment-worker"`.

## Files and storage

Documents (JDs, and soon CVs) stay on local disk for now, in `recruitment-backend/storage`.
The API, the worker and the Notification service all mount that same folder, so a CV saved by
Notification is readable by Recruitment under the key the event carries. This works only
while everything runs on one machine. `S3DocumentStorage`
(`app/services/documents/s3_storage.py`) is ready for when object storage is added: set
`DOCUMENT_STORAGE_BACKEND=s3` and the `S3_*` settings. (MinIO's Docker images are no longer
published, so a different S3-compatible store, or a cloud bucket, will be picked then.)

## The Notification service (`notification-backend/`)

The second service. Today it is a skeleton with the same plumbing as Recruitment; step 3 adds
reading application mails, and later it sends emails to candidates.

| | Recruitment | Notification |
|---|---|---|
| API (through the gateway) | http://localhost:8090/api/recruitment/v1 | http://localhost:8090/api/notification/v1 |
| Worker | `recruitment-worker` | `notification-worker` |
| Database | `hr_db`, user `hr_app` | `notification_db`, user `notif_app` (may use only that database) |
| Queue | `recruitment.events` (+ `.dead`) | `notification.events` (+ `.dead`) |
| Logs / traces | `service_name="recruitment-backend"` / `recruitment-worker` | `notification-backend` / `notification-worker` |

**Each service owns its data.** Notification can't read `hr_db`, and Recruitment can't read
`notification_db`. They share only events (RabbitMQ) and, for now, the documents folder.

**Shared code is copied, not imported.** `app/core` (logging, metrics, telemetry, responses),
`app/events` (outbox) and `app/messaging` started as copies of Recruitment's, so each service
can be built, deployed and changed on its own. When the copies start to drift, they can move
into a small shared library package.

**Sign-in.** Notification doesn't issue tokens. Recruitment signs them with its private key
(RS256), and Notification checks them with Recruitment's public key, fetched from
`http://backend:8000/.well-known/jwks.json` and cached (see "Step 4" in
[gateway/README.md](../gateway/README.md)). Notification holds no secret. It can't see Recruitment's
sessions table, so a signed-out session's token keeps working here until it expires (15 minutes).

## The Screening service (`screening-backend/`)

The third service: it reads each new application's CV against the job's resume criteria (see
[cv-screening.md](cv-screening.md)). Built from the same copied plumbing.

| Event | From → to | Queue |
|---|---|---|
| `application.received` | Recruitment → Screening | `screening.events` |
| `screening.completed` | Screening → Recruitment | `recruitment.events` |

Its worker runs a second thread next to the consumer: the **screener**, which picks up PENDING
screenings. The message handler only queues the screening, so a slow or refused AI call never
holds a RabbitMQ message: retrying is the screener's job (a row with `next_attempt_at`).

Database `screening_db` (user `screen_app`), worker `screening-worker`, logs and traces as
`screening-backend` / `screening-worker`.

## Running Notification on your machine

**Running it on your machine** (outside Docker): `notification-backend/.env` (git-ignored) points
at `notification_db` as root, and `AUTH_JWKS_URL` at Recruitment on `localhost:8000`. Tests use `notification_db_test`:

```bash
cd notification-backend
venv\Scripts\activate
pytest
```

## The comms_and_voice service (`comms-and-voice-backend/`)

The fourth service: screening calls with candidates, and their transcripts (see
[voice-calls.md](voice-calls.md)). Screening also analyses the calls.

| Event | From → to | Queue |
|---|---|---|
| `invitation.created` | comms_and_voice → Notification | `notification.events` |
| `invitation.emailed`, `invitation.email_failed` | Notification → comms_and_voice | `comms_and_voice.events` |
| `call.completed` | comms_and_voice → Screening | `screening.events` |
| `call_analysis.completed` | Screening → Recruitment | `recruitment.events` |

Database `comms_db` (user `comms_app`), worker `comms-and-voice-worker` (Notification's replies,
and expiring invitations every minute), logs and traces as `comms-and-voice` / `comms-and-voice-worker`.
