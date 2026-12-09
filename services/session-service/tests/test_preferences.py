"""The UI choices an account keeps: address form (set at signup, changeable in settings), world
(theme), avatar, and the demo Premium switch. Synthetic data only (persona "Noa").

Premium is a demo flag: there is no payment. PATCH /me/preferences sets it only when the server's
DEMO_PREMIUM_TOGGLE is on; otherwise the request is refused and nothing else in it is written.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import User
from app.settings import Settings
from helpers import NOA_EMAIL, assert_error_format, begin_deleting, signup

PREFERENCES = "/me/preferences"
THEMES = [
    "aurora",
    "holographic",
    "bioluminescent",
    "pearl_pink",
    "lilac_nebula",
    "sky_glass",
]
AVATARS = [
    "orb",
    "lion",
    "lioness",
    "dolphin",
    "parrot",
    "dog",
    "cat",
    "rabbit",
    "owl",
    "turtle",
    "horse",
    "penguin",
]
REMOVED_AVATARS = ["whale", "eagle"]


def stored(client: TestClient) -> tuple[str, str, str, bool]:
    """The four stored preferences of Noa: address form, theme, avatar, is_premium."""
    with Session(client.app.state.engine) as session:
        row = session.execute(
            select(User.address_form, User.theme, User.avatar, User.is_premium).where(
                User.email == NOA_EMAIL
            )
        ).one()
    return tuple(row)


def patch(client: TestClient, **fields: object):
    return client.patch(PREFERENCES, json=fields)


# --- signup ----------------------------------------------------------------------------------


def test_signup_without_an_address_form_is_the_polite_plural(client: TestClient):
    response = signup(client)

    assert response.status_code == 201
    body = response.json()
    assert body["address_form"] == "p"
    assert body["theme"] == "aurora"
    assert body["avatar"] == "orb"
    assert body["is_premium"] is False
    assert body["reminder_consent"] is False
    assert stored(client) == ("p", "aurora", "orb", False)


@pytest.mark.parametrize("form", ["m", "f", "p"])
def test_signup_keeps_the_address_form_chosen(client: TestClient, form: str):
    response = signup(client, address_form=form)

    assert response.status_code == 201
    assert response.json()["address_form"] == form
    assert stored(client)[0] == form


def test_signup_with_an_unknown_address_form_is_422_and_no_account_is_made(client: TestClient):
    response = signup(client, address_form="x")

    assert response.status_code == 422
    assert_error_format(response.json())
    assert response.json()["error"]["code"] == "validation_error"
    assert client.get("/me").status_code == 401  # not signed in: no account was created


# --- GET /me ---------------------------------------------------------------------------------


def test_me_shows_the_preferences_with_their_defaults(client: TestClient):
    signup(client)

    body = client.get("/me").json()

    assert body["address_form"] == "p"
    assert body["theme"] == "aurora"
    assert body["avatar"] == "orb"
    assert body["is_premium"] is False


# --- PATCH /me/preferences: the address form, the world and the avatar -----------------------


@pytest.mark.parametrize("form", ["m", "f", "p"])
def test_patch_sets_the_address_form(client: TestClient, form: str):
    signup(client)

    response = patch(client, address_form=form)

    assert response.status_code == 200
    assert response.json()["address_form"] == form
    assert stored(client) == (form, "aurora", "orb", False)


@pytest.mark.parametrize("theme", THEMES)
def test_patch_sets_each_world(client: TestClient, theme: str):
    signup(client)

    response = patch(client, theme=theme)

    assert response.status_code == 200
    assert response.json()["theme"] == theme
    assert stored(client)[1] == theme


@pytest.mark.parametrize("avatar", AVATARS)
def test_patch_sets_each_avatar(client: TestClient, avatar: str):
    signup(client)

    response = patch(client, avatar=avatar)

    assert response.status_code == 200
    assert response.json()["avatar"] == avatar
    assert stored(client)[2] == avatar


@pytest.mark.parametrize("avatar", REMOVED_AVATARS)
def test_patch_with_a_removed_avatar_is_422_and_changes_nothing(client: TestClient, avatar: str):
    signup(client)

    response = patch(client, avatar=avatar)

    assert response.status_code == 422
    assert_error_format(response.json())
    assert stored(client) == ("p", "aurora", "orb", False)


def test_patch_returns_the_profile_as_get_me_does(client: TestClient):
    signup(client)

    patched = patch(client, theme="sky_glass", avatar="rabbit").json()

    assert patched == client.get("/me").json()


def test_an_empty_patch_changes_nothing(client: TestClient):
    signup(client)

    response = patch(client)

    assert response.status_code == 200
    assert stored(client) == ("p", "aurora", "orb", False)


@pytest.mark.parametrize(
    "body",
    [
        {"theme": "neon"},
        {"avatar": "fox"},
        {"address_form": "x"},
        {"theme": None},  # an explicit null is not an unset field: it is refused
        {"address_form": None},
        {"surprise": True},  # unknown fields are refused, as at signup
    ],
)
def test_patch_with_an_unknown_value_is_422_and_changes_nothing(client: TestClient, body: dict):
    signup(client)

    response = client.patch(PREFERENCES, json=body)

    assert response.status_code == 422
    assert_error_format(response.json())
    assert stored(client) == ("p", "aurora", "orb", False)


def test_patch_without_a_cookie_is_401(client: TestClient):
    signup(client)
    client.cookies.clear()

    response = patch(client, theme="sky_glass")

    assert response.status_code == 401
    assert_error_format(response.json())


def test_patch_for_an_account_being_deleted_is_409_and_writes_nothing(client: TestClient):
    user_id = signup(client).json()["id"]
    begin_deleting(client, user_id)

    response = patch(client, theme="sky_glass")

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "account is being deleted"
    assert stored(client) == ("p", "aurora", "orb", False)


# --- is_premium: the demo switch -------------------------------------------------------------


def test_is_premium_is_refused_with_a_structured_403_while_the_switch_is_off(client: TestClient):
    signup(client)

    response = patch(client, is_premium=True)

    assert response.status_code == 403
    body = response.json()
    assert_error_format(body)
    assert body["error"]["code"] == "forbidden"
    assert stored(client)[3] is False


def test_a_refused_premium_change_writes_none_of_the_other_fields(client: TestClient):
    signup(client)

    response = patch(client, theme="sky_glass", is_premium=True)

    assert response.status_code == 403
    assert stored(client) == ("p", "aurora", "orb", False)


def test_is_premium_is_set_while_the_switch_is_on(
    client: TestClient, settings: Settings
):
    settings.demo_premium_toggle = True
    signup(client)

    on = patch(client, is_premium=True)
    assert on.status_code == 200
    assert on.json()["is_premium"] is True
    assert stored(client)[3] is True

    off = patch(client, is_premium=False)
    assert off.status_code == 200
    assert off.json()["is_premium"] is False
    assert stored(client)[3] is False
