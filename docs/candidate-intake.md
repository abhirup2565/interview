# Candidate intake: applications by email

Candidates apply only by email. The Notification service reads the mailbox, checks each mail,
and forwards valid ones to the Recruitment service, which creates the candidate and the
application (step 4).

## The mail a candidate sends

To the careers mailbox, with a **PDF resume attached** and these lines in the body:

```
job id: JOB-2026-0011
first name: Asha
last name: Rao
phone no: +91 98200 11111
```

The candidate's email is the **sender address**. The parser is forgiving:

- field names in any case, with `:` or `-` after them
- `phone number` or `phone no.` instead of `phone no`
- the job code in lower case
- an HTML-only body
- a reply that quotes an earlier mail: the quoted part is ignored

## The flow

```
Gmail ──IMAP, every 60 s──▶ NOTIFICATION (app/intake/)
   poller.py   unread mails, one trace "mail.receive" each
   parser.py   fields, sender, PDF; every problem collected
   service.py  ├─ problems → inbound_emails row REJECTED, reason          (done)
               └─ valid    → PDF saved as CV/inbound/<random>.pdf
                             inbound_emails row FORWARDED
                             outbox: resume.received        (one transaction)
                                │ RabbitMQ
                                ▼
                RECRUITMENT (step 4): job open? already applied? → candidate + application
                             outbox: application.intake_result
                                │ RabbitMQ
                                ▼
   notification-worker: handle_intake_result → ACCEPTED / DUPLICATE / REJECTED (reason)
```

Checks belong to whoever has the knowledge. Notification checks **the mail itself**: the
fields, the sender, and that the PDF is real and not too large. Recruitment checks **the
business rules**: the job is open, and this person hasn't already applied.

## The checks on a mail

| Check | Rule | Reason shown to HR |
|---|---|---|
| Sender | A valid address in `From` | the sender's email address is missing or invalid |
| `job id` | Like `JOB-2026-0011` | 'job id' must look like JOB-2026-0011 |
| `first name`, `last name` | Letters (spaces, hyphens, apostrophes allowed), up to 100 | 'first name' must be letters only… |
| `phone no` | 7 to 15 digits; `+`, spaces, `-`, `( )`, `.` allowed; stored as `+919820011111` | 'phone no' must be a phone number with 7 to 15 digits |
| Resume | An attachment that **really** is a PDF: its first bytes are `%PDF-`, whatever its name | no PDF resume is attached / … named or labelled PDF but isn't a real PDF |
| Size | At most `CV_MAX_BYTES` (5 MB) | the PDF is larger than 5 MB |

All problems of one mail are listed together, so the candidate can fix everything at once.

## What HR sees: `inbound_emails`

Every mail gets a row, good or bad, so "I sent my CV, why isn't it there?" has an answer.

