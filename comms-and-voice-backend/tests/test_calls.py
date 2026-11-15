"""The call (step 5), without audio or Gemini: the interviewer's instructions, the recorder (opening a
call from the link, saving turns, finishing), coming back to the same link, expiry of a started
call, the WebSocket's refusals, and the transcript Screening reads."""

from datetime import timedelta

import pytest
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from app.calls.interviewer import Interview, Item, build_instruction, checklist
from app.calls.session import GoodbyeWatch
from app.calls.invitations import InvitationService
from app.calls.recorder import CallRecorder, CallRefused
from app.core.config import settings
from app.core.database import SessionLocal
from app.events import EventEnvelope
from app.models.calls import Call, CallEndReason, CallInvitation, CallTurn, InvitationStatus, ItemStatus, Speaker
from app.models.events import OutboxEvent
from tests.fakes import NOW, Clock, FakeRecruitment, call_input
from tests.test_api import screening_token, trust_screening  # noqa: F401  (fixture)
from tests.test_invitations import created_events, token_of

MODEL = "models/gemini-3.8-live"


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def invited(db, clock):
    """An emailed-style invitation for application 10, and its link's token."""
    row = InvitationService(db, FakeRecruitment(), clock).invite(10)
    [event] = created_events(db)
    db.rollback()  # end the snapshot: the recorder writes in its own sessions
    return row.id, token_of(event)


@pytest.fixture
def recorder(clock):
    return CallRecorder(SessionLocal, clock)


def completed_events(db):
    db.rollback()
    return [EventEnvelope.model_validate(e.payload).payload for e in db.scalars(select(OutboxEvent))
            if e.event_type == "call.completed"]


def invitation(db, invitation_id) -> CallInvitation:
    db.rollback()  # MySQL's repeatable read: a new transaction sees the recorder's commits
    return db.get(CallInvitation, invitation_id)


# ---------- The interviewer's instructions ----------

def test_the_bot_gets_the_job_the_facts_and_the_rules():
    text = build_instruction(call_input())
    assert "Asha" in text and "Senior Backend Engineer" in text and "hybrid in Pune" in text
    assert "What is your expected annual CTC? → 18 to 30 LPA" in text  # the job's answer, to share
    # The checklist itself is not in the instructions: next_item hands it out.
    assert "Checklist" not in text and "(find out" not in text and "next_item" in text
    assert "AI assistant" in text and "transcript" in text
    assert "end_call" in text


def test_the_bot_never_gets_the_expected_answers_or_weights():
    """Only the questions reach the bot: the expected range (5–10 years) and the weightage stay out,
    so it can't leak them."""
    text = build_instruction(call_input())
    assert "5.00" not in text and "10.00" not in text and "15" not in text
    assert "Never tell the candidate what answer is expected" in text


def test_a_returning_candidate_carries_on():
    first = build_instruction(call_input())
    again = build_instruction(call_input(), [(Speaker.BOT, "How many years of experience?"),
                                             (Speaker.CANDIDATE, "About seven.")])
    assert "continuation" not in first
    assert "This is a continuation" in again
    assert "You: How many years of experience?\nAsha: About seven." in again


# ---------- The recorder ----------

def test_opening_a_call_from_the_link(db, invited, recorder):
    invitation_id, token = invited
    call, row = recorder.open_call(token, MODEL)

    assert (call.invitation_id, call.application_id, call.model, call.started_at, call.ended_at) == (
        invitation_id, 10, MODEL, NOW, None)
    assert row.status == InvitationStatus.STARTED == invitation(db, invitation_id).status


@pytest.mark.parametrize("change, reason", [
    (lambda row: setattr(row, "status", InvitationStatus.CANCELLED), "CANCELLED"),
    (lambda row: setattr(row, "status", InvitationStatus.COMPLETED), "COMPLETED"),
    (lambda row: setattr(row, "expires_at", NOW - timedelta(minutes=1)), "EXPIRED"),
])
def test_a_link_that_cant_be_used(db, invited, recorder, change, reason):
    invitation_id, token = invited
    change(invitation(db, invitation_id))
    db.commit()
    with pytest.raises(CallRefused) as refused:
        recorder.open_call(token, MODEL)
    assert refused.value.reason == reason


