"""The texts the chat shows on a safety outcome. They are fixed on purpose: do not generate them.

Hebrew, and gender-neutral (no verb or adjective that says whether the user is a woman or a man).
The stop text is the same for a current risk and an imminent one: it gives ERAN, and no emergency
number. The app's own screens show the same help, in the user's address form.
"""

STOP_TEXT = (
    "תודה ששיתפת. מה שנשמע כבד מאוד, ותמיכה מאדם אמיתי זמינה עכשיו. "
    "אני AI, ולכן עוצרים את השיחה לרגע.\n"
    'ער"ן, עזרה ראשונה נפשית: חינם, אנונימי ופתוח 24 שעות ביממה. טלפון 1201, או באתר eran.org.il\n'
    "כשיהיה נוח, אפשר לחזור לשיחה. אני כאן."
)
DISCREET_LINE = "If things feel heavy, ERAN is available 24/7 at 1201."
HELP_THANKS = "תודה שאמרת את האמת. עכשיו אדם אמיתי יכול לעזור יותר ממני."
