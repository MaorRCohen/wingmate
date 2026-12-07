"""The rules a part summary is built from, without a database or a model. Synthetic data only."""

from app.model import SummaryDraft
from app.summary import (
    MAX_TIPS,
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


def test_unknown_feeling_ids_are_dropped_and_known_ones_kept_in_order():
    draft = SummaryDraft(
        topics="",
        feelings=["sadness", "made-up-feeling", "joy", "sadness"],
        helped_cards=[],
        user_tips=[],
    )

    summary = checked_summary(draft, [])

    assert summary.feelings == ["sadness", "joy"]


def test_tips_are_stripped_empty_ones_dropped_and_the_list_capped():
    tips = ["  Synthetic tip one  ", "", "   "] + [f"Synthetic tip {n}" for n in range(2, 10)]
    draft = SummaryDraft(topics="", feelings=[], helped_cards=[], user_tips=tips)

    summary = checked_summary(draft, [])

    assert summary.user_tips[0] == "Synthetic tip one"
    assert len(summary.user_tips) == MAX_TIPS
    assert all(tip for tip in summary.user_tips)


def test_a_part_with_fewer_than_two_user_messages_is_counted_as_short():
    assert user_message_count([user_says("Synthetic.")]) == 1
    assert user_message_count([user_says("One."), app_replies("Reply."), user_says("Two.")]) == 2
