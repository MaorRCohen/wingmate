"""The onboarding flag: false at signup, set to true once the tutorial is finished or skipped, and
never set back. Synthetic data only (persona "Noa").
"""

from fastapi.testclient import TestClient

from helpers import assert_error_format, signup

PREFERENCES = "/me/preferences"


def test_a_new_account_has_not_finished_the_tutorial(client: TestClient):
    response = signup(client)

    assert response.status_code == 201
    assert response.json()["onboarding_done"] is False
    assert client.get("/me").json()["onboarding_done"] is False


def test_the_tutorial_is_marked_done_and_stays_done(client: TestClient):
    signup(client)

    response = client.patch(PREFERENCES, json={"onboarding_done": True})

    assert response.status_code == 200
    assert response.json()["onboarding_done"] is True
    assert client.get("/me").json()["onboarding_done"] is True


def test_the_flag_cannot_be_set_back_to_false(client: TestClient):
    signup(client)
    client.patch(PREFERENCES, json={"onboarding_done": True})

    response = client.patch(PREFERENCES, json={"onboarding_done": False})

    assert response.status_code == 422
    assert_error_format(response.json())
    assert client.get("/me").json()["onboarding_done"] is True


def test_null_is_refused_for_the_flag(client: TestClient):
    signup(client)

    response = client.patch(PREFERENCES, json={"onboarding_done": None})

    assert response.status_code == 422
    assert client.get("/me").json()["onboarding_done"] is False
