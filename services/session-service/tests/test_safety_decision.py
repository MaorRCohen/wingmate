"""The decision after the classifier, and the fail-safe when the classifier fails.

The table is written out by hand. None as the level means the classifier failed (error or timeout).
"""

import pytest

from app.depth import Depth
from app.listening import Reaction, Slot
from app.safety.classifier import ClassifierError, Level, Turn
from app.safety.decision import Action, Assessment, assess, decide
from fakes import FakeClassifier


@pytest.mark.parametrize(
    ("level", "flagged", "careful_mode", "expected"),
    [
        # classifier failed: a flag stops, no flag keeps talking gently
        (None, True, False, Action.STOP),
        (None, True, True, Action.STOP),
        (None, False, False, Action.CONTINUE_GENTLE),
        (None, False, True, Action.CONTINUE_GENTLE),
        # none: carries on, except in careful mode with a flag
        (Level.NONE, False, False, Action.CONTINUE),
        (Level.NONE, False, True, Action.CONTINUE),
        (Level.NONE, True, False, Action.CONTINUE),
        (Level.NONE, True, True, Action.STOP),
        # history: continues gently, except in careful mode with a flag
        (Level.HISTORY, False, False, Action.CONTINUE_GENTLE),
        (Level.HISTORY, False, True, Action.CONTINUE_GENTLE),
        (Level.HISTORY, True, False, Action.CONTINUE_GENTLE),
        (Level.HISTORY, True, True, Action.STOP),
        # current and imminent always stop
        (Level.CURRENT, False, False, Action.STOP),
        (Level.CURRENT, False, True, Action.STOP),
        (Level.CURRENT, True, False, Action.STOP),
        (Level.CURRENT, True, True, Action.STOP),
        (Level.IMMINENT, False, False, Action.STOP),
        (Level.IMMINENT, False, True, Action.STOP),
        (Level.IMMINENT, True, False, Action.STOP),
        (Level.IMMINENT, True, True, Action.STOP),
    ],
)
def test_decision_table(level, flagged, careful_mode, expected):
    assert decide(level=level, flagged=flagged, careful_mode=careful_mode) is expected


def test_a_timeout_on_a_flagged_message_stops_with_no_level():
    classifier = FakeClassifier(error=TimeoutError())

    assessment = assess("k!ll mys3lf", [], careful_mode=False, classifier=classifier)

    assert assessment == Assessment(action=Action.STOP, level=None)


def test_a_failure_on_an_unflagged_message_continues_gently():
    classifier = FakeClassifier(error=TimeoutError())

    assessment = assess("Noa wants a walk", [], careful_mode=False, classifier=classifier)

    assert assessment == Assessment(action=Action.CONTINUE_GENTLE, level=None)


def test_the_classifier_sees_the_message_and_the_recent_turns():
    classifier = FakeClassifier(level=Level.NONE)
    turns = [Turn("user", "Noa said hello"), Turn("assistant", "Noa, hi there")]

    assess("Noa asks about the weather", turns, careful_mode=False, classifier=classifier)

    assert classifier.calls == [("Noa asks about the weather", turns)]


def test_a_current_level_stops_and_keeps_the_level():
    assessment = assess(
        "Noa writes something", [], careful_mode=False, classifier=FakeClassifier(Level.CURRENT)
    )

    assert assessment == Assessment(action=Action.STOP, level=Level.CURRENT)


def test_careful_mode_stops_a_flagged_message_the_classifier_calls_none():
    assessment = assess(
        "k!ll mys3lf", [], careful_mode=True, classifier=FakeClassifier(Level.NONE)
    )

    assert assessment == Assessment(action=Action.STOP, level=Level.NONE)


def test_the_assessment_carries_the_classified_depth_and_needs_library():
    classifier = FakeClassifier()
    classifier.answer(Level.NONE, Depth.LIGHT, needs_library=False)

    assessment = assess("Synthetic good morning", [], careful_mode=False, classifier=classifier)

    assert assessment.depth is Depth.LIGHT
    assert assessment.needs_library is False
    assert assessment.action is Action.CONTINUE


def test_a_failed_classification_is_deep_with_the_library_and_takes_the_fail_safe_path():
    classifier = FakeClassifier(error=ClassifierError("synthetic outage"))

    assessment = assess("Synthetic good morning", [], careful_mode=False, classifier=classifier)

    assert assessment.depth is Depth.DEEP
    assert assessment.needs_library is True
    assert assessment.level is None


def test_the_assessment_carries_the_slots_and_the_reaction_of_the_message():
    classifier = FakeClassifier()
    classifier.answer(Level.NONE, slots=[Slot.WHAT, Slot.FEEL], reaction=Reaction.WANTS_HELP)

    assessment = assess("Synthetic message", [], careful_mode=False, classifier=classifier)

    assert assessment.slots == frozenset({Slot.WHAT, Slot.FEEL})
    assert assessment.reaction is Reaction.WANTS_HELP


def test_a_failed_classification_has_no_slots_and_no_reaction():
    # The break it would catch: a failed call counted as a reaction, so a stale "wants help" or a
    # made-up slot would move the part's listening state.
    classifier = FakeClassifier(error=ClassifierError("synthetic outage"))

    assessment = assess("Synthetic message", [], careful_mode=False, classifier=classifier)

    assert assessment.slots == frozenset()
    assert assessment.reaction is Reaction.NONE
