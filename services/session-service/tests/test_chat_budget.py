"""The message that uses up the week's budget closes the week and tells insight-service once."""

from datetime import timedelta
from unittest.mock import Mock

import httpx
from fastapi.testclient import TestClient

from helpers import FakeClock, send, signup, start_part, week_id_of_part


def test_the_message_that_uses_up_the_budget_closes_the_week_and_tells_insight_once(
    client: TestClient, insight: Mock, clock: FakeClock
):
    user_id = signup(client).json()["id"]
    part_id = start_part(client)
    send(client, part_id, "Hello.")

    flags = []
    for _ in range(17):  # 17 gaps of 3 minutes: 51 minutes, capped at the 50 of the budget
        clock.advance(timedelta(minutes=3))
        flags.append(send(client, part_id, "Still talking.").json()["week_closed"])

    assert flags == [False] * 16 + [True]
    assert insight.week_closed.call_count == 1
    kwargs = insight.week_closed.call_args.kwargs
    assert (str(kwargs["user_id"]), str(kwargs["week_id"])) == (
        user_id,
        str(week_id_of_part(client, part_id)),
    )
    # The closing message still got a reply, and the week and its part are now closed.
    response = send(client, part_id, "One more.")
    assert response.status_code == 409
    assert response.json()["error"]["message"] == "part is not active"
    assert client.post("/parts").status_code == 409
    assert insight.week_closed.call_count == 1


def test_the_closing_reply_reports_no_minutes_left(client: TestClient, clock: FakeClock):
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    for _ in range(16):
        clock.advance(timedelta(minutes=3))
        send(client, part_id, "Still talking.")
    clock.advance(timedelta(minutes=3))

    body = send(client, part_id, "Last one.").json()

    assert body["type"] == "reply"
    assert body["minutes_left"] == 0
    assert body["week_closed"] is True


def test_insight_being_down_does_not_fail_the_chat(
    client: TestClient, insight: Mock, clock: FakeClock
):
    insight.week_closed.side_effect = httpx.ConnectError("insight-service is down")
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Hello.")
    for _ in range(16):
        clock.advance(timedelta(minutes=3))
        send(client, part_id, "Still talking.")
    clock.advance(timedelta(minutes=3))

    response = send(client, part_id, "Last one.")

    assert response.status_code == 200
    assert response.json()["week_closed"] is True
    assert insight.week_closed.call_count == 1


def test_a_normal_message_does_not_notify_insight(client: TestClient, insight: Mock):
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "Hello.")

    insight.week_closed.assert_not_called()
