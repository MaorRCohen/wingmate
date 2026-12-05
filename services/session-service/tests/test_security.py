import uuid

import pytest

from app.security import hash_password, issue_token, verify_password
from helpers import NOW, NOA_PASSWORD


def test_issue_token_refuses_to_sign_without_a_secret():
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        issue_token(user_id=uuid.uuid4(), secret="", now=NOW)


def test_password_hash_verifies_only_the_right_password():
    stored = hash_password(NOA_PASSWORD)

    assert verify_password(NOA_PASSWORD, stored) is True
    assert verify_password("wrong-synthetic-password", stored) is False