def test_an_unknown_link_and_a_second_tab(invited, recorder):
    _, token = invited
    with pytest.raises(CallRefused, match="NOT_FOUND"):
        recorder.open_call("not-the-token-at-all", MODEL)
    recorder.open_call(token, MODEL)
    with pytest.raises(CallRefused, match="BUSY"):  # the same link, while its call runs
        recorder.open_call(token, MODEL)


def test_turns_are_numbered_and_empty_ones_skipped(db, invited, recorder):
    call, _ = recorder.open_call(invited[1], MODEL)
    recorder.add_turn(call.id, Speaker.BOT, "Hello Asha, I'm an AI assistant.")
    recorder.add_turn(call.id, Speaker.CANDIDATE, "   ")
    recorder.add_turn(call.id, Speaker.CANDIDATE, " Hi! ")
    db.rollback()
    rows = db.scalars(select(CallTurn).where(CallTurn.call_id == call.id).order_by(CallTurn.seq)).all()
    assert [(t.seq, t.speaker, t.text) for t in rows] == [(1, "BOT", "Hello Asha, I'm an AI assistant."), (2, "CANDIDATE", "Hi!")]


def test_a_completed_call_tells_screening(db, invited, recorder):
    invitation_id, token = invited
    call, _ = recorder.open_call(token, MODEL)
    recorder.finish(call.id, CallEndReason.COMPLETED)
    recorder.finish(call.id, CallEndReason.DROPPED)  # a second finish changes nothing

    db.rollback()
    assert (db.get(Call, call.id).end_reason, invitation(db, invitation_id).status) == ("COMPLETED", "COMPLETED")
    assert completed_events(db) == [{"invitation_id": invitation_id, "application_id": 10, "job_code": "JOB-2026-0002",
                                     "call_ids": [call.id], "complete": True, "end_reason": "COMPLETED"}]
    with pytest.raises(CallRefused, match="COMPLETED"):
        recorder.open_call(token, MODEL)


def test_hanging_up_keeps_the_link_and_the_next_call_resumes(db, invited, recorder):
    invitation_id, token = invited
    first, _ = recorder.open_call(token, MODEL)
    recorder.add_turn(first.id, Speaker.BOT, "How many years of experience do you have?")
    recorder.add_turn(first.id, Speaker.CANDIDATE, "About seven. Sorry, I have to go.")
    recorder.finish(first.id, CallEndReason.CANDIDATE_ENDED)
    assert invitation(db, invitation_id).status == "STARTED" and completed_events(db) == []

    second, _ = recorder.open_call(token, MODEL)
    assert recorder.previous_turns(invitation_id, second.id) == [
        ("BOT", "How many years of experience do you have?"), ("CANDIDATE", "About seven. Sorry, I have to go.")]
    recorder.finish(second.id, CallEndReason.COMPLETED)
    [event] = completed_events(db)
    assert event["call_ids"] == [first.id, second.id]


# ---------- Expiry of a started call ----------

def test_an_unfinished_call_goes_to_screening_when_the_link_expires(db, invited, recorder, clock):
    invitation_id, token = invited
    call, _ = recorder.open_call(token, MODEL)
    recorder.add_turn(call.id, Speaker.CANDIDATE, "I have seven years of experience.")
    recorder.finish(call.id, CallEndReason.CANDIDATE_ENDED)

    clock.now = NOW + timedelta(days=8)
    db.rollback()
    assert InvitationService(db, clock=clock).expire_due() == 1
    assert invitation(db, invitation_id).status == "EXPIRED"
    [event] = completed_events(db)
    assert (event["complete"], event["end_reason"], event["call_ids"]) == (False, "CANDIDATE_ENDED", [call.id])


