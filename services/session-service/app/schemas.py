"""Request and response bodies. Errors are not defined here: they use wingmate_common errors."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

from app.memories import MEMORY_TEXT_MAX, MemoryKind
from app.preferences import (
    DEFAULT_ADDRESS_FORM,
    AddressForm,
    Avatar,
    Theme,
)


def _normalize_email(value: Any) -> Any:
    return value.strip().lower() if isinstance(value, str) else value


Email = Annotated[EmailStr, BeforeValidator(_normalize_email)]
# The name the user gives (optional). Stripped; 1 to 40 characters after stripping.
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class _RequestBody(BaseModel):
    # Unknown fields are rejected, so nothing (such as is_synthetic) can be set by a client.
    model_config = ConfigDict(extra="forbid")


class SignupIn(_RequestBody):
    email: Email
    password: str = Field(min_length=8)
    birth_date: date
    confirm_18: Literal[True]
    consent: Literal[True]
    # Reminder emails are on only when this is true. Accepting the Terms never turns them on. Leave
    # it out (false) to start with reminders off; PATCH /me/email-preferences changes it later.
    reminder_consent: bool = Field(
        default=False,
        description=(
            "Turns on reminder emails. Optional, false by default. Accepting the Terms alone "
            "never enables emails."
        ),
    )
    address_form: AddressForm = Field(
        default=DEFAULT_ADDRESS_FORM,
        description=(
            "How the persona addresses the user in Hebrew: m (masculine), f (feminine) or p "
            "(plural, the polite form). Optional, p by default; changed later in settings."
        ),
    )
    display_name: DisplayName | None = Field(
        default=None,
        description=(
            "The name the user wants to be called in the app. Optional; 1 to 40 characters. "
            "Shown in the app only: never sent to the persona or any model."
        ),
    )


class LoginIn(_RequestBody):
    email: Email
    password: str = Field(min_length=1)


class AccountDeleteIn(_RequestBody):
    password: str = Field(min_length=1)  # asked again: a stolen cookie alone cannot delete


class PreferencesIn(_RequestBody):
    """The choices to change. A field left out stays as it is. A field sent as null is refused,
    except display_name: null clears the name."""

    address_form: AddressForm | None = None
    theme: Theme | None = None
    avatar: Avatar | None = None
    # A demo flag: accepted only while DEMO_PREMIUM_TOGGLE is on (see the route).
    is_premium: bool | None = None
    display_name: DisplayName | None = None  # null clears it
    onboarding_done: Literal[True] | None = None  # the tutorial is done; it is never set back

    @model_validator(mode="after")
    def no_explicit_null(self) -> PreferencesIn:
        for name in self.model_fields_set:
            if name != "display_name" and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class MeOut(BaseModel):
    # Deliberately no password_hash: the profile is the only account data a client sees.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    birth_year: int
    consent_at: datetime
    terms_version: str
    address_form: AddressForm
    theme: Theme
    avatar: Avatar
    is_premium: bool  # the demo flag; there is no payment behind it
    reminder_consent: bool  # the reminder emails switch (PATCH /me/email-preferences)
    display_name: str | None  # shown in the app only, never sent to the persona
    onboarding_done: bool  # the tutorial is finished or skipped


class TermsOut(BaseModel):
    version: str
    text: str


class BudgetOut(BaseModel):
    minutes_left: int  # this week, rounded down
    next_reset_at: datetime
    active_part_id: uuid.UUID | None
    week_closed: bool
    in_crisis: bool  # the week's latest part is in crisis: only a check-in clears it
    crisis_part_id: uuid.UUID | None  # that part, when in_crisis; the check-in is sent for it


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


class ChatIn(_RequestBody):
    part_id: uuid.UUID  # must be the user's own active part
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class QuestionAnswerIn(_RequestBody):
    """Passed on to knowledge-service as it is. The user is always the signed-in one."""

    question_id: int
    text: str


class ResearchCitationOut(BaseModel):
    """A research source the reply cites. `id` is the label in the text, such as R1."""

    id: str
    kind: Literal["research"]
    title: str
    url: str | None
    evidence_level: str
    excerpt: str


class MemoryCitationOut(BaseModel):
    """A memory the reply cites. `id` is the label in the text, such as M1. `date` is its day."""

    id: str
    kind: Literal["memory"]
    text: str
    date: date


CitationOut = Annotated[ResearchCitationOut | MemoryCitationOut, Field(discriminator="kind")]


class TimeNoticeOut(BaseModel):
    """The one-time notice at 10 minutes or less. premium_link is absent after a risk alert."""

    text: str
    premium_link: str | None = None


class ChatReplyOut(BaseModel):
    type: Literal["reply"] = "reply"
    text: str
    show_discreet_line: bool  # the ERAN line, shown discreetly (history verdict or careful mode)
    minutes_left: int
    week_closed: bool
    citations: list[CitationOut]
    # Set only when this reply used up the week's free minutes, and no safety alert is in the part.
    week_end_message: str | None = None
    # Set once a week, the first reply at 10 minutes or less. Not for Premium users.
    time_notice: TimeNoticeOut | None = None


class ChatStopOut(BaseModel):
    type: Literal["stop"] = "stop"
    text: str  # the fixed stop text, never generated by the model


ChatOut = Annotated[ChatReplyOut | ChatStopOut, Field(discriminator="type")]


class WeekSummaryOut(BaseModel):
    week_id: uuid.UUID
    starts_on: date
    minutes_used: int  # the budget less the minutes left, as /budget counts them
    parts: int


class JourneyFeelingOut(BaseModel):
    """A feeling as the journey shows it: the id, its Hebrew label, and its group."""

    id: str
    label: str
    group: Literal["hard", "good", "unclear"]


class JourneyTaskOut(BaseModel):
    text: str
    status: Literal["open", "done", "skipped"]


class JourneyWeekOut(WeekSummaryOut):
    """A week of the journey. feelings, topics and task are null when insight-service could not be
    reached; otherwise feelings and topics are lists (possibly empty) and task is null when the
    week agreed none."""

    feelings: list[JourneyFeelingOut] | None
    topics: list[str] | None
    task: JourneyTaskOut | None


class HistoryMessageOut(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    created_at: datetime
    citations: list[CitationOut] = Field(default_factory=list)  # only on assistant replies


class WeekConversationOut(BaseModel):
    messages: list[HistoryMessageOut]


MemoryText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MEMORY_TEXT_MAX),
]


class MemoryOut(BaseModel):
    """One thing the assistant knows about the user, as the "What I Know About You" page."""

    model_config = ConfigDict(from_attributes=True)

    key: str
    kind: str  # fact / goal / preference / feeling
    text: str
    source: str  # "from a conversation" or "edited by you"
    created_at: datetime
    updated_at: datetime


class MemoryEditIn(_RequestBody):
    text: MemoryText


class NewFactIn(_RequestBody):
    """One fact from insight-service. `source_part_id` is checked as an id, not kept.

    `source` is where the fact came from: a conversation (the default), or a tip the user gave in
    their own words ("user", stored as "from you").
    """

    kind: MemoryKind
    text: MemoryText
    source_part_id: uuid.UUID
    source: Literal["conversation", "user"] = "conversation"


class NewFactsIn(_RequestBody):
    facts: list[NewFactIn] = Field(max_length=20)


class CitedCardOut(BaseModel):
    card_id: int
    title: str


class TranscriptMessageOut(BaseModel):
    """One message of a part, for insight-service. A user message has a reaction; a reply has the
    research cards it cites. The other fields are null, or empty, for that role."""

    role: Literal["user", "assistant"]
    text: str
    at: datetime | None  # when the message was written; None only for a message stored before that
    reaction: str | None  # user messages: none, wants_help or no_help
    cited_card_ids: list[int]  # assistant messages: the research cards cited; empty for a user
    cited_cards: list[CitedCardOut]  # the same cards, with the titles the reply showed


class PausedPartOut(BaseModel):
    user_id: uuid.UUID
    part_id: uuid.UUID
    week_id: uuid.UUID


class ClosedWeekOut(BaseModel):
    user_id: uuid.UUID
    week_id: uuid.UUID


class ReminderCandidateOut(BaseModel):
    """What insight-service needs to decide about one reminder. No email address: that is fetched
    separately, at send time (see EmailOut)."""

    user_id: uuid.UUID
    registered_at: datetime
    last_conversation_at: datetime | None  # the last message of any part; null when none
    minutes_left: int  # this week, rounded down
    next_reset_at: datetime


class EmailOut(BaseModel):
    email: str


class EmailPreferencesIn(_RequestBody):
    reminders: bool = Field(
        description="True turns reminder emails on; False turns them off. Accepting the Terms "
        "alone never turns them on."
    )


class EmailPreferencesOut(BaseModel):
    reminders: bool


class ProgressEmailOut(BaseModel):
    """Whether the progress email may be asked for now, and the talk weeks it is measured on."""

    eligible: bool
    weeks_with_talks: int  # the weeks of talks so far
    weeks_needed: int  # the talk weeks still to go before the next email (0 when eligible)


class PartTranscriptOut(BaseModel):
    user_id: uuid.UUID
    week_id: uuid.UUID
    status: Literal["active", "paused", "closed"]
    messages: list[TranscriptMessageOut]  # this part's messages, oldest first
    agreed_task: str | None  # the week's agreed task, once a wrap-up agreed one
