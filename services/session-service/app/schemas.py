"""Request and response bodies. Errors are not defined here: they use wingmate_common errors."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field


def _normalize_email(value: Any) -> Any:
    return value.strip().lower() if isinstance(value, str) else value


Email = Annotated[EmailStr, BeforeValidator(_normalize_email)]


class _RequestBody(BaseModel):
    # Unknown fields are rejected, so nothing (such as is_synthetic) can be set by a client.
    model_config = ConfigDict(extra="forbid")


class SignupIn(_RequestBody):
    email: Email
    password: str = Field(min_length=8)
    birth_date: date
    confirm_18: Literal[True]
    consent: Literal[True]


class LoginIn(_RequestBody):
    email: Email
    password: str = Field(min_length=1)


class MeOut(BaseModel):
    # Deliberately no password_hash: the profile is the only account data a client sees.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    birth_year: int
    consent_at: datetime
    terms_version: str


class TermsOut(BaseModel):
    version: str
    text: str


class BudgetOut(BaseModel):
    minutes_left: int  # this week, rounded down
    next_reset_at: datetime
    active_part_id: uuid.UUID | None
    week_closed: bool


class PartOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str  # active / paused / closed
    started_at: datetime
    ended_at: datetime | None


class CheckInIn(_RequestBody):
    part_id: uuid.UUID  # must be the user's own active part
    score: int = Field(ge=0, le=10)


class CheckInOut(BaseModel):
    band: Literal["help", "careful", "normal"]
    message: str | None  # the thanks text in the help band, otherwise nothing
