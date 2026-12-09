"""The progress email as HTML (tables and inline styles, for email clients) and as plain text.

The layout, order and colours follow the mockup (.claude/mockups/progress-email.html). Every value
that comes from a person or from the model is escaped before it goes into HTML. Nothing here
decides a number: it prints what app.progress_report computed.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

from app.progress_report import GroupLine, Report
from app.progress_text import Plan, fill

SUBJECT = "Wingmate · דוח ההתקדמות שלך"
CLOSING_QUESTION = "ממה מכל זה היית רוצה להתחיל? נוכל לדבר על זה בשיחה הבאה"
FOOTER = "שלחנו את המייל כי ביקשת אותו באתר"
FEELINGS_CAPTION = "באיזה חלק מהשיחות הופיעו רגשות קשים ורגשות טובים, בהתחלה לעומת עכשיו"
STRENGTHS_CAPTION = (
    "בכל שיחה אני שם לב לרגעים שבהם את מראה כוח, גם כשקשה. "
    "ככה זה נראה בשבועיים הראשונים לעומת השבועיים האחרונים"
)
GROWTH_LABEL = {"feeling": "רגש חוזר", "task": "משימה פתוחה", "strength": "לצמוח"}
TASK_NONE = "עוד אין משימה"

# The mockup's colours.
CARD = "background:#fffaf6;border:1px solid #f2d6c9;border-radius:12px;color:#3b2a2a;"
BASE = "font-size:17px;line-height:1.7;"
HEADING = "font-size:18px;font-weight:bold;color:#5c1f40;"
MUTED = "font-size:13px;color:#6b5555;"
TILE = "background:#ffe8f4;border-radius:8px;padding:8px;text-align:center;"
TILE_LABEL = "font-size:13px;color:#7a2d55;"
TILE_VALUE = "font-size:20px;font-weight:bold;color:#5c1f40;"
FIRST = "#f2c7b8"
LAST = "#d4537e"
GROWTH_BOX = "background:#fff3d6;border-radius:8px;padding:12px 14px;color:#633806;"
CLOSING_BOX = "background:#c7f0ff;border-radius:8px;padding:12px 14px;color:#0c447c;"


@dataclass(frozen=True)
class Rendered:
    subject: str
    text: str
    html: str


def render(report: Report, texts: dict[str, str], plan: Plan) -> Rendered:
    """Both versions of the email, with every slot filled from the plan's values."""
    filled = {key: fill(text, plan.values) for key, text in texts.items()}
    return Rendered(
        subject=SUBJECT,
        text=_plain(report, filled),
        html=_html(report, filled),
    )


def _percent(share: float) -> int:
    return round(share * 100)


def _html(report: Report, filled: dict[str, str]) -> str:
    body = "".join(
        [
            _header(report),
            _summary_block(report, filled["summary"]),
            _section("השיחה האחרונה", _p(filled["last_talk"])),
            _feelings_block(report),
            _strengths_block(report, filled),
            _helped_block(filled),
            _growth_block(report, filled),
            _closing_block(),
        ]
    )
    return (
        '<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8">'
        "<title>Wingmate · דוח ההתקדמות שלך</title></head>"
        '<body style="margin:0;padding:24px;background:#f4eee9;font-family:Arial,sans-serif">'
        '<table role="presentation" width="580" align="center" cellpadding="0" cellspacing="0" '
        f'style="{CARD}{BASE}">{body}</table></body></html>'
    )


def _header(report: Report) -> str:
    return (
        '<tr><td style="background:#ffd1f0;padding:18px 22px;border-radius:12px 12px 0 0">'
        '<div style="font-size:14px;color:#7a2d55">Wingmate · דוח התקדמות</div>'
        '<div style="font-size:22px;font-weight:bold;color:#5c1f40">'
        f"היי, הנה {report.weeks} השבועות שלך</div></td></tr>"
    )


def _summary_block(report: Report, summary: str) -> str:
    tiles = "".join(
        [
            _tile("שיחות", str(report.talks)),
            _tile("משימות שעמדת בהן", _tasks_value(report)),
            _tile("שבועות", str(report.weeks)),
        ]
    )
    return (
        '<tr><td style="padding:18px 22px">'
        f'<div style="{HEADING}">בקצרה</div>'
        f'<p style="margin:0 0 12px">{escape(summary)}</p>'
        '<table role="presentation" width="100%" cellspacing="8" cellpadding="0"><tr>'
        f"{tiles}</tr></table></td></tr>"
    )


def _tasks_value(report: Report) -> str:
    if report.tasks_total == 0:
        return TASK_NONE
    return f"{report.tasks_done} מתוך {report.tasks_total}"


def _tile(label: str, value: str) -> str:
    return (
        f'<td style="{TILE}"><div style="{TILE_LABEL}">{escape(label)}</div>'
        f'<div style="{TILE_VALUE}">{escape(value)}</div></td>'
    )


def _section(title: str, body: str) -> str:
    heading = f'<div style="{HEADING}">{escape(title)}</div>'
    return f'<tr><td style="padding:0 22px 18px">{heading}{body}</td></tr>'


def _p(text: str, extra: str = "") -> str:
    return f'<p style="margin:0 0 12px;{extra}">{escape(text)}</p>'


