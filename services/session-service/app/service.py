"""Account rules: the 18+ check, unique emails and login checks. Routes only map results to HTTP."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clock import Clock
from app.db import User
from app.preferences import DEFAULT_ADDRESS_FORM, AddressForm
from app.security import dummy_hash, hash_password, verify_password
from app.terms import TERMS_VERSION

MINIMUM_AGE = 18


class TooYoung(Exception):
    pass


class EmailTaken(Exception):
    pass


def age_on(birth: date, today: date) -> int:
    """Exact age in whole years. The birthday itself is the day the new age starts."""
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


class AccountService:
    def __init__(self, session: Session, clock: Clock) -> None:
        self._session = session
        self._clock = clock

    def sign_up(
        self,
        email: str,
        password: str,
        birth_date: date,
        reminder_consent: bool = False,
        address_form: AddressForm = DEFAULT_ADDRESS_FORM,
        display_name: str | None = None,
    ) -> User:
        now = self._clock()
        # The UTC date is used for everyone, so the age answer does not depend on the server's zone.
        if age_on(birth_date, now.date()) < MINIMUM_AGE:
            raise TooYoung()
        if self.find_by_email(email) is not None:
            raise EmailTaken()
        user = User(
            email=email,
            password_hash=hash_password(password),
            birth_year=birth_date.year,  # the only part of the birth date that is stored
            consent_at=now,
            terms_version=TERMS_VERSION,
            reminder_consent=reminder_consent,  # never set by accepting the Terms
            address_form=address_form,
            display_name=display_name,  # app only: the persona never receives it
            onboarding_done=False,
            is_synthetic=False,
            created_at=now,
        )
        self._session.add(user)
        try:
            self._session.commit()
        except IntegrityError as exc:
            # Two signups raced past the check above; the unique email index still wins.
            self._session.rollback()
            raise EmailTaken() from exc
        return user

    def authenticate(self, email: str, password: str) -> User | None:
        user = self.find_by_email(email)
        if user is None:
            verify_password(password, dummy_hash())  # same work as a real check
            return None
        return user if verify_password(password, user.password_hash) else None

    def find_by_email(self, email: str) -> User | None:
        return self._session.scalar(select(User).where(User.email == email.lower()))