| Status | Meaning |
|---|---|
| `REJECTED` | The mail itself was invalid (reason above), or Recruitment refused it (e.g. the job isn't open) |
| `FORWARDED` | Valid; sent to Recruitment, waiting for its answer |
| `ACCEPTED` | Recruitment created the application (`candidate_id`, `application_id` are set) |
| `DUPLICATE` | This candidate had already applied to this job |

`message_id` (the mail's `Message-ID` header) is unique, so a mail read twice is recorded once.

**API** (Notification; through the gateway as `/api/notification/v1/...`, Swagger with `docker-compose.debug.yml` at http://localhost:8001/docs):

- `GET /api/v1/inbound-emails?status=&job_code=&search=&skip=&limit=`
- `GET /api/v1/inbound-emails/{id}`

## Permissions across services

Who may read inbound mails is managed in Recruitment, like every permission: the
`INBOUND_EMAIL` resource on the role screens. By default ADMIN has full rights and
HR_RECRUITER can read. But Notification can't read Recruitment's database. So:

1. Resources owned by other services are listed in `TOKEN_RESOURCES` (`recruitment-backend/app/core/rbac.py`).
2. At sign-in and refresh, Recruitment puts the user's permissions **on those resources only**
   into the access token: `"perms": ["INBOUND_EMAIL:READ"]`.
3. Notification's middleware reads them from the token, and `require_permission("INBOUND_EMAIL", "READ")`
   checks them. Without the permission: `403`.

A change on the role screens reaches Notification at the user's next token refresh (at most
15 minutes). Only other services' resources go in the token, which keeps it small.

## IMAP in four commands

```
LOGIN       <address> <app password>      (SSL, imap.gmail.com:993)
SELECT      INBOX
UID SEARCH  UNSEEN                         → the unread mails
UID FETCH   <uid> (BODY.PEEK[])            → the raw mail; PEEK = don't mark it read yet
UID STORE   <uid> +FLAGS (\Seen)           → mark it read, only after it was recorded
```

If the service stops between recording and marking, the mail is read again next time, and
the unique `message_id` turns that into a no-op. A mail that fails to record stays unread and
is retried at the next poll. A wrong password or no network is logged and retried every poll.

`InboundMailbox` (`app/intake/mailbox.py`) is an interface. Gmail's API with push
notifications, Microsoft Graph, or an inbound-email webhook could implement it later without
touching the parser or the service.

## Settings (root `.env`, passed to the Notification container)

| Setting | Default | Meaning |
|---|---|---|
| `MAIL_INTAKE_ENABLED` | `false` | Turn reading on |
| `MAIL_USERNAME` | – | The mailbox address |
| `MAIL_APP_PASSWORD` | – | A Gmail **app password** (not the account password) |
| `MAIL_POLL_SECONDS` | `60` | How often to check (at least 10) |
| `MAIL_IMAP_HOST`, `MAIL_IMAP_PORT`, `MAIL_FOLDER` | `imap.gmail.com`, `993`, `INBOX` | Other providers |
| `CV_MAX_BYTES` | 5 MB | Largest resume accepted |

### Setting up a test Gmail account (step 6)

1. Create a new Gmail account for testing; don't use your personal one.
2. Google Account → **Security** → turn on **2-Step Verification**.
3. Google Account → search **App passwords** → create one (name it "HR recruitment"). Copy the
   16 characters, without spaces.
4. In Gmail → Settings → **Forwarding and POP/IMAP**, check that IMAP access is on.
5. In the repo-root `.env`, add the four lines below, then run `docker compose up -d notification`.

```
MAIL_INTAKE_ENABLED=true
MAIL_USERNAME=<the address>
MAIL_APP_PASSWORD=<the 16 characters>
MAIL_POLL_SECONDS=60
```

The app password only works for this mailbox, and you can revoke it at any time in the same
place.

## Trying it end to end (step 6)

With the settings above, send mails to the mailbox from another account:

| Mail | Outcome seen |
|---|---|
| The four fields + a PDF | **Accepted**: candidate and application created, CV saved under `storage/CV/inbound/` |
| The same again from the same sender | **Duplicate**: "Asha Rao already applied to JOB-2026-0011 on 06 Nov 2026" |
| `job id: JOB-2026-0004` (not published) + a PDF | **Rejected**: "job JOB-2026-0004 is not open for applications" |
| The four fields, no attachment | **Rejected**: "no PDF resume is attached" |

**One trace from mail to outcome** (Grafana → Explore → Tempo, or click the trace id in a
`mail_received` log line). For the accepted mail, about 1.9 s in all:

```
+0 ms     notification-backend  mail.receive                          (parse, save CV, outbox row)
+1242 ms  notification-backend  outbox.deliver / publish resume.received   ← waits for the 2 s outbox tick
+1269 ms  recruitment-worker    consume resume.received               (job open? candidate, application)
+1848 ms  recruitment-backend   publish application.received
+1880 ms  recruitment-backend   publish application.intake_result
+1889 ms  notification-worker   consume application.intake_result     (row → ACCEPTED)
```

Most of the time is the outbox's polling interval, not work. The same trace id finds every
log line of all four processes in Loki: `{service_name=~".+"} | trace_id="<id>"`.

**RabbitMQ** (http://localhost:15672 → Queues): `recruitment.events` and `notification.events`
back at 0 ready, and both `.dead` queues empty: nothing failed five times.

**Things a real mailbox shows that tests don't:**

- **Every unread mail is read**, including Google's own "Security alert" and welcome mails. They
  have none of the fields, so they are recorded as Rejected. Use a mailbox only for applications.
- **The publisher's idle reconnect** shows up in the logs as pika's
  `Connection reset by peer` lines followed by "RabbitMQ connection was closed while idle;
  reconnecting". That's expected after a few quiet minutes; the event is still sent at once.
- Gmail **marks a mail read** once it's recorded. To re-test a mail, mark it unread: its
  `Message-ID` is already recorded, so it is skipped (`already_received`); send a new one instead.

## Watching it

- **Logs** (Loki, `service_name="notification-backend"`): `event="mail_received"` with the outcome and reason.
- **Traces**: `mail.receive` → `SELECT/INSERT inbound_emails` → `outbox.deliver resume.received` → `publish resume.received`.
- **Metrics**: `inbound_emails_total{outcome}` (forwarded, rejected, already_received, accepted, duplicate, refused).

## In Recruitment: candidates and applications (step 4)

The recruitment worker handles `resume.received` (`app/services/application/intake.py`), all in
the consumer's one transaction:

1. **Is the job open?** The job code's **published** version (`live_job`). None →
   `REJECTED`, "job JOB-… is not open for applications" (or "there is no job JOB-…").
   Nothing is created.
2. **The candidate:** found by email, or created. A new mail updates the name and phone.
   `created_by` / `modified_by` = `MAIL_INTAKE`.
3. **The application:** one per candidate **and job code** (unique key), so applying again,
   even to a newer version of the job, is a `DUPLICATE`, "Asha Rao already applied to JOB-… on 06 Nov 2026".
   A new one gets status `RECEIVED`, the CV's key, and `job_id` = the published version it applied to.
4. **The answers**, via the outbox: `application.intake_result` (to Notification) and, for a
   new application, `application.received` (for Screening, later).

| Table | Holds |
|---|---|
| `candidates` | first name, last name, **email (unique)**, phone, source `EMAIL` |
| `applications` | candidate × job: `job_code`, `job_id`, status, `cv_key`, `cv_filename`, `inbound_email_id` (unique), `received_at` |
| `application_statuses` | `RECEIVED` for now; screening, shortlisting and decisions come next |

**API** (read-only: there is no way to create a candidate by hand):

| | Permission |
|---|---|
| `GET /api/v1/candidates?search=` and `/candidates/{id}` (with their applications) | READ on `CANDIDATE` |
| `GET /api/v1/applications?job_code=&status=&search=` and `/applications/{id}` | READ on `APPLICATION` |
| `GET /api/v1/applications/{id}/cv`: the PDF, under the name the candidate sent | READ on `APPLICATION` |

ADMIN has full rights on both; HR_RECRUITER can read.

### Order of events

The outbox keeps the events of **one** record in order. Events of different records can be
delivered in a different order when one of them has to be retried. That happened once: the
publisher's RabbitMQ connection had been closed while idle, so the first mail's event was
retried 2 seconds later, and the *second* mail became the application while the first was
marked a duplicate. The publisher now reconnects and sends again at once when it finds its
connection closed (the message never reached RabbitMQ, so that's safe). Rules that need a
strict order across records should not depend on delivery order.

### Metrics

- `applications_received_total{outcome}` (accepted, duplicate, rejected), on the recruitment worker
- `messages_consumed_total{event_type="resume.received"}`

## In the frontend (step 5)

| Screen | Shows | Data from |
|---|---|---|
| **Candidates** (`/candidates`) | Everyone who applied, with search, and the job codes they applied to | Recruitment `GET /candidates` |
| **Candidate** (`/candidates/:id`) | Email, phone (from the latest mail), every application with its status and a **resume download** | Recruitment `GET /candidates/{id}`, `GET /applications/{id}/cv` |
| **Job → Applications tab** | Applications to this job code, across all its versions | Recruitment `GET /applications?job_code=` |
| **Incoming mails** (`/incoming-mails`) | Every mail received: sender, job, status, and **the reason** for a rejection or duplicate. Filter by status | Notification `GET /inbound-emails` |

There is no "add candidate" button anywhere: a candidate exists only because a mail arrived.

**Talking to two services.** The browser calls both through the API gateway (Traefik,
`gateway/README.md`):

```
/api/recruitment/v1/...   → gateway :8090 → backend      (as /api/v1/...)
/api/notification/v1/...  → gateway :8090 → notification (as /api/v1/...)
```

Both use the same axios instance (`services/api/client.ts`) with a different `baseURL`, so the
same access token is sent and an expired one is refreshed the same way. Notification checks
that token itself (the `perms` claim).

**Fresh data.** The lists refresh every 30 seconds. While any mail on the page is `FORWARDED`
(shown as "Processing"), Incoming mails refreshes every 5 seconds, so its outcome appears a
moment after Recruitment decides.

**Downloads** fetch the PDF with the user's token (a plain link would have no
`Authorization` header) and save it under the name the candidate sent.

Code: `frontend/src/features/candidates/` (pages, the job tab, `CvButton`),
`frontend/src/services/api/candidates.ts` and `inboundEmails.ts`.
