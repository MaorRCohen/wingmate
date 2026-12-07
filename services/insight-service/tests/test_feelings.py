"""The shared closed list of feelings (wingmate_common.feelings). Tests run in insight-service, the
service that stores feelings. Synthetic data only."""

import pytest

from wingmate_common.feelings import FEELINGS, Group, feeling, is_mixed

EXPECTED = [
    ("sadness", "עצב", Group.HARD),
    ("loneliness", "בדידות", Group.HARD),
    ("anger", "כעס", Group.HARD),
    ("fear_worry", "פחד ודאגה", Group.HARD),
    ("shame", "בושה", Group.HARD),
    ("guilt", "אשמה", Group.HARD),
    ("emptiness", "ריקנות", Group.HARD),
    ("longing", "געגוע", Group.HARD),
    ("joy", "שמחה", Group.GOOD),
    ("humor", "צחוק והומור", Group.GOOD),
    ("relief", "הקלה", Group.GOOD),
    ("hope", "תקווה", Group.GOOD),
    ("calm", "רוגע", Group.GOOD),
    ("pride", "גאווה", Group.GOOD),
    ("closeness", "קרבה וחום", Group.GOOD),
    ("unclear", "לא ברור", Group.UNCLEAR),
]


def test_the_closed_list_is_exactly_the_agreed_feelings():
    assert [(item.id, item.label, item.group) for item in FEELINGS] == EXPECTED


def test_ids_are_unique_stable_english_identifiers():
    ids = [item.id for item in FEELINGS]

    assert len(ids) == len(set(ids))
    assert all(item.isascii() and item.islower() for item in ids)


def test_feeling_looks_up_one_entry_by_id():
    found = feeling("loneliness")

    assert found.label == "בדידות"
    assert found.group is Group.HARD


def test_an_unknown_feeling_id_is_refused():
    with pytest.raises(ValueError):
        feeling("not-a-feeling")


@pytest.mark.parametrize(
    ("ids", "expected"),
    [
        (["sadness", "joy"], True),  # hard and good together
        (["relief", "anger", "calm"], True),
        (["sadness", "loneliness"], False),  # hard only
        (["hope", "pride"], False),  # good only
        (["unclear"], False),
        (["unclear", "sadness"], False),  # unclear does not make a mix
        ([], False),
    ],
)
def test_is_mixed_is_true_only_when_hard_and_good_are_both_present(
    ids: list[str], expected: bool
):
    assert is_mixed(ids) is expected


def test_is_mixed_refuses_an_unknown_id():
    with pytest.raises(ValueError):
        is_mixed(["sadness", "not-a-feeling"])
