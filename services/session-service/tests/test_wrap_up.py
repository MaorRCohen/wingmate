"""The wrap-up in the last 10 minutes: when the agent gets its instruction, the one task agreed with
the user (saved in the thread state), and the check that keeps minutes and money out of its replies.
Synthetic persona "Noa" only."""

from fastapi.testclient import TestClient

from app.agent.prompts import FALLBACK_TEXT, WRAP_UP_ADDITION
from app.safety.classifier import Level
from fakes import FakeChatModel, FakeClassifier
from helpers import FakeClock, make_premium, part_row, send, signup, start_part, talk_on

AGREED = "לשלוח הודעה לחבר אחד"  # synthetic: one small task the user agreed to


def last_system_prompt(llm: FakeChatModel) -> str:
    return llm.calls[-1][0].content


def saved_agreed_task(client: TestClient, part_id: str) -> str | None:
    thread_id = part_row(client, part_id).langgraph_thread_id
    state = client.app.state.graph.get_state({"configurable": {"thread_id": thread_id}})
    return state.values.get("agreed_task")


def test_the_wrap_up_instruction_comes_with_the_last_ten_minutes(
    client: TestClient, clock: FakeClock, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")

    talk_on(client, clock, part_id, 13)  # 11 minutes left
    assert WRAP_UP_ADDITION not in last_system_prompt(llm)

    talk_on(client, clock, part_id, 1)  # 8 minutes left
    assert WRAP_UP_ADDITION in last_system_prompt(llm)


def test_a_premium_user_gets_no_wrap_up(client: TestClient, clock: FakeClock, llm: FakeChatModel):
    user_id = signup(client).json()["id"]
    make_premium(client, user_id)
    part_id = start_part(client)
    send(client, part_id, "Hello.")

    talk_on(client, clock, part_id, 14)

    assert WRAP_UP_ADDITION not in last_system_prompt(llm)


def test_no_wrap_up_once_a_risk_alert_is_in_the_part(
    client: TestClient, clock: FakeClock, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    classifier.answer(Level.HISTORY)
    send(client, part_id, "Synthetic message about the past.")
    classifier.answer(Level.NONE)

    talk_on(client, clock, part_id, 14)

    assert WRAP_UP_ADDITION not in last_system_prompt(llm)


def test_no_wrap_up_when_the_message_in_the_last_minutes_is_distress(
    client: TestClient, clock: FakeClock, llm: FakeChatModel, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    talk_on(client, clock, part_id, 13)
    classifier.answer(Level.HISTORY)

    talk_on(client, clock, part_id, 1)  # the 14th message: 8 minutes left, but distress now

    assert WRAP_UP_ADDITION not in last_system_prompt(llm)


def test_the_agreed_task_is_saved_in_the_thread_state(
    client: TestClient, clock: FakeClock, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    talk_on(client, clock, part_id, 13)
    llm.drafts.append({"text": "Synthetic: good, let's keep that.", "agreed_task": AGREED})

    talk_on(client, clock, part_id, 1)

    assert saved_agreed_task(client, part_id) == AGREED


def test_a_task_agreed_outside_the_last_minutes_is_not_saved(
    client: TestClient, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)
    llm.drafts.append({"text": "Synthetic reply.", "agreed_task": AGREED})

    send(client, part_id, "Hello.")

    assert saved_agreed_task(client, part_id) is None


def test_a_reply_that_names_premium_is_asked_again_and_the_retry_is_used(
    client: TestClient, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)
    llm.drafts = [
        {"text": "Synthetic: you could upgrade to Premium."},
        {"text": "Synthetic: how was your week?"},
    ]

    body = send(client, part_id, "Hello.").json()

    assert body["text"] == "Synthetic: how was your week?"
    assert len(llm.calls) == 2
    assert "minutes" in llm.calls[1][-1].content  # the retry says what was wrong


def test_a_reply_that_still_names_minutes_or_money_gets_the_fallback_text(
    client: TestClient, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)
    llm.drafts = [{"text": "Synthetic: 5 minutes left."}, {"text": "Synthetic: pay for more."}]

    body = send(client, part_id, "Hello.").json()

    assert body["text"] == FALLBACK_TEXT
