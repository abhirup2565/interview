# Screening calls (comms_and_voice)

HR invites a candidate to a short **screening call with an AI interviewer**. The candidate opens an
emailed link and talks in their browser. The interviewer asks the job's questions and selection
criteria. The call produces a **transcript, nothing else**. The Screening service then analyses that
transcript against the job, with the candidate's own words behind every answer.
**It is a suggestion: a person decides.** Nothing about the application changes on its own.

```
HR: "Invite to a screening call" (the application's call page)
  └─▶ comms_and_voice: invitation (random token, only its SHA-256 stored, 7 days)
        ──invitation.created──▶ Notification: emails the link (Gmail SMTP)
                                 ──invitation.emailed / invitation.email_failed──▶ comms_and_voice
Candidate opens <PUBLIC_APP_URL>/call/<token> → consent → microphone → "Start"
  browser mic ⇄ WebSocket ⇄ gateway ⇄ comms_and_voice: Pipecat ⇄ Gemini Live
        (the bot gets the job, every question and criterion, the job's own answers)
        → each turn saved as it's spoken (call_turns)
  hang up and come back with the same link: the bot carries on where it stopped
The bot finishes (or the link expires after a partial call)
  ──call.completed {invitation, call ids}──▶ Screening worker: analysis PENDING
Screening: transcript (comms_and_voice /internal) + criteria and questions (Recruitment /internal)
  → name and contacts removed → Gemini Flash → quotes checked against the candidate's lines
  → scored by scoring.py → saved ──call_analysis.completed──▶ Recruitment: call summary on the application
HR: Job → Applications ("Screening call" column) → the call page (score, answers, quotes, transcript)
```

## Who does what

| Piece | Its job |
|---|---|
| **comms_and_voice** (`comms-and-voice-backend/`) | Invitations, the call itself, the transcript. **No analysis.** |
| Pipecat (inside comms_and_voice) | One pipeline per call: WebSocket audio ⇄ Gemini Live, turn-taking, interruptions, ending, and the words of each turn |
| Gemini Live | Listens and talks: asks the questions, answers the candidate from the job's facts |
| **Notification** | Sends the invitation email, reports whether it went |
| **Screening** | Analyses the transcript (Gemini Flash + our scoring rules), like a CV |
| **Recruitment** | Gives both services the call input; keeps the call's summary on the application |
| Gateway | `/api/comms/` (no buffering, WebSockets pass through); the public call path is rate limited |

## For HR

On the job's **Applications** tab, the **Screening call** column shows the call score, the analysis
status, or "Invite / status". It opens the application's call page, `/applications/:id/call`:

- **The invitation:** invite (emails the link), cancel (before the call starts), or invite again
  once a link is completed, expired or cancelled. The status shows the email going out
  (*Invited* → *Emailed*, or *Email failed* with the reason), then *Call started*, *Call completed*,
  *Link expired*.
- **The analysis:** the score, each selection criterion with what the candidate said, their exact
  words, the result and points, then each question's answer. *Call not finished* means the
  candidate stopped early and the link expired: only part of the answers are there.
  *Analyse again* re-runs it (e.g. after the free-tier quota ran out).
- **The transcript:** every call of the invitation (a candidate may come back), turn by turn.

Access: COMMS CREATE to invite, COMMS READ to see invitations and transcripts, COMMS UPDATE to
cancel; SCREENING READ / UPDATE for the analysis. HR_RECRUITER has COMMS CREATE + READ.

### The score

