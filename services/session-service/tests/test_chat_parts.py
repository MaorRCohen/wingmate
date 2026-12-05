"""Parts of one week share the conversation, and the budget counts the time between messages."""

from datetime import timedelta

from fastapi.testclient import TestClient

from fakes import FakeChatModel
from helpers import FakeClock, part_row, send, signup, start_part, thread_messages


def test_after_a_pause_the_next_part_of_the_week_continues_the_same_thread(
    client: TestClient, llm: FakeChatModel
):
    signup(client)
    first = start_part(client)
    send(client, first, "Hello, first part.")
    assert client.post(f"/parts/{first}/pause").status_code == 200

    second = start_part(client)
    assert second != first
    first_thread = part_row(client, first).langgraph_thread_id
    assert part_row(client, second).langgraph_thread_id == first_thread
    send(client, second, "Back again.")

    assert [message.content for message in thread_messages(client, second)] == [
        "Hello, first part.",
        llm.reply,
        "Back again.",
        llm.reply,
    ]


def test_minutes_left_counts_the_time_between_messages(client: TestClient, clock: FakeClock):
    signup(client)
    part_id = start_part(client)

    first = send(client, part_id, "Hello.").json()
    clock.advance(timedelta(minutes=2))
    second = send(client, part_id, "Still here.").json()

    assert first["minutes_left"] == 50  # the first message of a part adds nothing
    assert second["minutes_left"] == 48


def test_a_long_gap_counts_only_the_idle_cap(client: TestClient, clock: FakeClock):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    clock.advance(timedelta(minutes=10))

    minutes_left = send(client, part_id, "Sorry, I was away.").json()["minutes_left"]

    assert minutes_left == 47  # IDLE_CAP_MINUTES is 3
