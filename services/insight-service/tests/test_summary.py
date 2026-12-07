"""The rules a part summary is built from, without a database or a model. Synthetic data only."""

from app.model import SummaryDraft, TipDraft
from app.summary import (
    MAX_TIPS,
    build_prompt,
    checked_summary,
    cited_titles,
    not_helped_card_ids,
    user_message_count,
)
from helpers import app_replies, user_says

ONE = (1, "Synthetic card one")
TWO = (2, "Synthetic card two")
THREE = (3, "Synthetic card three")
FOUR = (4, "Synthetic card four")

# Index 0 and 2 are the user's, index 1 is the agent's suggestion.
TIP_MESSAGES = [
    user_says("Synthetic: I went out for a walk."),
    app_replies("Synthetic: try a walk with a friend."),
    user_says("Synthetic: that helped."),
]


def tip(text: str, message_index: int | None) -> TipDraft:
    return TipDraft(text=text, message_index=message_index)


def draft_with_tips(tips: list[TipDraft]) -> SummaryDraft:
    return SummaryDraft(topics="", feelings=[], helped_cards=[], user_tips=tips)


def test_not_helped_cards_are_the_cards_of_the_reply_before_a_no_help_message():
    messages = [
        user_says("Synthetic first message."),
        app_replies("Synthetic reply.", cards=(THREE, FOUR)),
        user_says("Synthetic: that did not help.", reaction="no_help"),
        app_replies("Synthetic second reply.", cards=(ONE,)),
        user_says("Synthetic: fine now.", reaction="none"),
    ]

    assert not_helped_card_ids(messages) == [3, 4]


def test_a_no_help_message_with_no_reply_before_it_names_no_card():
    messages = [user_says("Synthetic opener.", reaction="no_help"), app_replies("Synthetic.")]

    assert not_helped_card_ids(messages) == []


def test_a_reply_that_cites_nothing_gives_no_not_helped_card():
    messages = [
        app_replies("Synthetic reply without a card."),
        user_says("Synthetic: no.", reaction="no_help"),
    ]

    assert not_helped_card_ids(messages) == []


def test_cited_titles_keep_each_card_once_with_its_title():
    messages = [
        app_replies("Synthetic.", cards=(ONE, TWO)),
        app_replies("Synthetic again.", cards=(ONE,)),
    ]

    assert cited_titles(messages) == {1: "Synthetic card one", 2: "Synthetic card two"}


def test_only_helped_cards_cited_in_this_part_are_kept():
    messages = [app_replies("Synthetic.", cards=(THREE, FOUR))]
    draft = SummaryDraft(topics="", feelings=[], helped_cards=[3, 99], user_tips=[])

    summary = checked_summary(draft, messages)

    assert summary.helped_cards == [3]


def test_helped_and_not_helped_cards_are_the_same_with_tips_in_the_answer():
    messages = [
        user_says("Synthetic first."),
        app_replies("Synthetic reply.", cards=(THREE, FOUR)),
        user_says("Synthetic: no.", reaction="no_help"),
        app_replies("Synthetic reply.", cards=(ONE,)),
        user_says("Synthetic: yes.", reaction="none"),
    ]
    draft = SummaryDraft(
        topics="", feelings=[], helped_cards=[1, 99], user_tips=[tip("Synthetic tip", 0)]
    )

    summary = checked_summary(draft, messages)

    assert summary.helped_cards == [1]  # 99 was never cited in this part
    assert summary.not_helped_cards == [3, 4]  # from the no_help message, not from the model


def test_unknown_feeling_ids_are_dropped_and_known_ones_kept_in_order():
    draft = SummaryDraft(
        topics="",
        feelings=["sadness", "made-up-feeling", "joy", "sadness"],
        helped_cards=[],
        user_tips=[],
    )

    summary = checked_summary(draft, [])

    assert summary.feelings == ["sadness", "joy"]


def test_a_tip_from_a_user_message_is_kept():
    summary = checked_summary(draft_with_tips([tip("Synthetic: a walk outside", 0)]), TIP_MESSAGES)

    assert summary.user_tips == ["Synthetic: a walk outside"]


def test_a_tip_taken_from_an_agent_message_is_dropped():
    draft = draft_with_tips([tip("Synthetic: try a walk with a friend", 1)])

    summary = checked_summary(draft, TIP_MESSAGES)

    assert summary.user_tips == []


def test_a_tip_without_a_message_index_is_dropped():
    summary = checked_summary(draft_with_tips([tip("Synthetic tip", None)]), TIP_MESSAGES)

    assert summary.user_tips == []


def test_a_tip_whose_index_is_outside_the_part_is_dropped():
    draft = draft_with_tips([tip("Synthetic: too late", 3), tip("Synthetic: negative", -1)])

    summary = checked_summary(draft, TIP_MESSAGES)

    assert summary.user_tips == []


def test_only_the_tips_from_user_messages_are_kept_and_in_their_order():
    draft = draft_with_tips(
        [
            tip("Synthetic: agent idea", 1),
            tip("Synthetic: first own tip", 0),
            tip("Synthetic: out of range", 9),
            tip("Synthetic: second own tip", 2),
        ]
    )

    summary = checked_summary(draft, TIP_MESSAGES)

    assert summary.user_tips == ["Synthetic: first own tip", "Synthetic: second own tip"]


def test_dropped_tips_do_not_use_up_the_tip_cap():
    messages = [user_says(f"Synthetic {n}.") for n in range(MAX_TIPS)] + [
        app_replies("Synthetic agent reply.")
    ]
    agent_tips = [tip(f"Synthetic agent idea {n}", MAX_TIPS) for n in range(MAX_TIPS)]
    draft = draft_with_tips(agent_tips + [tip("Synthetic: the user's own", 0)])

    summary = checked_summary(draft, messages)

    assert summary.user_tips == ["Synthetic: the user's own"]


def test_tips_are_stripped_empty_ones_dropped_and_the_list_capped():
    messages = [user_says(f"Synthetic message {n}.") for n in range(10)]
    tips = [tip("  Synthetic tip one  ", 0), tip("", 1), tip("   ", 2)] + [
        tip(f"Synthetic tip {n}", n) for n in range(3, 10)
    ]

    summary = checked_summary(draft_with_tips(tips), messages)

    assert summary.user_tips[0] == "Synthetic tip one"
    assert len(summary.user_tips) == MAX_TIPS
    assert all(summary.user_tips)


def test_the_prompt_numbers_each_message_and_marks_it_as_user_or_agent():
    prompt = build_prompt(TIP_MESSAGES)

    assert "[0] user: Synthetic: I went out for a walk." in prompt
    assert "[1] agent: Synthetic: try a walk with a friend." in prompt
    assert "[2] user: Synthetic: that helped." in prompt


def test_a_part_with_fewer_than_two_user_messages_is_counted_as_short():
    assert user_message_count([user_says("Synthetic.")]) == 1
    assert user_message_count([user_says("One."), app_replies("Reply."), user_says("Two.")]) == 2
