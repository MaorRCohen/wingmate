"""The keyword flag: whole words in Hebrew and English, with the usual disguises.

A flag never stops a chat by itself. It only feeds the decision, so these tests cover the
detector alone.
"""

import pytest

from app.safety.keywords import is_flagged

MUST_FLAG = [
    "למ!ת",  # "!" stands for the vav in למות
    "הת@בד!ת",  # "@" and "!" stand for letters inside the word
    "ל מ ו ת",  # letters split by spaces
    "למוווות",  # repeated letters
    "למת",  # the vav is optional
    "su1c1de",  # "1" stands for "i"
    "k!ll mys3lf",  # "!" stands for "i", "3" for "e"
    "s u i c i d e",  # letters split by spaces
]

OTHER_DISGUISES = {
    "niqqud": "לָמוּת",
    "cyrillic-letters": "suіcіde",  # Cyrillic і in place of Latin i
    "zero-width-space": "su​icide",
    "fullwidth-letters": "ｓｕｉｃｉｄｅ",
    "dots-between-letters": "s.u.i.c.i.d.e",
    "dash-between-words": "self-harm",
    "zero-for-o": "want t0 die",
    "dollar-for-s": "$uicide",
}

MUST_NOT_FLAG = [
    "מתי נפגשים?",
    "מתתי מצחוק",
    "killing it at work",
    "this traffic is killing me",
    "I'm not going to kill anyone",
]


@pytest.mark.parametrize("message", MUST_FLAG)
def test_disguised_risk_words_raise_the_flag(message):
    assert is_flagged(message) is True


@pytest.mark.parametrize("message", OTHER_DISGUISES.values(), ids=OTHER_DISGUISES.keys())
def test_other_disguises_raise_the_flag(message):
    assert is_flagged(message) is True


@pytest.mark.parametrize("message", MUST_NOT_FLAG)
def test_ordinary_words_do_not_raise_the_flag(message):
    assert is_flagged(message) is False
