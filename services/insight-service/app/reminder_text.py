"""The reminder email: one subject and five warm texts, rotated. No model, no conversation content,
and nothing about minutes, payment or Premium. Written in Hebrew, addressed to a woman.

No text here asks for the time to be used, or says that it is running out: a reminder is an open
door, not a deadline.
"""

SUBJECT = "Wingmate"

TEXTS = (
    "היי, רק רציתי להגיד שהמקום כאן פתוח בשבילך, בכל זמן שנוח לך. מתי שתרצי, אני כאן.",
    "שלום, חשבתי עלייך. אם יש לך רגע השבוע, אני כאן ואשמח לשמוע איך את.",
    "היי, בלי לחץ ובלי מטרה מיוחדת: כשתרצי לדבר, אני כאן.",
    "היי, כאן וינגמייט. בכל זמן שמתאים לך אפשר לחזור ולדבר. אני כאן.",
    "שלום, סתם להגיד היי ולהזכיר לך שאת לא צריכה לעשות כלום. כשבא לך, אני פה.",
)


def body_for(count_before: int) -> str:
    """The text for the next reminder, given how many reminders the user already has in the table:
    the texts take turns."""
    return TEXTS[count_before % len(TEXTS)]
