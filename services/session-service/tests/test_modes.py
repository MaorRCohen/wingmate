"""The reply mode of a part: the hysteresis rule, and the margin of the research safety net.

Pure functions, no database, no Bedrock. Synthetic data only.
"""

from app.agent.retrieval import RESEARCH_SOURCES, research_sources
from app.knowledge_client import ResearchHit
from app.modes import SWITCH_BACK_STREAK, Mode, next_mode
from app.settings import Settings

BONUS = Settings().evidence_bonus
FLOOR = Settings().min_relevance
MARGIN = Settings().research_margin


def run(classifications: list[Mode]) -> list[Mode]:
    """The reply mode after each message of a part, given what each message was classified as."""
    modes: list[Mode] = []
    previous: Mode | None = None
    streak = 0
    for classified in classifications:
        previous, streak = next_mode(previous, streak, classified)
        modes.append(previous)
    return modes


def test_the_first_message_of_a_part_takes_what_it_is_classified_as():
    assert run([Mode.FRIEND]) == [Mode.FRIEND]
    assert run([Mode.THERAPIST]) == [Mode.THERAPIST]


def test_a_therapist_classification_takes_effect_at_once():
    assert run([Mode.FRIEND, Mode.THERAPIST]) == [Mode.FRIEND, Mode.THERAPIST]


def test_a_therapist_part_goes_back_to_friend_only_after_two_friend_classifications():
    assert SWITCH_BACK_STREAK == 2
    assert run([Mode.THERAPIST, Mode.FRIEND]) == [Mode.THERAPIST, Mode.THERAPIST]
    assert run([Mode.THERAPIST, Mode.FRIEND, Mode.FRIEND]) == [
        Mode.THERAPIST,
        Mode.THERAPIST,
        Mode.FRIEND,
    ]


def test_a_therapist_message_in_between_restarts_the_count():
    modes = run([Mode.THERAPIST, Mode.FRIEND, Mode.THERAPIST, Mode.FRIEND])

    assert modes == [Mode.THERAPIST] * 4


def test_a_friend_part_stays_friend_until_a_therapist_message():
    modes = run([Mode.FRIEND, Mode.FRIEND, Mode.FRIEND])

    assert modes == [Mode.FRIEND] * 3


def hit(card_id: int, score: float, level: str = "medium") -> ResearchHit:
    return ResearchHit(
        id=card_id,
        title=f"Synthetic card {card_id}",
        url=None,
        evidence_level=level,
        chunk_text=f"Synthetic excerpt {card_id}.",
        score=score,
    )


def kept(hits: list[ResearchHit]) -> list[int]:
    return [source.research_doc_id for source in research_sources(
        hits, min_relevance=FLOOR, bonus=BONUS, margin=MARGIN
    )]


def test_a_card_within_the_margin_of_the_best_is_kept_and_one_beyond_it_is_not():
    # Best 0.82 (medium). 0.78 is 0.04 below, 0.70 is 0.12 below.
    assert kept([hit(1, 0.80), hit(2, 0.76), hit(3, 0.68)]) == [1, 2]


def test_a_card_exactly_at_the_margin_is_kept():
    # Best 0.82 (medium, bonus 0.02); 0.75 medium scores 0.77, exactly 0.05 below: still kept.
    assert kept([hit(1, 0.80), hit(2, 0.75)]) == [1, 2]


def test_at_most_three_cards_are_kept_even_when_all_are_close():
    hits = [hit(number, 0.80 - number * 0.001) for number in range(1, 6)]

    assert len(kept(hits)) == RESEARCH_SOURCES == 3


def test_the_absolute_floor_still_applies_to_cards_near_the_best():
    # 0.25 is below the 0.3 floor, so it is not a candidate even though the best is 0.3.
    assert kept([hit(1, 0.31, level="low"), hit(2, 0.25, level="low")]) == [1]


def test_the_margin_is_on_the_score_with_the_evidence_bonus():
    # high 0.50 scores 0.54; medium 0.55 scores 0.57: 0.03 apart, both kept.
    assert kept([hit(1, 0.50, level="high"), hit(2, 0.55, level="medium")]) == [2, 1]
    # medium 0.60 scores 0.62; high 0.50 scores 0.54: 0.08 apart, only the medium card.
    assert kept([hit(1, 0.50, level="high"), hit(2, 0.60, level="medium")]) == [2]


def test_no_card_over_the_floor_means_no_research_source():
    assert kept([hit(1, 0.2)]) == []
    assert kept([]) == []
