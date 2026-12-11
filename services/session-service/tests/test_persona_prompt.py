"""The persona's rules for the safe space and for money talk. The persona is fixed text, so these
check its wording: the model's replies are not run here.

Synthetic data only (persona "Noa")."""

import pytest

from app.agent.prompts import ADDRESS_LINES, PERSONA, system_prompt
from app.agent.retrieval import MemorySource, Source
from app.depth import Depth


def test_the_persona_asks_for_a_safe_space_in_every_reply_worded_freely():
    # The break it would catch: replies that never tell the user this is a safe space, or a single
    # fixed phrase repeated in every reply.
    assert "In every reply where it fits naturally, convey that this is a safe space" in PERSONA
    assert "never use one fixed phrase" in PERSONA


def test_the_persona_never_mentions_minutes_budget_payment_or_premium():
    # The break it would catch: a reply that sells, such as "upgrade to Premium for more minutes".
    # The app shows time and plans; the persona does not.
    assert "Never mention minutes, the budget, payment or Premium" in PERSONA


# --- the agent's own voice and the AI disclosure ----------------------------------------------

SELF_REFERENCE = "always refers to itself in Hebrew in the masculine form"


def test_the_persona_has_wingmate_refer_to_itself_in_the_masculine_form():
    # The break it would catch: Wingmate speaking of itself in the feminine, unlike the app's UI.
    assert SELF_REFERENCE in PERSONA


def test_the_self_reference_is_kept_apart_from_the_address_form():
    # The break it would catch: the masculine self-reference read as the way the user is addressed.
    assert "This is separate from how it addresses the user" in PERSONA


@pytest.mark.parametrize("form", ["m", "f", "p"])
def test_every_address_form_gets_the_same_self_reference_rule(form: str):
    prompt = system_prompt(depth=Depth.LIGHT, gentle=False, sources=[], address_form=form)

    assert SELF_REFERENCE in prompt


def test_the_persona_says_it_is_an_ai_only_when_asked_or_treated_as_human():
    # The break it would catch: the persona announcing "I am an AI" in every hard talk again.
    assert "Say so only when the user asks" in PERSONA
    assert "treat you as a human or a real therapist" in PERSONA


def test_the_persona_no_longer_says_so_early_in_a_hard_talk():
    assert "Say so early in a hard talk" not in PERSONA


def test_the_persona_points_to_the_notice_the_app_already_shows():
    # The app shows this line on every screen, so the persona does not repeat it.
    assert 'The app already shows "Wingmate הוא AI, לא מטפל מוסמך" on every screen' in PERSONA


# --- the address form ------------------------------------------------------------------------


@pytest.mark.parametrize("form", ["m", "f", "p"])
def test_the_persona_is_told_the_address_form_chosen_and_only_that_one(form: str):
    prompt = system_prompt(depth=Depth.LIGHT, gentle=False, sources=[], address_form=form)

    assert ADDRESS_LINES[form] in prompt
    assert all(ADDRESS_LINES[other] not in prompt for other in ADDRESS_LINES if other != form)


def test_without_an_address_form_the_persona_uses_the_polite_plural():
    prompt = system_prompt(depth=Depth.LIGHT, gentle=False, sources=[])

    assert ADDRESS_LINES["p"] in prompt


# --- memories and research in the reply ------------------------------------------------------


def test_a_memory_is_referred_to_in_words_and_its_marker_is_never_written_in_the_text():
    memory = MemorySource(
        id="M1",
        kind="memory",
        text="Noa's sister lives in Haifa",
        date="2026-12-03",
        memory_key="k",
    )

    prompt = system_prompt(depth=Depth.DEEP, gentle=False, sources=[memory])

    assert "never write a memory's id in the text" in prompt
    assert "כמו שסיפרת לי" in prompt
    assert "אמרת לי פעם ש" in prompt
    assert "list its id in cited_ids" in prompt


def test_a_research_source_keeps_its_marker_in_the_text():
    research = Source(
        id="R1",
        kind="research",
        title="Synthetic card",
        url=None,
        evidence_level="high",
        excerpt="Synthetic excerpt.",
        research_doc_id=1,
    )

    prompt = system_prompt(depth=Depth.DEEP, gentle=False, sources=[research])

    assert "such as [R1]" in prompt