**Out of 100, over the selection criteria the call covered**, by the same rules as CVs
([cv-screening.md](cv-screening.md#how-a-cv-is-scored)).
- **Skipped criteria don't count.** Criteria the interview skipped as the team's own assessment
  (interview scores, rounds, communication skills) are shown as **Assessed by the team**, with no
  outcome or points, and left out of the total.
- **The page states the basis**, e.g. "On the 3 criteria covered in the call (30 of the job's 100
  points). 3 more are assessed by the team."
- **A criterion the call covered but couldn't answer still counts as 0** (*Not found — check*).
- **How skipping is known:** comms_and_voice records each checklist item as ASKED or SKIPPED
  (`call_checklist`) and returns it with the transcript. Screening maps the numbers to criteria (the
  questions first, then the criteria, in Recruitment's call-input order).

Until 15 Nov 2026 the score was out of all criteria (a decision of 14 Nov), which capped a perfect
call at 30 for a job whose interview criteria weigh 70. It changed once the code-driven interview
began recording what was skipped. There is no pass mark or suggestion for calls: the score is one
input next to the CV score and the interviews, not a verdict. The job's **questions** earn no points
(only selection criteria have weightages).

## For the candidate

The link's page (`/call/:token`, no sign-in) checks the link first. A link that is unknown, expired,
completed or cancelled says so, with no call button. An open link shows the job and what to expect:
an AI asks the questions, a written transcript is kept (no audio), a person reviews it, and they can
stop and come back before it expires. "I agree, start the call" asks for the microphone first, then
connects. After the call the page checks the link again: *complete, thank you*, or *you can open
this link again*.

The call needs a browser with a microphone. (The Claude desktop app's built-in browser pane blocks
the microphone: test in Chrome.)

## The interview: code drives, the AI talks

`comms-and-voice-backend/app/calls/interviewer.py` builds the bot's instructions and the interview.

**The checklist is held by our code, not given to the bot.**
- **The list:** the question group's questions, then the selection criteria, numbered.
- **One at a time:** the bot gets each item from the `next_item` tool and asks it in its own words.
  After the answer it calls `next_item(previous=N)` for the next one.
- **What it can't do:**
  - **Jump ahead:** asking for more without finishing the current item gets that item back.
  - **Claim an item it wasn't given:** that is ignored.
  - **Skip a question, number or yes/no criterion:** that is refused.
  - **Report an item done before the candidate has replied:** refused with "ask it now". An item
    counts as asked only once the candidate has started speaking since it was handed out (voice
    activity, `on_user_turn_started`). For something they already answered, the bot asks a quick
    confirmation instead.
- **What it may skip:** only description criteria, when the team assesses them itself (interview
  rounds, communication skills), with `skipped=true`.
- **Ending:** `end_call(finished=true)` is refused while items are left. After two refusals it ends
  as *stopped early*: the link stays usable and nothing is lost.
- **Saved per invitation** (table `call_checklist`): a candidate who comes back carries on from the
  first item not yet covered, and the earlier turns are in the bot's instructions too.

Why: with the whole list in its instructions, the bot skipped criteria in test calls ("Total years
of experience", "Background check cleared"). Once it said goodbye halfway through. Instructions make
that less likely; only code makes it impossible.

**The order** shapes the conversation: overall experience first ("Total years of experience"),
then the questions grouped by their category, then the other criteria. Each item comes with its
topic for a natural lead-in, but never the next question: the bot fetches it silently, then speaks.

**English only.** The bot speaks English (`en-IN`), and both sides are transcribed as English
(`language_codes: en-IN, en-US`; `app/calls/english.py`). Pipecat has no setting for the
transcription language, so that module patches the one place Pipecat builds it; a test fails if
that changes on an upgrade. Transcription stays VERBATIM, so quotes are the candidate's exact words.
Markup Gemini sometimes leaves in the text (`<no speech>{pause}</span>`) is removed before a turn is saved.

The bot's instructions keep the manner and the rules:
1. Says it is an AI assistant, that a transcript is kept, and asks if now is a good time.
2. One follow-up for vague answers. Numbers need their unit ("Do you mean seven to ten lakhs per annum?").
   An answer that doesn't fit (nonsense, another language, off topic) is asked again, once.
   Sounds like a phone call: a brief, varied reaction to each answer, a natural lead-in to the next
   question in the same turn, and never a word about items, functions or "next item".
3. Answers the candidate only from the job's own answers (e.g. the CTC range); anything else is
   "I'll pass that to the recruitment team".
4. **Never** tells the candidate the expected answers, the weightages, a score or the outcome. The
   expected answers aren't even given to it.
5. Ends by thanking them, calling `end_call`, then saying goodbye. The call hangs up when the
   goodbye (a bot turn that started after `end_call`) has been played, plus 1 second, or 12
   seconds after `end_call` if no goodbye comes (`GoodbyeWatch` in `app/calls/session.py`).

How a call ends (its `end_reason`):

| | |
|---|---|
| `COMPLETED` | every checklist item covered and `end_call` accepted: the invitation is completed, `call.completed` is sent |
| `CANDIDATE_ENDED` | the candidate hung up, or asked to stop: the link still works |
| `TIME_LIMIT` | `CALL_MAX_SECONDS` (15 min) reached |
| `DROPPED` | anything else: silence for 2 minutes, a lost connection, an error |

A link that expires after a partial call still goes to Screening (`complete: false`) if the
candidate said anything.

## Where the transcript lives

**Only in comms_and_voice's database** (`comms_db`), table `call_turns` (call, seq, speaker, text,
spoken_at), under `calls` and `call_invitations`. Each turn is saved when it finishes.

| Where | What |
|---|---|
| HR | `GET /api/comms/v1/calls/{id}` (COMMS READ) |
| Screening | `GET /internal/v1/invitations/{id}/transcript` (service token; not routed by the gateway) |
| Screening's database | only the quote behind each answer (`call_answers.evidence`) |
| Recruitment | only the summary: status, score, finished or not |
| RabbitMQ events | ids only, never words |
| Logs | never: Pipecat's DEBUG output (which prints every turn) is dropped; INFO and up carry no words |
| Google | the words pass through Gemini Live (the call) and Gemini Flash (the analysis) |

## Privacy and safety

- **Free tier: made-up candidates only.** On Gemini's free tier Google may use what is sent. A voice
  can't be redacted. Real candidates need a paid tier.
- **The link is the key:** 32 random bytes, only the SHA-256 stored, sent only in the email (the link
  is removed from Notification's row once sent), 7 days, one open invitation per application, one
  call at a time (a second tab is refused). The public link check is rate limited (20/min).
- **The transcript is untrusted input** for the analysis, like a CV: a separate system instruction,
  the transcript marked as data, a JSON schema, and every quote checked against the candidate's own
  lines (the interviewer's words never count as an answer). The candidate's name and contacts are
  removed before Gemini reads it.
- **Not done yet:**
  - **No retention rule:** transcripts stay in `comms_db` until deleted by hand. Decide one before real
    candidates (e.g. delete turns N days after the hiring decision).
  - The first test call (14 Nov 2026) was logged word for word before Pipecat's DEBUG output was
    dropped; those lines stay in Loki until its retention removes them.

## Events

| Event | From → to | Payload |
|---|---|---|
| `invitation.created` | comms_and_voice → Notification | candidate's name and email, job title, link, expiry |
| `invitation.emailed` / `invitation.email_failed` | Notification → comms_and_voice | sent_at, or the error |
| `call.completed` | comms_and_voice → Screening | invitation, application, call ids, complete, end reason |
| `call_analysis.completed` | Screening → Recruitment | analysis, status, score, complete, reason |

## Service to service

- comms_and_voice signs its own service tokens (`keys/comms_and_voice_private.pem`, its JWKS at
  `/.well-known/jwks.json`) to call Recruitment's `GET /internal/v1/applications/{id}/call-input`.
  Recruitment trusts it through `SERVICE_TOKEN_ISSUERS`.
- Screening calls both Recruitment (`call-input`) and comms_and_voice (`transcript`) with its own key,
  with `aud` set to the service it calls, so a token for one can't be replayed at the other.
  comms_and_voice trusts Screening through its own `SERVICE_TOKEN_ISSUERS`.

## Settings

| Setting (service) | Default | |
|---|---|---|
| `COMMS_DATABASE_URL` (.env) | | `mysql+pymysql://comms_app:<password>@host.docker.internal:3306/comms_db` |
| `GEMINI_API_KEY` (comms_and_voice, Screening) | | without it no calls (close code 1011) / no analyses (they wait as PENDING) |
| `GEMINI_LIVE_MODEL`, `GEMINI_LIVE_VOICE` | `models/gemini-3.8-live`, `Aoede` | |
| `PUBLIC_APP_URL` | `http://localhost:5173` | the base of the emailed links |
| `ALLOWED_ORIGINS` | `http://localhost:5173,http://localhost:5174` | pages allowed to open the WebSocket |
| `INVITATION_DAYS` | 7 | |
| `CALL_MAX_SECONDS` | 900 | |
| `MAIL_SEND_ENABLED` (Notification) | true | false: invitations stay queued, nothing is sent |
| `COMMS_INTERNAL_URL` (Screening) | `http://comms-and-voice:8000` in Docker | |
| `TRANSCRIPT_MAX_CHARS`, `CALL_ANALYSER_POLL_SECONDS` (Screening) | 40000, 5 | |

## Setting it up

1. Create the database user (as with the other services) and put `COMMS_DATABASE_URL` in `.env`.
2. Make comms_and_voice's signing key: `python -m app.core.signing_key` in `comms-and-voice-backend`.
3. Recruitment's permissions: re-run `seed/role_access/02_resources.sql` and
   `04_role_permissions.sql` (the COMMS resource). People get it in their token at the next sign-in.
4. On an existing database: `seed/migrations/2026-11-14_applications_call.sql` (Recruitment).
5. `docker compose up -d --build`.

## Watching it

- **Metrics:**
  - `calls_total{end_reason}`, `call_duration_seconds`, `calls_active`
  - `call_invitations{status}`, `call_invitation_events_total`
  - `outbound_emails_total{outcome}`
  - `call_analysis_runs_total{outcome}`, `call_analyses{status}`
  - `transcript_reader_errors_total{kind}`, `transcript_reader_seconds`
- **Logs (Loki), `event` field:**
  - `call_started` / `call_ended` (comms_and_voice)
  - `call_analysis_queued` / `call_analysis_done` / `call_analysis_retry` (Screening)
  - `call_analysis_applied` (Recruitment)
- **Traces (Tempo), two per invitation:**
  - **The invite:** gateway → comms_and_voice → Recruitment → Notification (email.send) → comms_and_voice.
  - **The last call:** gateway → comms_and_voice (`call`) → `call.completed` → Screening (transcript,
    call-input, Gemini) → Recruitment.
  - The candidate opens the link later as a new request, so these are separate traces.

## What went wrong in testing, and why

- **The bot skipped criteria.**
  - With two separate lists, it asked the questions and skipped the criteria. Fixed with one checklist.
  - It then still judged "Total years of experience" answered by "years with Python", and skipped
    "Background check" as the team's own check. ALWAYS ASK on number and yes/no criteria fixed the
    first, not the second.
  - A guard on `end_call` (the bot listed what it asked) didn't hold either: in the next call the
    bot said goodbye without calling `end_call` at all.
  - Root cause: the model controlled the interview's flow. Now the code does: the bot only gets the
    next item from `next_item`, and the code decides when the interview is over. A new call is
    needed to confirm it.
- **Short replies heard as other languages** ("Yes" → "Ja, soll ich das"), so the analysis had no
  answer to quote. Root cause: Pipecat leaves the transcription language unset, so Gemini guessed it
  per reply. Fixed by transcribing both sides as English.
- **The last part of questions heard twice.** Root cause: each item came with a preview of the next
  question (`coming_up`), so the bot spoke it as a lead-in, then asked it again when `next_item`
  returned it. Fixed: no preview, and the bot calls `next_item` before it speaks.
- **Items reported done without being asked.** The bot used "already answered earlier" to report
  the background check done in a burst, without asking. Root cause: the code couldn't check that
  claim. Fixed: an item counts only after the candidate has spoken since it was handed out.
- **An unnatural, form-like interview** (bare questions, mentions of "next item"). Fixed in the
  instructions: reactions, lead-ins, no tool talk; and a conversation order.
- **The goodbye was cut off.** The bot called `end_call` while still thanking the candidate, and the
  call ended at once. It now ends after the goodbye has been played.
- **A Prometheus name clash stopped the API from starting.** A counter `X_total` also claims `X`.
  Tests now register every metric in a strict registry.
- **An event sent before anyone listened is lost.** A topic exchange drops a message no queue is
  bound to. When adding a consumer for an event that already went out, set its outbox row back to
  PENDING to send it again.

## Later

- **A phone line:** a Pipecat transport for Twilio or Exotel, with DLT registration, caller ID and
  calling hours.
- **A paid Gemini tier**, then real candidates.
- **A retention rule** for transcripts.
- Application stages (invited to call, called, shortlisted…) moved by HR.
