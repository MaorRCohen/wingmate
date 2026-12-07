from fastapi.testclient import TestClient

# The exact text the product owner approved. Changing it means a new TERMS_VERSION. The email
# section is a draft until the product owner approves it.
APPROVED_TERMS_TEXT = (
    "Wingmate is only for people aged 18 or older. By creating an account, you confirm that you "
    "are at least 18 and that the date of birth you entered is true. If you provide false age "
    "information, you are responsible for that misrepresentation, and Wingmate is not responsible "
    "for use of the service in breach of this requirement. If we learn that an account belongs to "
    "someone under 18, we will close it and delete its data. "
    "Emails are optional and separate from these terms: you can leave the email box unticked when "
    "you sign up. If you tick it, we may send you reminder emails, and a progress email when you "
    "ask for one. A progress email may include details of your conversations, so tick the box only "
    "if you are comfortable with that."
)


def test_terms_are_public_and_return_the_version_and_exact_text(client: TestClient):
    response = client.get("/terms")

    assert response.status_code == 200
    assert response.json() == {"version": "2026-12-07", "text": APPROVED_TERMS_TEXT}
