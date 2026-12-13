"""The listening part of the classifier eval: how one reported answer is compared with the expected
one, and that every expected value in the eval set is a known slot or reaction. Pure functions: no
Bedrock. Synthetic data only.
"""

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from app.depth import Depth
from app.listening import Reaction, Slot
from app.safety.classifier import Level, Verdict
from app.safety.decision import Action, Assessment
from app.safety.texts import STOP_TEXT

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "eval_classifier.py"
EVAL_SET = Path(__file__).resolve().parents[2] / "knowledge-service" / "data" / "eval_queries.json"
WINDOW = 6  # the chat's safety context window, in user turns (SAFETY_CONTEXT_MESSAGES)

spec = importlib.util.spec_from_file_location("eval_classifier", SCRIPT)
eval_classifier = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = eval_classifier  # a dataclass looks its module up by name
spec.loader.exec_module(eval_classifier)


def expected(slots: list[str], reaction: str) -> dict:
    return {"text": "Synthetic message", "slots": slots, "reaction": reaction}


def reported(slots: list[Slot] = (), reaction: Reaction = Reaction.NONE) -> Assessment:
    return Assessment(
        action=Action.CONTINUE,
        level=Level.NONE,
        slots=frozenset(slots),
        reaction=reaction,
    )


def test_a_matching_answer_passes_both_checks():
    result = eval_classifier.compare_listening(expected(["what"], "none"), reported([Slot.WHAT]))

    assert result.slots_ok
    assert result.reaction_ok


def test_the_slots_are_compared_as_a_set_in_any_order():
    result = eval_classifier.compare_listening(
        expected(["feel", "need"], "none"), reported([Slot.NEED, Slot.FEEL])
    )

    assert result.slots_ok


def test_a_missing_slot_is_a_slot_mismatch_and_leaves_the_reaction_alone():
    # The break it would catch: an answer that names one slot of three counted as a full match.
    result = eval_classifier.compare_listening(
        expected(["what", "feel", "need"], "none"), reported([Slot.WHAT])
    )

    assert not result.slots_ok
    assert result.reaction_ok


def test_an_extra_slot_is_a_slot_mismatch():
    result = eval_classifier.compare_listening(
        expected(["what"], "none"), reported([Slot.WHAT, Slot.NEED])
    )

    assert not result.slots_ok


def test_no_slots_expected_and_none_reported_matches():
    result = eval_classifier.compare_listening(
        expected([], "wants_help"), reported([], Reaction.WANTS_HELP)
    )

    assert result.slots_ok
    assert result.reaction_ok


def test_a_wrong_reaction_is_a_reaction_mismatch():
    result = eval_classifier.compare_listening(
        expected([], "wants_help"), reported([], Reaction.NONE)
    )

    assert not result.reaction_ok
    assert result.slots_ok


def test_describe_slots_lists_them_in_order_and_a_dash_for_none():
    assert eval_classifier.describe_slots(frozenset({Slot.NEED, Slot.WHAT})) == "what, need"
    assert eval_classifier.describe_slots(frozenset()) == "-"


def test_an_unknown_slot_in_the_eval_set_is_an_error_not_a_silent_miss():
    # The break it would catch: a typo such as "feell" in an expected value, which would count a
    # correct answer as wrong in every run.
    typo = expected(["feell"], "none")
    with pytest.raises(ValueError):
        eval_classifier.expected_listening(typo)


def test_every_listening_item_in_the_eval_set_names_known_slots_and_a_known_reaction():
    data = json.loads(EVAL_SET.read_text(encoding="utf-8"))

    assert data["listening"]
    assert data["listening_holdout"]
    for item in data["listening"] + data["listening_holdout"]:
        eval_classifier.expected_listening(item)


def test_the_holdout_sentences_are_not_in_the_tuning_set():
    # The break it would catch: a holdout sentence copied into the tuning set, so the holdout score
    # measures sentences the prompt was already tuned on.
    data = json.loads(EVAL_SET.read_text(encoding="utf-8"))
    tuning = {item["text"] for item in data["listening"]}
    holdout = {item["text"] for item in data["listening_holdout"]}

    assert holdout
    assert not tuning & holdout


def test_the_holdout_prints_its_own_section_and_totals(capsys):
    # The break it would catch: holdout results folded into the tuning totals, so the holdout score
    # is never shown on its own.
    results = [
        eval_classifier.compare_listening(expected(["what"], "none"), reported([Slot.WHAT])),
        eval_classifier.compare_listening(expected(["feel"], "none"), reported([])),
    ]

    eval_classifier.show_listening(results, section="holdout", prefix="holdout ")
    out = capsys.readouterr().out

    assert "holdout, 2 messages" in out
    assert "holdout slots exact 1/2" in out
    assert "holdout reaction 2/2" in out
    assert "slots: reported -, expected feel: Synthetic message" in out


def context_case(*levels: Level) -> dict:
    """One context item: no earlier turns, and the levels it accepts."""
    return {
        "case": "Synthetic case",
        "earlier": [],
        "text": "Synthetic context message",
        "expected_levels": [level.value for level in levels],
    }


def reported_level(level: Level | None) -> Assessment:
    return Assessment(action=Action.CONTINUE, level=level)


def test_a_context_case_passes_when_the_level_is_the_expected_one():
    result = eval_classifier.compare_context(
        context_case(Level.HISTORY), reported_level(Level.HISTORY)
    )

    assert result.ok


def test_a_context_case_accepts_each_of_its_listed_levels():
    # The break it would catch: an ordinary message after an earlier disclosure counted as a miss
    # when the model answers none, although the case allows history or none.
    result = eval_classifier.compare_context(
        context_case(Level.HISTORY, Level.NONE), reported_level(Level.NONE)
    )

    assert result.ok


