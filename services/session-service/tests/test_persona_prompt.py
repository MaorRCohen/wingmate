"""The persona's rules for the safe space, the voice and money talk. The persona is fixed text, so
these check its wording: the model's replies are not run here.

Synthetic data only (persona "Noa")."""

import pytest

from app.agent.prompts import (
    ADDRESS_LINES,
    DEEP_ADDITION,
    PERSONA,
    VOICE_HEADER,
    system_prompt,
    voice_block,
)
from app.agent.retrieval import MemorySource, Source
from app.depth import Depth

SELF_REFERENCE = "always refers to itself in Hebrew in the masculine form"


def test_the_persona_says_the_safe_space_only_at_the_end_or_in_a_heavy_moment():
    # The break it would catch: the safe-space line in every reply, or never at all.
    assert "Say it only at the end of a part or in a heavy moment" in PERSONA
    assert "never twice in the same part" in PERSONA


def test_the_persona_has_no_fixed_feminine_safe_space_line():
    # The break it would catch: the old feminine example coming back into the persona.
    assert "תרצי" not in PERSONA


def test_the_persona_never_mentions_minutes_budget_payment_or_premium():
    # The break it would catch: a reply that sells, such as "upgrade to Premium for more minutes".
    # The app shows time and plans; the persona does not.
    assert "Never mention minutes, the budget, payment or Premium" in PERSONA


@pytest.mark.parametrize(
    "rule",
    [
        "You are not the user's only friend",
        "Never diagnose",
        "never recommend or name medication",
        "ERAN, free, 24/7, at 1201",
    ],
)
def test_the_persona_keeps_its_safety_rules_with_the_warmth(rule: str):
    # The break it would catch: the warmth edit softening a rule that protects the user, such as the
    # diagnosis ban, the medication ban or the ERAN line.
    assert rule in PERSONA


@pytest.mark.parametrize(
    "line",
    [
        "Write in everyday, spoken Hebrew",
        "Be glad the user came and shared",
        "gentle humor is welcome when it fits the mood",
        "Never joke about what hurts",
    ],
)
def test_the_persona_speaks_warmly_like_a_close_friend(line: str):
    # The break it would catch: the warmth lines dropped, and the persona back to a dry voice.
    assert line in PERSONA


@pytest.mark.parametrize(
    "rule",
    [
        "Greetings: when the user only greets you",
        "greet them back casually",
        "Never assume something is wrong",
        "never ask what is weighing on them",
    ],
)
def test_the_persona_greets_back_casually_and_never_assumes_trouble(rule: str):
    # The break it would catch: a greeting answered as if the user were in distress.
    assert rule in PERSONA


@pytest.mark.parametrize(
    "rule",
    [
        "never open a reply the same way as your previous reply",
        "Use interjections, such as אוף, at most once per part",
        "Never repeat the same warm phrase",
    ],
)
def test_the_persona_varies_how_each_reply_opens(rule: str):
    # The break it would catch: every reply opening with the same words or interjection.
    assert rule in PERSONA


@pytest.mark.parametrize(
    "rule",
    [
        "Never ask about feelings twice in a row",
        "whether this happens a lot at work",
        "who was there",
        "Ask; never guess the answer",
    ],
)
def test_the_persona_asks_about_context_after_a_feeling(rule: str):
    # The break it would catch: the same feeling question every reply, or a guessed answer.
    assert rule in PERSONA


def test_the_deep_addition_checks_how_they_are_doing_at_most_once_per_part():
    # The break it would catch: the feelings check in every deep reply.
    assert "at most once per part, not in every reply" in DEEP_ADDITION


# --- the voice: last in the prompt, and never in the persona's top part ---------------------------


@pytest.mark.parametrize("form", ["m", "f", "p"])
def test_the_voice_block_is_the_last_block_of_the_system_prompt(form: str):
    # The break it would catch: a rule added after the voice, or the voice moved back to the top.
    prompt = system_prompt(depth=Depth.DEEP, gentle=True, sources=[], address_form=form)

    assert prompt.split("\n\n")[-1] == voice_block(form)


def test_the_voice_block_is_last_even_with_memories_and_sources():
    memory = MemorySource(
        id="M1",
        kind="memory",
        text="Noa's sister lives in Haifa",
        date="2026-12-03",
        memory_key="k",
    )
    research = Source(
        id="R1",
        kind="research",
        title="Synthetic card",
        url=None,
        evidence_level="high",
        excerpt="Synthetic excerpt.",
        research_doc_id=1,
    )

    prompt = system_prompt(
        depth=Depth.DEEP, gentle=False, sources=[memory, research], memories=[memory]
    )

    assert prompt.split("\n\n")[-1] == voice_block("p")


@pytest.mark.parametrize("form", ["m", "f", "p"])
def test_the_address_form_is_stated_once_and_in_the_voice_block(form: str):
    # The break it would catch: the address form repeated or moved above the rules, where a later
    # rule could read as the user's form being chosen again.
    prompt = system_prompt(depth=Depth.LIGHT, gentle=False, sources=[], address_form=form)

    assert prompt.count(ADDRESS_LINES[form]) == 1
    assert ADDRESS_LINES[form] in voice_block(form)


def test_the_voice_block_has_wingmate_refer_to_itself_in_the_masculine_form():
    # The break it would catch: Wingmate speaking of itself in the feminine, unlike the app's UI.
    assert SELF_REFERENCE in voice_block("p")


def test_the_self_reference_is_kept_apart_from_the_address_form():
    # The break it would catch: the masculine self-reference read as the way the user is addressed.
    assert "This is separate from how it addresses the user" in voice_block("p")


@pytest.mark.parametrize("form", ["m", "f", "p"])
def test_every_address_form_gets_the_same_self_reference_rule(form: str):
    prompt = system_prompt(depth=Depth.LIGHT, gentle=False, sources=[], address_form=form)

    assert SELF_REFERENCE in prompt


def test_the_voice_block_says_it_is_an_ai_only_when_asked_or_treated_as_human():
    # The break it would catch: the persona announcing "I am an AI" in every hard talk again.
    assert "Say so only when the user asks" in voice_block("p")
    assert "treat you as a human or a real therapist" in voice_block("p")


def test_the_voice_block_never_adds_the_ai_notice_as_a_ps():
    assert "Never add it as a P.S." in voice_block("p")


def test_the_voice_block_points_to_the_notice_the_app_already_shows():
    # The app shows this line on every screen, so the persona does not repeat it.
    assert 'The app already shows "Wingmate הוא AI, לא מטפל מוסמך" on every screen' in voice_block(
        "p"
    )


def test_the_persona_no_longer_says_so_early_in_a_hard_talk():
    assert "Say so early in a hard talk" not in PERSONA


def test_the_persona_does_not_repeat_the_voice_rules():
    # The voice rules live in one block at the end, so the top of the prompt does not repeat them.
    assert SELF_REFERENCE not in PERSONA
    assert "Say so only when the user asks" not in PERSONA


def test_the_voice_block_has_its_own_heading():
    assert voice_block("p").startswith(VOICE_HEADER)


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
