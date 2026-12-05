from fastapi.testclient import TestClient

from helpers import NOA_EMAIL, NOA_PASSWORD, SESSION_COOKIE, signup

LOGIN_FAILED = "Invalid email or password"


def login(client: TestClient, email: str, password: str):
    return client.post("/auth/login", json={"email": email, "password": password})


def test_login_with_the_right_password_sets_the_cookie_and_returns_the_profile(
    client: TestClient,
):
    signup(client)
    client.cookies.clear()

    response = login(client, NOA_EMAIL, NOA_PASSWORD)

    assert response.status_code == 200
    assert response.json()["email"] == NOA_EMAIL
    assert SESSION_COOKIE in response.cookies
    assert client.get("/me").status_code == 200


def test_login_matches_the_email_in_any_case(client: TestClient):
    signup(client)
    client.cookies.clear()

    response = login(client, "NOA@example.COM", NOA_PASSWORD)

    assert response.status_code == 200


def test_unknown_email_and_wrong_password_give_the_same_401(client: TestClient):
    signup(client)
    client.cookies.clear()

    wrong_password = login(client, NOA_EMAIL, "wrong-synthetic-password")
    unknown_email = login(client, "nobody@example.com", NOA_PASSWORD)

    for response in (wrong_password, unknown_email):
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthorized"
        assert response.json()["error"]["message"] == LOGIN_FAILED
        assert SESSION_COOKIE not in response.cookies
    assert wrong_password.json()["error"]["message"] == unknown_email.json()["error"]["message"]
