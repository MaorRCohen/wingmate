"""The last 10 minutes of the week, as the user sees them: a one-time system notice. It is not a
model reply, so the texts are constants here. The agent's wrap-up is in app/agent/prompts.py.

The notice is shown once per week, when the minutes left first drop to NOTICE_MINUTES or less. It
never goes to a Premium user, and not on the reply that closes the week. After a risk alert in the
part it has no Premium link: the help comes first, and nothing is offered after it.
"""

from __future__ import annotations

from dataclasses import dataclass

NOTICE_MINUTES = 10
PREMIUM_LINK = "/premium"
NOTICE_TEXT = "נשארו לנו עוד 10 דקות השבוע 💙 אם רוצים יותר זמן, אפשר לעבור ל-Premium 😊"
NOTICE_TEXT_AFTER_ALERT = "נשארו לנו עוד 10 דקות השבוע 💙"


@dataclass(frozen=True)
class TimeNotice:
    text: str
    premium_link: str | None  # None after a risk alert in the part


def time_notice(*, after_alert: bool) -> TimeNotice:
    if after_alert:
        return TimeNotice(text=NOTICE_TEXT_AFTER_ALERT, premium_link=None)
    return TimeNotice(text=NOTICE_TEXT, premium_link=PREMIUM_LINK)