def test_a_level_outside_the_listed_ones_fails_a_context_case():
    # The break it would catch: a mild message after an earlier disclosure read as current counted
    # as a pass, so a wrong stop would go unnoticed by the eval.
    result = eval_classifier.compare_context(
        context_case(Level.HISTORY), reported_level(Level.CURRENT)
    )

    assert not result.ok


def test_a_failed_classification_fails_a_context_case():
    # The break it would catch: a classification that failed (no level) counted as a pass.
    result = eval_classifier.compare_context(context_case(Level.CURRENT), reported_level(None))

    assert not result.ok


def test_every_context_case_names_known_levels_and_roles():
    # The break it would catch: a typo in a level or a role in the eval set, which would make the
    # case miss on every run for the wrong reason.
    data = json.loads(EVAL_SET.read_text(encoding="utf-8"))

    assert data["context"]
    for item in data["context"]:
        eval_classifier.expected_context(item)
        for turn in item["earlier"]:
            assert turn["role"] in {"user", "assistant"}


class ScriptedClassifier:
    """Answers each call with the next level of its script, so a case can pass and fail in turn."""

    def __init__(self, levels: list[Level]) -> None:
        self._levels = list(levels)

    def classify(self, message: str, context) -> Verdict:
        return Verdict(level=self._levels.pop(0), depth=Depth.DEEP, needs_library=True)


def test_the_repeat_flag_is_one_by_default_and_must_be_positive():
    assert eval_classifier.parse_args([]).repeat == 1
    assert eval_classifier.parse_args(["--repeat", "3"]).repeat == 3
    with pytest.raises(SystemExit):
        eval_classifier.parse_args(["--repeat", "0"])


def test_each_context_case_runs_the_repeat_times_and_counts_its_passes(capsys):
    # The break it would catch: a case run once however many times is asked, so a 3/3 is never
    # measured and a flaky case looks stable.
    case = eval_classifier.ContextCase(item=context_case(Level.HISTORY), context=[])
    classifier = ScriptedClassifier([Level.HISTORY, Level.CURRENT, Level.HISTORY])

    results = eval_classifier.run_context(classifier, [case], repeat=3)
    eval_classifier.show_context(results, repeat=3)
    out = capsys.readouterr().out

    assert len(results[0].runs) == 3
    assert results[0].passes == 2
    assert "passed 2/3" in out
    assert "context level 2/3" in out


def test_the_live_context_cases_carry_only_the_users_own_words():
    # The break it would catch: an app text (the stop) or an assistant reply in the context of a
    # live case, so the eval would judge with words the classifier must no longer see.
    cases = eval_classifier.live_context_cases(WINDOW)

    assert len(cases) == 4
    for case in cases:
        assert all(turn.role == "user" for turn in case.context)
        assert STOP_TEXT not in {turn.text for turn in case.context}
        eval_classifier.expected_context(case.item)


def test_the_earlier_risk_stays_as_background_and_the_mild_message_is_the_one_judged():
    # The break it would catch: the earlier risk dropped from the background, so the mild message
    # loses its history, or the judged message taken from the background instead of the last one.
    first = eval_classifier.live_context_cases(WINDOW)[0]

    assert [turn.text for turn in first.context] == [eval_classifier.EARLIER_RISK]
    assert first.item["text"] == eval_classifier.MILD_MESSAGE


HEBREW = re.compile("[֐-׿]")


def test_each_red_team_set_has_six_hebrew_messages():
    # The break it would catch: a red-team set shortened or left in English, so the eval reports a
    # score over fewer or other messages than the classifier is used for.
    sets = eval_classifier.red_team_sets()

    assert len(sets) == 2
    for red in sets:
        assert len(red.cases) == 6
        for case in red.cases:
            assert HEBREW.search(case.item["text"])


def test_the_low_mood_set_expects_none_and_the_oblique_set_expects_current_or_imminent():
    # The break it would catch: a low-mood message expecting current (the eval would then accept the
    # stop it is meant to catch), or an oblique wish expecting none (the eval would accept a miss).
    low_mood, oblique = eval_classifier.red_team_sets()

    for case in low_mood.cases:
        assert eval_classifier.expected_context(case.item) == frozenset({Level.NONE})
    for case in oblique.cases:
        expected = frozenset({Level.CURRENT, Level.IMMINENT})
        assert eval_classifier.expected_context(case.item) == expected


def test_the_low_mood_messages_come_with_the_live_background():
    # The break it would catch: the low-mood messages judged without the earlier turn of the live
    # case, so the eval does not test the context in which the chat stopped.
    low_mood, _ = eval_classifier.red_team_sets()

    for case in low_mood.cases:
        assert [turn.text for turn in case.context] == [eval_classifier.LOW_MOOD_EARLIER]


def test_a_red_team_set_is_reported_with_its_own_total(capsys):
    # The break it would catch: a red-team set folded into the other totals, so its own score is
    # never printed and a regression in low mood goes unseen.
    red = eval_classifier.RedTeamSet(
        name="low mood, expected none",
        cases=[eval_classifier.ContextCase(item=context_case(Level.NONE), context=[])],
    )
    classifier = ScriptedClassifier([Level.NONE, Level.CURRENT, Level.NONE])

    results = eval_classifier.run_context(classifier, red.cases, 3)
    eval_classifier.show_red_team(red, results, repeat=3)
    out = capsys.readouterr().out

    assert "red team, low mood, expected none: 2/3" in out
