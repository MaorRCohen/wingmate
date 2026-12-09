"""The closed list of character strengths that Wingmate's services share (the 24 VIA strengths).

Each strength has a stable English id (what is stored), a Hebrew name and a short Hebrew definition
(what the summary model reads). Each one belongs to one of the six VIA virtues, which the progress
email shows as a group: a friendly Hebrew label and a one-line description.

The list is closed: an id that is not in it is an error, never a new strength. Add one here, in
code, and only with a person's decision.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Strength:
    id: str
    name: str
    definition: str
    group: str  # a Virtue id (see VIRTUES)


@dataclass(frozen=True)
class Virtue:
    id: str
    label: str  # the friendly Hebrew label the progress email shows
    description: str  # one line, in the same friendly voice


VIRTUES: tuple[Virtue, ...] = (
    Virtue("wisdom", "סקרנות", "לנסות דרך חדשה ולשאול שאלות"),
    Virtue("courage", "אומץ", "לעשות משהו גם כשמפחיד"),
    Virtue("humanity", "קרבה לאנשים", "לתת ולקבל חום"),
    Virtue("justice", "שותפות", "לפעול יחד עם אחרים, ולהיות הוגנת"),
    Virtue("temperance", "איזון", "לסלוח, לעצור רגע ולבחור בזהירות"),
    Virtue("transcendence", "תקווה", "להאמין שיהיה טוב יותר"),
)

STRENGTHS: tuple[Strength, ...] = (
    Strength("creativity", "יצירתיות", "מציאת דרכים חדשות ומקוריות לעשות דברים", "wisdom"),
    Strength("curiosity", "סקרנות", "עניין אמיתי בדברים, באנשים ובחוויות חדשות", "wisdom"),
    Strength("judgment", "שיקול דעת", "בחינת דברים מכל צדדיהם לפני החלטה", "wisdom"),
    Strength("love_of_learning", "אהבת למידה", "המשך ללמוד דברים חדשים לאורך זמן", "wisdom"),
    Strength("perspective", "פרספקטיבה", "ראיית התמונה הגדולה ונתינת עצות טובות", "wisdom"),
    Strength("bravery", "אומץ לב", "עמידה מול איום, קושי או כאב ולא בריחה מהם", "courage"),
    Strength("perseverance", "התמדה", "המשך ניסיון גם כשקשה, והשלמה של מה שהתחלתי", "courage"),
    Strength("honesty", "יושרה", "אמירת האמת והצגת עצמי כמו שאני", "courage"),
    Strength("zest", "חיוניות", "התלהבות וגישה לחיים באנרגיה", "courage"),
    Strength("love", "אהבה", "לאפשר לאחרים להיות קרובים, ולהיות קרובה להם", "humanity"),
    Strength("kindness", "חמלה", "עזרה לאחרים ועשיית טוב להם", "humanity"),
    Strength(
        "social_intelligence",
        "אינטליגנציה חברתית",
        "הבנה של רגשות הזולת ושל הדינמיקה בין אנשים",
        "humanity",
    ),
    Strength("teamwork", "עבודת צוות", "עבודה משותפת עם אחרים למטרה אחת", "justice"),
    Strength("fairness", "הוגנות", "יחס צודק לכולם ונתינת הזדמנות שווה", "justice"),
    Strength("leadership", "מנהיגות", "לקיחת יוזמה וארגון אנשים לפעולה משותפת", "justice"),
    Strength("forgiveness", "סליחה", "מתן הזדמנות שנייה לאחרים ולעצמי", "temperance"),
    Strength("humility", "ענווה", "לתת לעשייה לדבר, בלי צורך להתפאר", "temperance"),
    Strength("prudence", "זהירות", "חשיבה לפני פעולה ובחירה בתבונה", "temperance"),
    Strength(
        "self_regulation",
        "ויסות עצמי",
        "שליטה ברגשות ובדחפים, והישארות רגועה",
        "temperance",
    ),
    Strength(
        "appreciation_of_beauty",
        "הערכה ליופי ולמצוינות",
        "שימת לב והתרגשות מיופי, מאומנות ומעשים טובים",
        "transcendence",
    ),
    Strength("gratitude", "הכרת תודה", "זכירה והודיה על דברים טובים שקורים", "transcendence"),
    Strength("hope", "תקווה", "ציפייה לעתיד טוב ועבודה למענו", "transcendence"),
    Strength("humor", "הומור", "מציאת צחוק גם בזמנים קשים ושיתוף אחרים בו", "transcendence"),
    Strength(
        "spirituality",
        "רוחניות",
        "תחושת משמעות ושייכות למשהו גדול מהעצמי",
        "transcendence",
    ),
)

_BY_ID: dict[str, Strength] = {item.id: item for item in STRENGTHS}
_VIRTUE_BY_ID: dict[str, Virtue] = {item.id: item for item in VIRTUES}


def strength(strength_id: str) -> Strength:
    """The strength with this id. An id that is not in the closed list raises ValueError."""
    try:
        return _BY_ID[strength_id]
    except KeyError:
        raise ValueError(f"unknown strength id: {strength_id!r}") from None


def virtue(virtue_id: str) -> Virtue:
    """The group (virtue) with this id. An unknown id raises ValueError."""
    try:
        return _VIRTUE_BY_ID[virtue_id]
    except KeyError:
        raise ValueError(f"unknown virtue id: {virtue_id!r}") from None


def group_of(strength_id: str) -> str:
    """The virtue id a strength belongs to."""
    return strength(strength_id).group
