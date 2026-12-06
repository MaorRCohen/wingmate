"""The depth of a part: the hysteresis rule, and what the first message takes.

Pure functions, no database, no Bedrock. Synthetic data only.
"""

from app.depth import SWITCH_BACK_STREAK, Depth, next_depth


def run(classifications: list[Depth]) -> list[Depth]:
    """The depth after each message of a part, given what each message was classified as."""
    depths: list[Depth] = []
    previous: Depth | None = None
    streak = 0
    for classified in classifications:
        previous, streak = next_depth(previous, streak, classified)
        depths.append(previous)
    return depths


def test_the_first_message_of_a_part_takes_what_it_is_classified_as():
    assert run([Depth.LIGHT]) == [Depth.LIGHT]
    assert run([Depth.DEEP]) == [Depth.DEEP]


def test_a_deep_classification_takes_effect_at_once():
    assert run([Depth.LIGHT, Depth.DEEP]) == [Depth.LIGHT, Depth.DEEP]


def test_a_deep_part_goes_back_to_light_only_after_two_light_classifications():
    assert SWITCH_BACK_STREAK == 2
    assert run([Depth.DEEP, Depth.LIGHT]) == [Depth.DEEP, Depth.DEEP]
    assert run([Depth.DEEP, Depth.LIGHT, Depth.LIGHT]) == [Depth.DEEP, Depth.DEEP, Depth.LIGHT]


def test_a_deep_message_in_between_restarts_the_count():
    depths = run([Depth.DEEP, Depth.LIGHT, Depth.DEEP, Depth.LIGHT])

    assert depths == [Depth.DEEP] * 4


def test_a_light_part_stays_light_until_a_deep_message():
    depths = run([Depth.LIGHT, Depth.LIGHT, Depth.LIGHT])

    assert depths == [Depth.LIGHT] * 3
