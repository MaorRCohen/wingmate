"""The progress email's HTML and plain text: the sections, their order, escaping. Synthetic data."""

from app.progress_render import CLOSING_QUESTION, FOOTER, render
from app.progress_report import TaskFacts, build_report
from app.progress_text import compose, fallback, plan_for
from progress_builders import NO_TITLES, WEEKS, four_weeks, talk


def rendered_for(talks=None, tasks=(), titles=NO_TITLES):
    report = build_report(talks if talks is not None else four_weeks(), list(tasks), titles)
    plan = plan_for(report)
    texts = compose(plan, None)
    return render(report, texts.texts, plan), report


def test_the_sections_come_in_the_mockups_order():
    rendered, _ = rendered_for(tasks=[TaskFacts(WEEKS[3], "לדבר עם חברה", "done")])
    html = rendered.html

    order = [
        "בקצרה",
        "השיחה האחרונה",
        "איך הרגשת",
        "החוזקות שראיתי אצלך",
        "מה עזר לך",
        "איפה אפשר לצמוח",
        CLOSING_QUESTION,
        FOOTER,
    ]
    positions = [html.index(item) for item in order if item in html]
    assert positions == sorted(positions)


def test_the_html_is_a_rtl_hebrew_table_layout_with_inline_styles():
    rendered, _ = rendered_for()

    assert '<html lang="he" dir="rtl">' in rendered.html
    assert '<table role="presentation"' in rendered.html
    assert 'style="' in rendered.html
    assert "<style" not in rendered.html


def test_the_three_numbers_are_in_the_summary_tiles():
    rendered, report = rendered_for(tasks=[TaskFacts(WEEKS[3], "לדבר", "done")])

    assert ">שיחות<" in rendered.html
    assert f">{report.talks}<" in rendered.html
    assert "1 מתוך 1" in rendered.html
    assert f">{report.weeks}<" in rendered.html


def test_a_person_with_no_tasks_sees_no_tasks_done_figure_of_zero():
    rendered, _ = rendered_for()

    assert "עוד אין משימה" in rendered.html


def test_the_plain_text_has_the_same_sentences_and_no_markup():
    rendered, _ = rendered_for(tasks=[TaskFacts(WEEKS[3], "לדבר", "done")])

    assert "<" not in rendered.text
    assert "בקצרה" in rendered.text
    assert CLOSING_QUESTION in rendered.text
    assert FOOTER in rendered.text


def test_a_value_from_her_talks_is_escaped_in_html():
    talks = four_weeks(talk(3, tips=["<script>alert('x')</script>"]))

    rendered, _ = rendered_for(talks=talks)

    assert "<script>" not in rendered.html
    assert "&lt;script&gt;" in rendered.html


def test_the_strengths_section_is_left_out_when_no_strength_was_shown():
    talks = [talk(index) for index in range(4)]

    rendered, report = rendered_for(talks=talks)

    assert report.groups == ()
    assert "החוזקות שראיתי אצלך" not in rendered.html


def test_the_bars_show_the_shares_as_widths():
    rendered, report = rendered_for()
    courage = next(line for line in report.groups if line.id == "courage")

    assert f"width:{round(courage.band.first * 100)}%" in rendered.html
    assert f"width:{round(courage.band.last * 100)}%" in rendered.html


def test_no_minutes_budget_payment_or_premium_are_mentioned():
    rendered, _ = rendered_for(tasks=[TaskFacts(WEEKS[3], "לדבר", "done")])

    for word in ("דקות", "תקציב", "תשלום", "פרימיום", "Premium", "minutes"):
        assert word not in rendered.html
        assert word not in rendered.text


def test_the_subject_names_the_email():
    rendered, _ = rendered_for()

    assert rendered.subject == "Wingmate · דוח ההתקדמות שלך"


def test_the_fallback_texts_render_with_their_values():
    report = build_report(four_weeks(), [], NO_TITLES)
    plan = plan_for(report)
    rendered = render(report, fallback(plan), plan)

    assert "{" not in rendered.text
    assert "{" not in rendered.html