def _feelings_block(report: Report) -> str:
    rows = "".join(
        [
            _bar_row("רגשות קשים", report.hard_examples, report.hard.first, report.hard.last),
            _bar_row("רגשות טובים", report.good_examples, report.good.first, report.good.last),
        ]
    )
    legend = (
        f'<div style="{MUTED}margin-bottom:6px">'
        f'<span style="display:inline-block;width:12px;height:12px;background:{FIRST}"></span> '
        "בהתחלה &nbsp; "
        f'<span style="display:inline-block;width:12px;height:12px;background:{LAST}"></span> '
        "עכשיו</div>"
    )
    caption = _p(FEELINGS_CAPTION)
    return _section(
        "איך הרגשת",
        caption
        + legend
        + f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>',
    )


def _bar_row(label: str, examples: str, first: float, last: float) -> str:
    sub = f'<div style="{MUTED}">{escape(examples)}</div>' if examples else ""
    return (
        '<tr><td width="150" style="padding:6px 10px 6px 0">'
        f"<b>{escape(label)}</b>{sub}</td><td>{_bars(first, last)}</td></tr>"
    )


def _bars(first: float, last: float) -> str:
    return (
        f'<div style="height:10px;width:{_percent(first)}%;background:{FIRST};'
        'margin-bottom:4px"></div>'
        f'<div style="height:10px;width:{_percent(last)}%;background:{LAST}"></div>'
    )


def _strengths_block(report: Report, filled: dict[str, str]) -> str:
    if not report.groups:
        return ""
    rows = "".join(_group_row(line) for line in report.groups)
    body = (
        _p(STRENGTHS_CAPTION)
        + f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>'
        + _p(filled.get("strengths", ""), "margin-top:12px")
    )
    return _section("החוזקות שראיתי אצלך", body)


def _group_row(line: GroupLine) -> str:
    return (
        '<tr><td width="150" style="padding:6px 10px 6px 0">'
        f'<b>{escape(line.label)}</b><div style="{MUTED}">{escape(line.description)}</div></td>'
        f"<td>{_bars(line.band.first, line.band.last)}</td></tr>"
    )


def _helped_block(filled: dict[str, str]) -> str:
    if "helped" not in filled:
        return ""
    return _section("מה עזר לך", _p(filled["helped"]))


def _growth_block(report: Report, filled: dict[str, str]) -> str:
    if not report.growth:
        return ""
    items = "".join(
        f'<p style="margin:0 0 8px"><b>{escape(GROWTH_LABEL[point.kind])}</b> · '
        f"{escape(filled[f'growth_{index}'])}</p>"
        for index, point in enumerate(report.growth, start=1)
    )
    box = (
        f'<div style="{GROWTH_BOX}color:#633806;">'
        '<div style="font-size:18px;font-weight:bold;color:#412402">איפה אפשר לצמוח</div>'
        f"{items}</div>"
    )
    return f'<tr><td style="padding:0 22px 18px">{box}</td></tr>'


def _closing_block() -> str:
    return (
        '<tr><td style="padding:12px 22px 18px"><table role="presentation" width="100%" '
        f'cellpadding="0" cellspacing="0"><tr><td style="{CLOSING_BOX}">'
        f"{escape(CLOSING_QUESTION)}</td></tr></table></td></tr>"
        f'<tr><td style="padding:12px 22px;border-top:1px solid #f2d6c9;{MUTED}">'
        f"{escape(FOOTER)}</td></tr>"
    )


def _plain(report: Report, filled: dict[str, str]) -> str:
    lines = [
        "Wingmate · דוח התקדמות",
        f"היי, הנה {report.weeks} השבועות שלך",
        "",
        "בקצרה",
        filled["summary"],
    ]
    lines += [
        f"שיחות: {report.talks}",
        f"משימות שעמדת בהן: {_tasks_value(report)}",
        f"שבועות: {report.weeks}",
        "",
        "השיחה האחרונה",
        filled["last_talk"],
        "",
        "איך הרגשת",
        FEELINGS_CAPTION,
        _plain_bar("רגשות קשים", report.hard_examples, report.hard.first, report.hard.last),
        _plain_bar("רגשות טובים", report.good_examples, report.good.first, report.good.last),
    ]
    if report.groups:
        lines += ["", "החוזקות שראיתי אצלך", STRENGTHS_CAPTION]
        lines += [
            f"{line.label} ({line.description}): "
            f"{_percent(line.band.first)}% לעומת {_percent(line.band.last)}%"
            for line in report.groups
        ]
        lines.append(filled.get("strengths", ""))
    if "helped" in filled:
        lines += ["", "מה עזר לך", filled["helped"]]
    if report.growth:
        lines += ["", "איפה אפשר לצמוח"]
        lines += [
            f"{GROWTH_LABEL[point.kind]}: {filled[f'growth_{index}']}"
            for index, point in enumerate(report.growth, start=1)
        ]
    lines += ["", CLOSING_QUESTION, "", FOOTER]
    return "\n".join(lines)


def _plain_bar(label: str, examples: str, first: float, last: float) -> str:
    detail = f" ({examples})" if examples else ""
    return f"{label}{detail}: {_percent(first)}% לעומת {_percent(last)}%"
