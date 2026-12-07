"""The email box at signup, and what insight-service may read about it. Synthetic data only ("Noa").

The box is separate from the terms: it is optional, unticked by default, and stored on the account.
The address leaves session only through /internal/users/{id}/email, and only for a user who ticked.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import User, Week
from helpers import (
    NOA_EMAIL,
    NOA_SECOND_EMAIL,
    NOW,
    TEST_INTERNAL_TOKEN,
    FakeClock,
    assert_error_format,
    begin_deleting,
    part_row,
    send,
    signup,
    start_part,
)

CANDIDATES = "/internal/reminder-candidates"
ONE_WEEK = timedelta(days=7)
NEXT_RESET = datetime(2026, 12, 9, 22, 0, tzinfo=UTC)  # Thu 2026-12-10 00:00 in Israel


@pytest.fixture(autouse=True)
def server_token(internal: dict[str, str]) -> None:
    """Sets INTERNAL_TOKEN, the server's side of the token the calls below send."""


def internal_get(client: TestClient, path: str, **params: Any) -> Any:
    return client.get(path, params=params, headers={"X-Internal-Token": TEST_INTERNAL_TOKEN})


def stored_consent(client: TestClient, email: str) -> bool:
    with Session(client.app.state.engine) as session:
        return session.scalar(select(User.email_consent).where(User.email == email))


def user_id_of(client: TestClient, email: str) -> uuid.UUID:
    with Session(client.app.state.engine) as session:
        return session.scalar(select(User.id).where(User.email == email))


def moment(text: str) -> datetime:
    """A time from the JSON answer, as a moment (the answer may use Z or another offset)."""
    return datetime.fromisoformat(text)


def candidate_for(client: TestClient, email: str) -> dict[str, Any] | None:
    listed = internal_get(client, CANDIDATES).json()
    return next(
        (item for item in listed if item["user_id"] == str(user_id_of(client, email))), None
    )


# --- the box at signup -------------------------------------------------------------------------


def test_the_email_box_is_unticked_when_it_is_left_out(client: TestClient):
    assert signup(client).status_code == 201

    assert stored_consent(client, NOA_EMAIL) is False


def test_a_ticked_email_box_is_stored_and_the_account_is_still_logged_in(client: TestClient):
    response = signup(client, email_consent=True)

    assert response.status_code == 201
    assert stored_consent(client, NOA_EMAIL) is True
    assert client.get("/me").status_code == 200  # signup logs the user in, as before


def test_the_email_box_is_separate_from_the_terms(client: TestClient):
    # Accepting the terms alone (consent true) does not tick the box.
    signup(client, consent=True)

    assert stored_consent(client, NOA_EMAIL) is False


def test_the_email_box_must_be_a_true_or_false_answer(client: TestClient):
    response = signup(client, email_consent="maybe")

    assert response.status_code == 422


def test_the_me_answer_does_not_carry_the_box(client: TestClient):
    # The client sees its own profile as before; the consent is for insight-service's reads.
    signup(client, email_consent=True)

    assert "email_consent" not in client.get("/me").json()


# --- reminder candidates ------------------------------------------------------------------------


def test_the_candidates_list_is_empty_without_consent(client: TestClient):
    signup(client)

    assert internal_get(client, CANDIDATES).json() == []


def test_a_consenting_user_is_a_candidate_with_what_the_reminder_rules_need(client: TestClient):
    signup(client, email_consent=True)

    item = candidate_for(client, NOA_EMAIL)

    assert item["user_id"] == str(user_id_of(client, NOA_EMAIL))
    assert moment(item["registered_at"]) == NOW
    assert item["last_conversation_at"] is None
    assert item["minutes_left"] == 50
    assert moment(item["next_reset_at"]) == NEXT_RESET


def test_the_candidate_answer_carries_no_email_address(client: TestClient):
    signup(client, email_consent=True)

    (item,) = internal_get(client, CANDIDATES).json()

    assert "email" not in item
    assert NOA_EMAIL not in str(item)


def test_the_last_conversation_is_the_last_message_of_any_part(
    client: TestClient, clock: FakeClock
):
    signup(client, email_consent=True)
    part_id = start_part(client)
    send(client, part_id, "Synthetic first message.")
    clock.advance(timedelta(minutes=3))
    send(client, part_id, "Synthetic second message.")

    item = candidate_for(client, NOA_EMAIL)

    assert moment(item["last_conversation_at"]) == NOW + timedelta(minutes=3)
    assert part_row(client, part_id).last_activity_at == NOW + timedelta(minutes=3)


