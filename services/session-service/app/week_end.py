"""The week-end message: the app's fixed text, shown when a reply uses up the week's free minutes.

It is not a model reply, so the persona never writes it. The reset day is the weekday of signup in
WEEK_TIMEZONE, in Hebrew. The text is one constant, so it can be read and reviewed in one
place.
"""

from __future__ import annotations

WEEK_END_TEMPLATE = (
    "איזה כיף שטוב לך כאן 💙 הדקות החינמיות של השבוע הסתיימו. "
    "אם רוצים להמשיך כבר עכשיו, מנוי Premium פותח לך עוד זמן יחד. "
    "ואם לא, נתראה ב{reset_day}."
)

# Keyed the way datetime.weekday() counts: Monday is 0, Sunday is 6.
HEBREW_WEEKDAY = {
    0: "יום שני",
    1: "יום שלישי",
    2: "יום רביעי",
    3: "יום חמישי",
    4: "יום שישי",
    5: "יום שבת",
    6: "יום ראשון",
}


def week_end_message(reset_weekday: int) -> str:
    """The message for a user whose weeks reset on this weekday (datetime.weekday() numbering)."""
    return WEEK_END_TEMPLATE.format(reset_day=HEBREW_WEEKDAY[reset_weekday])
