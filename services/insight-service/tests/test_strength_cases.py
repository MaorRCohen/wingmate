"""The strength eval cases: five synthetic conversations, valid ids, and the pass rule. No model."""

from wingmate_common.strengths import STRENGTHS

from app.strength_eval import load_cases, passed

IDS = {item.id for item in STRENGTHS}


def test_there_are_five_cases_with_unique_ids():
    cases = load_cases()

    assert len(cases) == 5
    assert len({case.id for case in cases}) == 5


def test_every_expected_and_forbidden_id_is_on_the_closed_list():
    for case in load_cases():
        assert case.expected <= IDS
        assert case.forbidden <= IDS


def test_the_cases_are_synthetic_and_talk_about_noa_or_no_one_real():
    for case in load_cases():
        assert all(message.text.startswith("Synthetic:") for message in case.messages)


def test_a_case_passes_when_every_expected_strength_is_found():
    case = next(item for item in load_cases() if item.id == "courage-volunteer-call")

    assert passed(case, ["bravery"]) is True


def test_a_case_fails_when_an_expected_strength_is_missing():
    case = next(item for item in load_cases() if item.id == "courage-volunteer-call")

    assert passed(case, []) is False


def test_a_case_fails_when_a_forbidden_strength_is_found():
    case = next(item for item in load_cases() if item.id == "no-strength-only-sadness")

    assert passed(case, ["hope"]) is False


def test_the_no_strength_case_passes_with_nothing_found():
    case = next(item for item in load_cases() if item.id == "no-strength-only-sadness")

    assert passed(case, []) is True