def test_minutes_left_are_counted_from_the_week_row(client: TestClient, clock: FakeClock):
    signup(client, email_consent=True)
    part_id = start_part(client)
    send(client, part_id, "Synthetic first message.")
    clock.advance(timedelta(minutes=3))
    send(client, part_id, "Synthetic second message.")  # 3 minutes counted: 47 left

    assert candidate_for(client, NOA_EMAIL)["minutes_left"] == 47


def test_a_used_up_week_has_no_minutes_left(client: TestClient):
    signup(client, email_consent=True)
    user_id = user_id_of(client, NOA_EMAIL)
    start_part(client)
    with Session(client.app.state.engine) as session:
        session.scalar(select(Week).where(Week.user_id == user_id)).seconds_used = 3000
        session.commit()

    assert candidate_for(client, NOA_EMAIL)["minutes_left"] == 0


def test_a_new_week_starts_at_fifty_minutes_even_after_a_used_up_one(
    client: TestClient, clock: FakeClock
):
    signup(client, email_consent=True)
    user_id = user_id_of(client, NOA_EMAIL)
    start_part(client)
    with Session(client.app.state.engine) as session:
        session.scalar(select(Week).where(Week.user_id == user_id)).seconds_used = 3000
        session.commit()
    clock.advance(ONE_WEEK)  # the reset: the week after has no row yet

    item = candidate_for(client, NOA_EMAIL)

    assert item["minutes_left"] == 50
    assert moment(item["next_reset_at"]) == NEXT_RESET + ONE_WEEK


def test_listing_candidates_creates_no_week_row(client: TestClient):
    signup(client, email_consent=True)

    internal_get(client, CANDIDATES)

    with Session(client.app.state.engine) as session:
        assert session.scalars(select(Week)).all() == []


def test_a_user_being_deleted_is_not_a_candidate(client: TestClient):
    user = signup(client, email_consent=True).json()

    begin_deleting(client, user["id"])

    assert internal_get(client, CANDIDATES).json() == []


def test_the_candidates_need_the_internal_token(client: TestClient):
    signup(client, email_consent=True)

    response = client.get(CANDIDATES, headers={})

    assert response.status_code == 404


# --- the address, at send time ------------------------------------------------------------------


def test_a_consenting_users_address_is_given_to_insight_service(client: TestClient):
    signup(client, email_consent=True)
    user_id = user_id_of(client, NOA_EMAIL)

    response = internal_get(client, f"/internal/users/{user_id}/email")

    assert response.status_code == 200
    assert response.json() == {"email": NOA_EMAIL}


def test_an_address_is_not_given_to_a_user_who_did_not_tick(client: TestClient):
    signup(client)  # not ticked
    user_id = user_id_of(client, NOA_EMAIL)

    response = internal_get(client, f"/internal/users/{user_id}/email")

    assert response.status_code == 404
    assert_error_format(response.json())


def test_an_unknown_user_has_no_address(client: TestClient):
    response = internal_get(client, f"/internal/users/{uuid.uuid4()}/email")

    assert response.status_code == 404


def test_a_user_being_deleted_has_no_address_to_give(client: TestClient):
    user = signup(client, email_consent=True).json()
    begin_deleting(client, user["id"])

    response = internal_get(client, f"/internal/users/{user['id']}/email")

    assert response.status_code == 404


def test_the_address_needs_the_internal_token(client: TestClient):
    signup(client, email_consent=True)
    user_id = user_id_of(client, NOA_EMAIL)

    response = client.get(f"/internal/users/{user_id}/email", headers={})

    assert response.status_code == 404


def test_a_second_account_without_consent_never_shows_up(client: TestClient):
    signup(client, email_consent=True)
    signup(client, email=NOA_SECOND_EMAIL)

    listed = internal_get(client, CANDIDATES).json()

    assert [item["user_id"] for item in listed] == [str(user_id_of(client, NOA_EMAIL))]
    assert stored_consent(client, NOA_SECOND_EMAIL) is False
    assert stored_consent(client, NOA_EMAIL) is True
