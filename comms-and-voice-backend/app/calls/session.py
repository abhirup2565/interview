"""One screening call: the candidate's browser ⇄ Pipecat ⇄ Gemini Live, and the transcript.

    WebSocket /api/v1/call/{token}/ws
      1. the link is checked and the call opened (recorder.open_call) — refused before accepting
         the WebSocket if the link is unknown, expired, used, cancelled or already in a call
      2. Recruitment's call input (service token) → the interviewer's instructions, and the
         interview's checklist with what earlier calls already covered (interviewer.Interview)
      3. the pipeline runs: browser audio → user aggregator (Silero: "is speaking", for the page)
         → Gemini Live → browser; each finished turn (both sides) is saved as it happens
      4. the call ends one of four ways, and that becomes its end_reason:
           the bot calls end_call(finished=true)  → COMPLETED   (the invitation is done); refused
                                                    while next_item still has items left
           the bot calls end_call(finished=false) → CANDIDATE_ENDED (asked to stop / not a good time)
           the candidate hangs up                 → CANDIDATE_ENDED (may come back with the link)
           CALL_MAX_SECONDS reached               → TIME_LIMIT
           anything else (silence, a dropped line, an error) → DROPPED

No analysis here: Screening reads the transcript after call.completed.
"""

import asyncio
import logging
import time

from fastapi import WebSocket
from opentelemetry.trace import SpanKind
from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import EndFrame, LLMRunFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    AssistantTurnStoppedMessage,
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
    UserTurnMessageAddedMessage,
)
from pipecat.serializers.protobuf import ProtobufFrameSerializer
from pipecat.services.google.gemini_live.llm import GeminiLiveLLMService
from pipecat.services.llm_service import FunctionCallParams
from pipecat.transports.websocket.fastapi import FastAPIWebsocketParams, FastAPIWebsocketTransport
from pipecat.workers.runner import WorkerRunner

from app.calls.english import LANGUAGE, use_english_transcription
from app.calls.interviewer import Interview, build_instruction, checklist
from app.calls.recorder import CallRecorder, CallRefused
from app.clients.recruitment import RecruitmentClient, RecruitmentError
from app.core import telemetry
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.metrics import CALL_SECONDS, CALLS, CALLS_ACTIVE
from app.models.calls import CallEndReason, Speaker

logger = logging.getLogger(__name__)

use_english_transcription()  # both sides transcribed as English (see english.py)

# WebSocket close codes the candidate's page understands (4000–4999 are free for applications).
CLOSE_CODES = {"NOT_FOUND": 4404, "EXPIRED": 4410, "COMPLETED": 4409, "CANCELLED": 4403, "BUSY": 4429}
IDLE_SECONDS = 120  # nobody speaks for 2 minutes: the line is considered dropped

END_CALL = "end_call"
NEXT_ITEM = "next_item"


async def handle_call(websocket: WebSocket, token: str, recorder: CallRecorder | None = None,
                      recruitment: RecruitmentClient | None = None) -> None:
    recorder = recorder or CallRecorder(SessionLocal)
    recruitment = recruitment or RecruitmentClient.from_settings()
    if not settings.GEMINI_API_KEY:
        await _refuse(websocket, 1011, "Calls are not available right now")
        return
    try:
        call, invitation = await asyncio.to_thread(recorder.open_call, token, settings.GEMINI_LIVE_MODEL)
    except CallRefused as refused:
        CALLS.labels("REFUSED").inc()
        await _refuse(websocket, CLOSE_CODES.get(refused.reason, 4400), refused.reason)
        return
    try:
        call_input = await asyncio.to_thread(recruitment.call_input, invitation.application_id)
    except RecruitmentError:
        logger.exception("Call %s: Recruitment's call input is unavailable", call.id)
        await asyncio.to_thread(recorder.finish, call.id, CallEndReason.DROPPED)
        await _refuse(websocket, 1011, "Please try again in a few minutes")
        return
    previous = await asyncio.to_thread(recorder.previous_turns, invitation.id, call.id)
    covered = await asyncio.to_thread(recorder.covered, invitation.id)
    interview = Interview(checklist(call_input), covered)

    await websocket.accept()
    with telemetry.tracer.start_as_current_span(
        "call", kind=SpanKind.SERVER,
        attributes={"call.id": call.id, "application.id": invitation.application_id, "job.code": invitation.job_code,
                    "call.resumed": bool(previous), "call.items_left": interview.remaining},
    ) as span:
        started = time.monotonic()
        CALLS_ACTIVE.inc()
        reason = CallEndReason.DROPPED
        try:
            reason = await run_pipeline(websocket, build_instruction(call_input, previous), call.id, recorder,
                                        interview, invitation.id)
        except Exception:
            logger.exception("Call %s failed", call.id)
        finally:
            CALLS_ACTIVE.dec()
            await asyncio.to_thread(recorder.finish, call.id, reason)
            CALLS.labels(reason.value).inc()
            CALL_SECONDS.observe(time.monotonic() - started)
            span.set_attribute("call.end_reason", reason.value)


