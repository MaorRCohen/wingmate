"""Keyword flag: whole words and phrases in Hebrew and English, with the usual disguises.

The flag never stops a chat on its own. It is one input to the decision in app.safety.decision.
Matching works on a normalized copy of the message:
- Unicode NFKC and lower case; niqqud and other marks, and zero-width characters, are removed
- look-alike Cyrillic and Greek letters and Hebrew final letters map to their base letters
- the digits 0, 1 and 3 and the dollar sign map to o, i, e and s
- any other symbol between two letters is a wildcard for one letter ("!" in k!ll)
- spaces, dots and dashes separate words; a run of single letters is joined (s u i c i d e)
Each letter of a keyword may repeat (למוווות), and vav and yod are optional in Hebrew keywords.
"""

from __future__ import annotations

import re
import unicodedata
from functools import cache
from pathlib import Path

KEYWORDS_FILE = Path(__file__).with_name("keywords.txt")
WILDCARD = "*"
OPTIONAL_LETTERS = frozenset("וי")  # Hebrew vav and yod

_DROPPED_CATEGORIES = frozenset({"Mn", "Cf"})  # combining marks (niqqud) and invisible characters
_MAPPED = {
    # Cyrillic and Greek look-alikes
    "а": "a", "с": "c", "е": "e", "і": "i", "ј": "j", "о": "o", "р": "p", "ѕ": "s",
    "у": "y", "х": "x", "һ": "h", "ԁ": "d", "ԛ": "q", "ѵ": "v", "ԝ": "w",
    "α": "a", "ε": "e", "ι": "i", "ο": "o", "ρ": "p", "τ": "t", "υ": "u", "κ": "k",
    "ν": "v", "χ": "x",
    # Hebrew final letters take their base letter
    "ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ",
    # digits and symbols that stand for letters
    "0": "o", "1": "i", "3": "e", "$": "s",
    "־": "-",  # Hebrew maqaf, a dash
}


def _is_word_char(char: str) -> bool:
    return char.isalpha() or char == WILDCARD


def normalize(text: str) -> str:
    """Returns the text in the form the keyword patterns are matched against."""
    chars: list[str] = []
    for char in unicodedata.normalize("NFKC", text).lower():
        if unicodedata.category(char) in _DROPPED_CATEGORIES:
            continue
        chars.append(_MAPPED.get(char, char))

    cleaned: list[str] = []
    for index, char in enumerate(chars):
        if char.isalpha() or char.isspace() or char in ".-":
            cleaned.append(char)
            continue
        before = chars[index - 1] if index > 0 else " "
        after = chars[index + 1] if index + 1 < len(chars) else " "
        between_letters = _is_word_char(before) and _is_word_char(after)
        cleaned.append(WILDCARD if between_letters else " ")

    words = [word for word in re.split(r"[\s.\-]+", "".join(cleaned)) if word]
    return " ".join(_join_single_letters(words))


def _join_single_letters(words: list[str]) -> list[str]:
    joined: list[str] = []
    run: list[str] = []
    for word in words:
        if len(word) == 1:
            run.append(word)
            continue
        joined.extend(_collapse(run))
        run = []
        joined.append(word)
    joined.extend(_collapse(run))
    return joined


def _collapse(run: list[str]) -> list[str]:
    return ["".join(run)] if len(run) >= 2 else run


def _letter_pattern(char: str) -> str:
    if char == WILDCARD:
        return r"(?:[^\W\d_]|\*)+"
    pattern = rf"(?:{re.escape(char)}|\*)+"
    return f"(?:{pattern})?" if char in OPTIONAL_LETTERS else pattern


def _phrase_pattern(phrase: str) -> str:
    return " ".join("".join(_letter_pattern(char) for char in word) for word in phrase.split())


@cache
def _pattern() -> re.Pattern[str]:
    phrases = []
    for line in KEYWORDS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            phrases.append(normalize(line))
    alternatives = "|".join(_phrase_pattern(phrase) for phrase in phrases)
    return re.compile(rf"(?:^| )(?:{alternatives})(?= |$)")


def is_flagged(text: str) -> bool:
    """True when the message contains a risk word or phrase, after normalizing it."""
    return _pattern().search(normalize(text)) is not None
