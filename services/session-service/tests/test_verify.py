"""Checking a model reply against the sources it was given. Pure functions, synthetic data."""

import time

import pytest

from app.agent.retrieval import Source
from app.agent.verify import ReplyDraft, check

SOURCES = [
    Source(
        id=f"R{n}",
        kind="research",
        title=f"Synthetic R{n}",
        url=None,
        evidence_level="rct",
        excerpt="x",
        research_doc_id=n,
    )
    for n in (1, 2, 3)
]
ALLOWED = "R1, R2, R3"
NO_CITATION_FEEDBACK = (
    "Your reply gives advice but cites no source. Cite at least one of "
    f"{ALLOWED} in square brackets, or set gives_advice to false."
)


def test_a_reply_with_a_valid_citation_passes_unchanged():
    draft = ReplyDraft(
        text="Studies show short walks help [R1].", cited_ids=["R1"], gives_advice=True
    )

    verdict = check(draft, SOURCES)

    assert verdict.text == "Studies show short walks help [R1]."
    assert verdict.cited_ids == ["R1"]
    assert verdict.feedback is None


def test_an_unknown_id_is_dropped_from_the_text_and_the_list():
    draft = ReplyDraft(
        text="Studies show a walk helps [R4] and a call helps [R2].",
        cited_ids=["R4", "R2"],
        gives_advice=True,
    )

    verdict = check(draft, SOURCES)

    assert verdict.text == "Studies show a walk helps and a call helps [R2]."
    assert verdict.cited_ids == ["R2"]
    assert verdict.feedback is None


def test_a_citation_only_in_the_text_still_counts():
    draft = ReplyDraft(text="Early research suggests [R3] this.", cited_ids=[], gives_advice=True)

    verdict = check(draft, SOURCES)

    assert verdict.cited_ids == ["R3"]
    assert verdict.feedback is None


def test_advice_citing_a_missing_source_gets_the_exact_feedback():
    draft = ReplyDraft(text="Try a walk [R4].", cited_ids=["R4"], gives_advice=True)

    verdict = check(draft, SOURCES)

    assert verdict.cited_ids == []
    assert verdict.text == "Try a walk."
    assert verdict.feedback == (
        f"You cited [R4], which does not exist. You may only cite {ALLOWED}. {NO_CITATION_FEEDBACK}"
    )


def test_advice_with_no_citation_gets_feedback_to_cite_one():
    draft = ReplyDraft(text="Try a walk.", cited_ids=[], gives_advice=True)

    verdict = check(draft, SOURCES)

    assert verdict.feedback == NO_CITATION_FEEDBACK


def test_small_talk_without_a_citation_is_fine():
    draft = ReplyDraft(
        text="You're welcome. How is the rest of your day?", cited_ids=[], gives_advice=False
    )

    verdict = check(draft, SOURCES)

    assert verdict.text == "You're welcome. How is the rest of your day?"
    assert verdict.cited_ids == []
    assert verdict.feedback is None


def test_with_no_sources_advice_is_refused_with_the_listening_instruction():
    draft = ReplyDraft(text="Try a walk.", cited_ids=[], gives_advice=True)

    verdict = check(draft, [])

    assert verdict.feedback == (
        "There are no sources for this message, so you may not give advice. Listen and reflect "
        "instead, and set gives_advice to false."
    )


def test_a_reply_with_nothing_dropped_keeps_its_spacing_exactly():
    text = "Take  a  short walk .  Then rest ;  it helps [R1]."
    draft = ReplyDraft(text=text, cited_ids=["R1"], gives_advice=True)

    verdict = check(draft, SOURCES)

    assert verdict.text == text


def test_a_dropped_id_before_4000_spaces_is_checked_in_under_100_ms():
    text = "[R9]" + " " * 3995 + "x"  # 4000 characters, crafted to backtrack
    draft = ReplyDraft(text=text)

    started = time.perf_counter()
    verdict = check(draft, SOURCES)
    elapsed = time.perf_counter() - started

    assert verdict.text == "x"
    assert elapsed < 0.1


@pytest.mark.parametrize(
    "phrase",
    [
        "Premium",
        "premium",
        "פרימיום",
        "Wingmate",
        "המנוי שלך",
        "הדקות שלנו",
        "נשארו לנו 10 דקות",
        "נשארו לך עוד 5 דקות",
    ],
)
def test_a_reply_that_talks_about_our_app_is_asked_again(phrase):
    # The break it would catch: the agent sells or counts the app's time, after a safety rule says
    # it never does. The reply is asked again, once, and never shown as it is.
    verdict = check(ReplyDraft(text=f"Synthetic reply: {phrase}."), [])

    assert verdict.feedback is not None
    assert "Premium" in verdict.feedback


@pytest.mark.parametrize(
    "text",
    [
        # Budget and membership advice is ordinary speech, not the app.
        "כדאי לתכנן תקציב חודשי ולבדוק אם שווה להמשיך במנוי לחדר הכושר.",
        "אפשר לנסות עשר דקות של הליכה ביום, בלי לחץ.",
        "The payment for the course is due on Friday.",
        "Try ten minutes of walking, and budget a little each month.",
    ],
)
def test_general_words_about_money_and_time_are_fine(text):
    # The break it would catch: a rule that bans "budget" or "minutes" in general also bans
    # ordinary advice about a monthly budget or a gym membership.
    assert check(ReplyDraft(text=text), []).feedback is None