def test_an_expired_link_where_the_candidate_said_nothing_isnt_sent(db, invited, recorder, clock):
    call, _ = recorder.open_call(invited[1], MODEL)
    recorder.add_turn(call.id, Speaker.BOT, "Hello Asha?")
    recorder.finish(call.id, CallEndReason.DROPPED)

    clock.now = NOW + timedelta(days=8)
    db.rollback()
    assert InvitationService(db, clock=clock).expire_due() == 1
    assert completed_events(db) == []


def test_a_running_call_isnt_expired(db, invited, recorder, clock):
    recorder.open_call(invited[1], MODEL)
    clock.now = NOW + timedelta(days=8)
    db.rollback()
    assert InvitationService(db, clock=clock).expire_due() == 0


# ---------- The WebSocket ----------

@pytest.fixture
def gemini_key(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key-not-used")


def close_code(client, token) -> int:
    with pytest.raises(WebSocketDisconnect) as closed:
        with client.websocket_connect(f"/api/v1/call/{token}/ws") as ws:
            ws.receive_text()
    return closed.value.code


def test_the_websocket_closes_with_a_code_the_page_understands(client, db, invited, gemini_key):
    invitation_id, token = invited
    assert close_code(client, "not-a-real-token-at-all") == 4404
    invitation(db, invitation_id).status = InvitationStatus.CANCELLED
    db.commit()
    assert close_code(client, token) == 4403
    assert db.scalars(select(Call)).all() == []  # no call row for a refused link


def test_no_gemini_key_no_call(client, invited, monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    assert close_code(client, invited[1]) == 1011


# ---------- The transcript Screening reads ----------

def test_screening_reads_all_the_calls_of_an_invitation(client, invited, recorder, trust_screening):  # noqa: F811
    invitation_id, token = invited
    first, _ = recorder.open_call(token, MODEL)
    recorder.add_turn(first.id, Speaker.CANDIDATE, "Seven years.")
    recorder.finish(first.id, CallEndReason.CANDIDATE_ENDED)
    second, _ = recorder.open_call(token, MODEL)
    recorder.add_turn(second.id, Speaker.CANDIDATE, "Twenty LPA.")
    recorder.mark_item(invitation_id, second.id, 2, ItemStatus.ASKED)
    recorder.mark_item(invitation_id, second.id, 1, ItemStatus.SKIPPED)
    recorder.finish(second.id, CallEndReason.COMPLETED)

    url = f"/internal/v1/invitations/{invitation_id}/transcript"
    response = client.get(url, headers={"Authorization": f"Bearer {screening_token()}"})
    assert response.status_code == 200, response.json()
    data = response.json()["data"]
    assert (data["id"], data["application_id"], data["status"]) == (invitation_id, 10, "COMPLETED")
    assert [(c["id"], [t["text"] for t in c["turns"]]) for c in data["calls"]] == [
        (first.id, ["Seven years."]), (second.id, ["Twenty LPA."])]
    # Which items were covered or skipped: Screening leaves skipped criteria out of the score.
    assert data["checklist"] == [{"number": 1, "status": "SKIPPED"}, {"number": 2, "status": "ASKED"}]
    assert client.get(url).status_code == 401
    assert client.get("/internal/v1/invitations/999/transcript",
                      headers={"Authorization": f"Bearer {screening_token()}"}).status_code == 404


# ---------- Logs ----------

def test_pipecat_debug_lines_never_reach_the_logs(caplog):
    """Pipecat's DEBUG lines carry the candidate's words; INFO and up reach our handler."""
    import logging

    from loguru import logger as loguru_logger

    from app.core.logging_config import _forward_pipecat_logs

    _forward_pipecat_logs()  # (setup_logging would also replace pytest's capture handler)
    with caplog.at_level(logging.DEBUG):
        loguru_logger.debug("[Transcription:user] [I have seven years of experience]")
        loguru_logger.info("Pipeline started")
    messages = [r.getMessage() for r in caplog.records]
    assert "Pipeline started" in messages
    assert not any("seven years" in m for m in messages)


# ---------- Ending the call: the goodbye ----------


def test_the_call_ends_after_the_goodbye_not_the_thank_you():
    watch = GoodbyeWatch()
    watch.turn_started()
    assert watch.turn_stopped() is False          # an ordinary turn: keep going
    watch.turn_started()                           # the thank-you turn starts...
    watch.end_requested()                          # ...end_call arrives while it's being spoken
    assert watch.turn_stopped() is False          # the thank-you ends: don't hang up yet
    watch.turn_started()                           # the goodbye
    assert watch.turn_stopped() is True           # hang up now


# ---------- The code-driven interview ----------

def job_input():
    """Two questions, then a number, a yes/no and a description criterion."""
    answers = call_input()
    answers["questions"].append({"question_id": 7, "question": "What is your notice period?", "category": "Availability",
                                 "job_answer": None})
    answers["selection_criteria"] += [
        {"selection_criteria_id": 12, "question": "Background check cleared", "type": "YES_NO", "expected_min": None,
         "expected_max": None, "expected_yes_no": True, "expected_answer": None, "weightage": 10},
        {"selection_criteria_id": 13, "question": "System design round", "type": "WEIGHTED", "expected_min": None,
         "expected_max": None, "expected_yes_no": None, "expected_answer": "Can design a multi-service system", "weightage": 25},
    ]
    return answers


def test_the_checklist_opens_with_experience_then_questions_then_criteria():
    items = checklist(job_input())
    assert [(i.number, i.text) for i in items] == [
        (3, "Total years of experience"),       # overall experience opens the call
        (1, "What is your expected annual CTC?"),  # questions grouped by category, in group order
        (2, "What is your notice period?"),
        (4, "Background check cleared"),
        (5, "System design round"),
    ]
    assert [(i.find_out, i.may_skip, i.topic) for i in items] == [
        ("a number", False, ""), ("an answer", False, "Compensation"), ("an answer", False, "Availability"),
        ("yes or no", False, ""), ("a short description", True, "")]


def test_items_are_handed_out_one_at_a_time_and_saved():
    interview = Interview(checklist(job_input()))
    first, marked = interview.next_item()
    assert (first["number"], first["ask_about"], marked) == (3, "Total years of experience", None)
    assert first["items_left_after_this"] == 4 and "skip_rule" not in first
    # Never a preview of the next question: the bot spoke it early, then asked it again.
    assert "coming_up" not in first and "What is your expected annual CTC?" not in str(first)
    interview.candidate_started_speaking()                   # "Three years."
    second, marked = interview.next_item(previous=3)
    assert (second["number"], second["topic"], marked) == (1, "Compensation", (3, ItemStatus.ASKED))


def test_the_bot_cant_jump_ahead_or_skip_a_question():
    interview = Interview(checklist(job_input()))
    interview.next_item()
    again, marked = interview.next_item()                    # asks for more without finishing item 3
    assert (again["number"], marked) == (3, None) and "still the current item" in again["note"]
    again, marked = interview.next_item(previous=1)           # claims an item it was never given
    assert (again["number"], marked) == (3, None)
    again, marked = interview.next_item(previous=3, skipped=True)  # a number criterion can't be skipped
    assert (again["number"], marked) == (3, None) and "can't be skipped" in again["note"]


def test_only_description_criteria_may_be_skipped():
    interview = Interview(checklist(job_input()), {1: ItemStatus.ASKED, 2: ItemStatus.ASKED, 3: ItemStatus.ASKED})
    background, _ = interview.next_item()
    assert background["number"] == 4 and background["may_skip"] is False
    assert interview.next_item(previous=4, skipped=True)[0]["number"] == 4   # refused
    interview.candidate_started_speaking()
    design, marked = interview.next_item(previous=4)
    assert (design["number"], design["may_skip"], marked) == (5, True, (4, ItemStatus.ASKED))
    assert "interview round" in design["skip_rule"]
    done, marked = interview.next_item(previous=5, skipped=True)
    assert done["done"] is True and marked == (5, ItemStatus.SKIPPED) and interview.done


def test_ending_is_refused_while_items_are_left():
    interview = Interview(checklist(job_input()))
    assert interview.end_call(finished=False) is None          # stopping early is always allowed
    refusal = interview.end_call(finished=True)
    assert refusal["success"] is False and "5 item(s) left" in refusal["error"]
    assert interview.end_call(finished=True) is not None
    assert interview.end_call(finished=True) is None           # after two refusals it may end (as stopped early)
    finished = Interview(checklist(job_input()), {n: ItemStatus.ASKED for n in range(1, 6)})
    assert finished.done and finished.end_call(finished=True) is None
    assert finished.next_item()[0]["done"] is True


def test_a_returning_candidate_carries_on_from_the_first_item_left(invited, recorder):
    invitation_id, token = invited
    call, _ = recorder.open_call(token, "model")
    recorder.mark_item(invitation_id, call.id, 1, ItemStatus.ASKED)
    recorder.mark_item(invitation_id, call.id, 1, ItemStatus.SKIPPED)   # a repeat changes nothing
    recorder.mark_item(invitation_id, call.id, 3, ItemStatus.ASKED)
    assert recorder.covered(invitation_id) == {1: ItemStatus.ASKED, 3: ItemStatus.ASKED}
    interview = Interview(checklist(job_input()), recorder.covered(invitation_id))
    assert interview.next_item()[0]["number"] == 2  # 3 (experience) and 1 are done


# ---------- English, clean transcripts, a natural conversation ----------

def test_both_sides_are_transcribed_as_english():
    from pipecat.services.google.gemini_live import llm as gemini_live

    from app.calls import english

    english.use_english_transcription()
    config = gemini_live.AudioTranscriptionConfig()  # what Pipecat builds in _connect
    assert config.language_codes == ["en-IN", "en-US"]
    assert config.mode is None  # VERBATIM (the default): the candidate's exact words are quoted


def test_transcription_markup_is_removed_before_saving():
    from app.calls.recorder import clean_text

    assert clean_text("Do you mean seven to ten lakhs per annum?<no speech>{pause}</span>How many years?") == (
        "Do you mean seven to ten lakhs per annum? How many years?")
    assert clean_text("  <noise>  ") == ""


def test_the_bot_speaks_naturally_in_english_and_never_mentions_the_tools():
    text = build_instruction(call_input())
    assert "Always speak English" in text and "every reply as English" in text
    assert 'Never mention items, numbers, checklists, functions, tools or "next item"' in text
    assert "react briefly and naturally" in text and "coming_up" not in text
    assert "call next_item FIRST, silently, before saying anything" in text
    assert "politely ask them to say it again, once" in text


def test_an_item_counts_as_asked_only_after_the_candidate_replies():
    """Call 9 reported "Background check cleared" done in a burst, without asking it."""
    interview = Interview(checklist(job_input()), {1: ItemStatus.ASKED, 2: ItemStatus.ASKED, 3: ItemStatus.ASKED})
    interview.candidate_started_speaking()                   # speech before the item was handed out
    assert interview.next_item()[0]["number"] == 4
    refused, marked = interview.next_item(previous=4)        # no reply since: not asked
    assert (refused["number"], marked) == (4, None) and "hasn't replied since" in refused["note"]
    interview.candidate_started_speaking()                   # "Yes, it's cleared."
    design, marked = interview.next_item(previous=4)
    assert (design["number"], marked) == (5, (4, ItemStatus.ASKED))
    done, marked = interview.next_item(previous=5, skipped=True)  # a skip needs no reply
    assert done["done"] is True and marked == (5, ItemStatus.SKIPPED)


def test_the_bot_says_each_question_once_and_waits():
    text = build_instruction(call_input())
    assert "Say each question once, only in your own words" in text
    assert "Only after the candidate has answered, call next_item" in text
    assert "ask them briefly to confirm" in text
