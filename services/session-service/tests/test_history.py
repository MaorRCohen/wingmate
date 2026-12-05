"""Conversation history: list weeks, read one week's conversation, delete it. Own data only."""

import uuid
from datetime import timedelta

from fastapi.testclient import TestClient

from fakes import FakeChatModel
from helpers import (
    FakeClock,
    NOA_SECOND_EMAIL,
    assert_error_format,
    send,
    signup,
    start_part,
    thread_messages,
    week_id_of_part,
)


def test_weeks_are_listed_newest_first_with_minutes_and_parts(client: TestClient, clock: FakeClock):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    clock.advance(timedelta(minutes=2))
    send(client, part_id, "Still here.")

    [week] = client.get("/history/weeks").json()
    assert week == {
        "week_id": str(week_id_of_part(client, part_id)),
        "starts_on": "2026-12-03",
        "minutes_used": 2,
        "parts": 1,
    }

    # The next week starts at local midnight on the signup weekday. The session token lasts 7 days
    # from sign-in, so this stays just inside it.
    clock.advance(timedelta(days=6, hours=23))
    next_part = start_part(client)
    send(client, next_part, "A new week.")

    weeks = client.get("/history/weeks").json()
    assert [(week["starts_on"], week["minutes_used"]) for week in weeks] == [
        ("2026-12-10", 0),
        ("2026-12-03", 2),
    ]


def test_a_week_conversation_is_read_only_and_in_order(client: TestClient, llm: FakeChatModel):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    send(client, part_id, "Goodbye for now.")
    week_id = week_id_of_part(client, part_id)

    first = client.get(f"/history/weeks/{week_id}")
    second = client.get(f"/history/weeks/{week_id}")

    assert first.status_code == 200
    assert first.json() == second.json()
    messages = first.json()["messages"]
    assert [(message["role"], message["text"]) for message in messages] == [
        ("user", "Hello."),
        ("assistant", llm.reply),
        ("user", "Goodbye for now."),
        ("assistant", llm.reply),
    ]
    assert all(set(message) == {"role", "text", "created_at", "citations"} for message in messages)
    assert all(message["citations"] == [] for message in messages)  # no sources in these replies


def test_deleting_a_week_conversation_keeps_the_week_and_its_minutes(
    client: TestClient, clock: FakeClock
):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    clock.advance(timedelta(minutes=3))
    send(client, part_id, "Still here.")
    week_id = week_id_of_part(client, part_id)

    response = client.delete(f"/history/weeks/{week_id}")

    assert response.status_code == 204
    assert client.get(f"/history/weeks/{week_id}").json() == {"messages": []}
    assert thread_messages(client, part_id) == []
    [week] = client.get("/history/weeks").json()
    assert (week["week_id"], week["minutes_used"]) == (str(week_id), 3)


def test_another_users_week_is_404_and_stays_untouched(client: TestClient, app):
    signup(client)
    other = TestClient(app)
    signup(other, email=NOA_SECOND_EMAIL)
    other_part = start_part(other)
    send(other, other_part, "Mine only.")
    other_week = week_id_of_part(other, other_part)

    for response in (
        client.get(f"/history/weeks/{other_week}"),
        client.delete(f"/history/weeks/{other_week}"),
        client.get(f"/history/weeks/{uuid.uuid4()}"),
    ):
        assert response.status_code == 404
        assert_error_format(response.json())

    assert client.get("/history/weeks").json() == []
    assert len(other.get(f"/history/weeks/{other_week}").json()["messages"]) == 2