async def _refuse(websocket: WebSocket, code: int, reason: str) -> None:
    """Accept, then close with a code: a WebSocket closed before accepting only shows the browser
    a failed handshake, without the reason."""
    await websocket.accept()
    await websocket.close(code=code, reason=reason)


class GoodbyeWatch:
    """When to hang up after end_call succeeds: once the bot has *finished saying* its goodbye.

    Ending at once cut the bot off mid-sentence in a test call (it called end_call while still
    thanking the candidate). So: a bot turn that started after end_call is the goodbye, and the
    call ends when that turn stops (the assistant aggregator sits after the audio output, so
    "stopped" follows what was played). A turn already running when end_call came doesn't count."""

    def __init__(self):
        self.ending = False
        self.goodbye_started = False

    def end_requested(self) -> None:
        self.ending, self.goodbye_started = True, False

    def turn_started(self) -> None:
        if self.ending:
            self.goodbye_started = True

    def turn_stopped(self) -> bool:
        """True: hang up now."""
        return self.ending and self.goodbye_started


GOODBYE_GRACE_SECONDS = 1.0     # audio still on its way to the browser
GOODBYE_TIMEOUT_SECONDS = 12.0  # the bot never says goodbye: hang up anyway


async def run_pipeline(websocket: WebSocket, instruction: str, call_id: int, recorder: CallRecorder,
                       interview: Interview | None = None, invitation_id: int | None = None) -> CallEndReason:
    """Run the conversation; returns how it ended."""
    state = {"reason": None}
    interview = interview or Interview([])
    goodbye = GoodbyeWatch()
    hang_up_once = asyncio.Event()

    async def hang_up(delay: float) -> None:
        await asyncio.sleep(delay)
        if not hang_up_once.is_set():
            hang_up_once.set()
            await worker.queue_frames([EndFrame()])

    async def next_item(params: FunctionCallParams):
        previous = params.arguments.get("previous")
        try:
            previous = None if previous is None else int(previous)
        except (TypeError, ValueError):
            previous = None
        result, marked = interview.next_item(previous, bool(params.arguments.get("skipped")))
        if marked is not None and invitation_id is not None:
            await asyncio.to_thread(recorder.mark_item, invitation_id, call_id, *marked)
        logger.info("Call %s: next_item after %s -> %s", call_id, previous, result.get("number", "done"),
                    extra={"event": "call_next_item", "call_id": call_id, "items_left": interview.remaining})
        await params.result_callback(result)

    async def end_call(params: FunctionCallParams):
        finished = bool(params.arguments.get("finished"))
        refusal = interview.end_call(finished)
        if refusal is not None:
            logger.info("Call %s: end_call refused, %s item(s) left", call_id, interview.remaining,
                        extra={"event": "call_end_refused", "call_id": call_id})
            await params.result_callback(refusal)
            return
        # COMPLETED only when every item really is covered; otherwise it stopped early and the
        # candidate may come back to the same link.
        state["reason"] = CallEndReason.COMPLETED if interview.done else CallEndReason.CANDIDATE_ENDED
        goodbye.end_requested()
        await params.result_callback({"success": True})
        asyncio.create_task(hang_up(GOODBYE_TIMEOUT_SECONDS))

    tools = ToolsSchema(standard_tools=[
        FunctionSchema(
            name=NEXT_ITEM,
            description="Get the next interview item to ask about. Call it with no arguments to start; after "
                        "each answer, call it with previous = that item's number.",
            properties={
                "previous": {"type": "integer", "description": "the number of the item just covered (omit at the start)"},
                "skipped": {"type": "boolean", "description": "true if that item was skipped by its skip_rule, without asking"},
            },
            required=[],
            handler=next_item,
        ),
        FunctionSchema(
            name=END_CALL,
            description="End the call, after thanking the candidate and before saying goodbye.",
            properties={"finished": {"type": "boolean",
                                     "description": "true after next_item answered done; false if the call stops early"}},
            required=["finished"],
            handler=end_call,
        ),
    ])

    transport = FastAPIWebsocketTransport(
        websocket=websocket,
        params=FastAPIWebsocketParams(
            audio_in_enabled=True, audio_out_enabled=True, add_wav_header=False,
            serializer=ProtobufFrameSerializer(),  # what @pipecat-ai/websocket-transport speaks
            session_timeout=settings.CALL_MAX_SECONDS,
            allowed_origins=settings.ALLOWED_ORIGINS,
        ),
    )
    llm = GeminiLiveLLMService(
        api_key=settings.GEMINI_API_KEY,
        settings=GeminiLiveLLMService.Settings(model=settings.GEMINI_LIVE_MODEL, voice=settings.GEMINI_LIVE_VOICE,
                                               language=LANGUAGE, system_instruction=instruction),
        tools=tools,
    )
    context = LLMContext()
    user_aggregator, assistant_aggregator = LLMContextAggregatorPair(
        context, realtime_service_mode=True, user_params=LLMUserAggregatorParams(vad_analyzer=SileroVADAnalyzer()),
    )
    worker = PipelineWorker(
        Pipeline([transport.input(), user_aggregator, llm, transport.output(), assistant_aggregator]),
        params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
        idle_timeout_secs=IDLE_SECONDS,
    )
    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)

    @worker.rtvi.event_handler("on_client_ready")
    async def on_client_ready(rtvi):
        context.add_message({"role": "developer", "content": "The candidate has joined. Start the call."})
        await worker.queue_frames([LLMRunFrame()])

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport, client):
        if state["reason"] is None:
            state["reason"] = CallEndReason.CANDIDATE_ENDED
        await worker.queue_frames([EndFrame()])

    @transport.event_handler("on_session_timeout")
    async def on_session_timeout(transport, client):
        if state["reason"] is None:
            state["reason"] = CallEndReason.TIME_LIMIT
        await worker.queue_frames([EndFrame()])

    @user_aggregator.event_handler("on_user_turn_started")
    async def on_candidate_started_speaking(aggregator, *args):
        # Voice activity (Silero), in real time: an item counts as asked only once the candidate has
        # spoken since it was handed out (Interview.next_item).
        interview.candidate_started_speaking()

    @user_aggregator.event_handler("on_user_turn_message_added")
    async def on_candidate_turn(aggregator, message: UserTurnMessageAddedMessage):
        await asyncio.to_thread(recorder.add_turn, call_id, Speaker.CANDIDATE, message.content)

    @assistant_aggregator.event_handler("on_assistant_turn_started")
    async def on_bot_turn_started(aggregator, *args):
        goodbye.turn_started()

    @assistant_aggregator.event_handler("on_assistant_turn_stopped")
    async def on_bot_turn(aggregator, message: AssistantTurnStoppedMessage):
        await asyncio.to_thread(recorder.add_turn, call_id, Speaker.BOT, message.content)
        if goodbye.turn_stopped():
            asyncio.create_task(hang_up(GOODBYE_GRACE_SECONDS))

    logger.info("Call %s started", call_id, extra={"event": "call_started", "call_id": call_id})
    await runner.run()
    return state["reason"] or CallEndReason.DROPPED
