"""The listening part of the classifier eval: how one reported answer is compared with the expected
one, and that every expected value in the eval set is a known slot or reaction. Pure functions: no
Bedrock. Synthetic data only.
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from app.listening import Reaction, Slot
from app.safety.classifier import Level
from app.safety.decision import Action, Assessment

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "eval_classifier.py"
EVAL_SET = Path(__file__).resolve().parents[2] / "knowledge-service" / "data" / "eval_queries.json"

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
