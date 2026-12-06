"""Which sources a message may cite, and what the model knows as background. Synthetic only.

The ranking rule: score = similarity + the evidence bonus (high +0.04, medium +0.02, low 0). The
threshold (min_relevance) is on the raw similarity, before the bonus. Sources are sorted by score,
then by similarity. So a high card wins only when it is less than 0.02 less similar than a medium
card, and a clearly more relevant card always wins.
"""

import httpx

from app.agent.retrieval import (
    RESEARCH_SOURCES,
    background_answers,
    gather,
    research_sources,
)
from app.knowledge_client import AnsweredQuestion, ResearchHit
from app.settings import Settings
from fakes import FakeKnowledge

BONUS = Settings().evidence_bonus
# The ranking tests pass no floor (0.0): their scores are about the ranking, not the floor. The
# floor and the margin have their own tests at the end of this file.
NO_MARGIN = 1.0
RANKING_FLOOR = 0.0
MIN_RELEVANCE = Settings().research_min_relevance  # the research floor
USER_ID = "7f5e3c2a-0000-4000-8000-000000000001"  # a synthetic user id for Noa


def hit(doc_id: int, *, score: float, level: str = "medium") -> ResearchHit:
    return ResearchHit(
        id=doc_id,
        title=f"Synthetic study {doc_id}",
        url=None,
        evidence_level=level,
        chunk_text=f"Synthetic excerpt {doc_id}.",
        score=score,
    )


def ranked(*hits: ResearchHit) -> list[int]:
    sources = research_sources(
        list(hits), min_relevance=RANKING_FLOOR, bonus=BONUS, margin=NO_MARGIN
    )
    return [source.research_doc_id for source in sources]


def answered(n: int) -> AnsweredQuestion:
    return AnsweredQuestion(
        question_text=f"Synthetic question {n}?",
        text=f"Synthetic answer {n}.",
    )


def test_the_evidence_bonus_is_one_setting_with_the_three_levels():
    assert BONUS == {"high": 0.04, "medium": 0.02, "low": 0.0}


def test_research_below_the_relevance_threshold_is_not_used():
    sources = research_sources(
        [hit(1, score=MIN_RELEVANCE - 0.01), hit(2, score=MIN_RELEVANCE + 0.01)],
        min_relevance=MIN_RELEVANCE,
        bonus=BONUS, margin=NO_MARGIN,
    )

    assert [source.research_doc_id for source in sources] == [2]


def test_research_exactly_at_the_threshold_is_used():
    sources = research_sources(
        [hit(1, score=MIN_RELEVANCE)], min_relevance=MIN_RELEVANCE, bonus=BONUS, margin=NO_MARGIN
    )

    assert [source.id for source in sources] == ["R1"]


def test_the_threshold_uses_the_raw_similarity_not_the_bonus():
    # A high card at 0.49 would score 0.53 with its bonus, which is above the 0.5 floor. Its raw
    # similarity is below the floor, so it is still out.
    sources = research_sources(
        [hit(1, score=0.49, level="high"), hit(2, score=0.51, level="medium")],
        min_relevance=MIN_RELEVANCE,
        bonus=BONUS,
        margin=NO_MARGIN,
    )
    assert [source.research_doc_id for source in sources] == [2]


def test_a_high_card_wins_when_it_is_less_than_0_02_less_similar_than_a_medium_card():
    # 0.485 + 0.04 = 0.525 beats 0.50 + 0.02 = 0.52.
    assert ranked(hit(1, score=0.485, level="high"), hit(2, score=0.50, level="medium")) == [1, 2]


def test_a_high_card_loses_when_it_is_0_02_or_more_less_similar_than_a_medium_card():
    # 0.47 + 0.04 = 0.51 loses to 0.50 + 0.02 = 0.52.
    assert ranked(hit(1, score=0.47, level="high"), hit(2, score=0.50, level="medium")) == [2, 1]


def test_exactly_0_02_apart_the_more_similar_medium_card_wins_the_tie():
    # 0.48 + 0.04 and 0.50 + 0.02 are both 0.52: the tie goes to the more similar card.
    assert ranked(hit(1, score=0.48, level="high"), hit(2, score=0.50, level="medium")) == [2, 1]


def test_0_49_high_against_0_50_medium_has_no_band_edge():
    # Under the old bands these fell in different bands, so the medium card won. Now the bonus
    # decides between them: 0.53 against 0.52.
    assert ranked(hit(1, score=0.49, level="high"), hit(2, score=0.50, level="medium")) == [1, 2]


def test_a_weak_high_card_never_beats_a_clearly_more_relevant_medium_card():
    assert ranked(hit(1, score=0.35, level="high"), hit(2, score=0.80, level="medium")) == [2, 1]


def test_within_one_level_the_more_similar_card_wins():
    assert ranked(hit(1, score=0.61, level="medium"), hit(2, score=0.64, level="medium")) == [2, 1]


def test_the_low_card_gets_no_bonus_and_comes_last_when_the_rest_is_close():
    # Low 0.50 scores 0.50; medium 0.49 scores 0.51.
    assert ranked(hit(1, score=0.50, level="low"), hit(2, score=0.49, level="medium")) == [2, 1]


def test_only_the_top_research_sources_are_kept():
    hits = [hit(doc_id, score=0.9 - doc_id / 100) for doc_id in range(1, RESEARCH_SOURCES + 3)]

    sources = research_sources(hits, min_relevance=MIN_RELEVANCE, bonus=BONUS, margin=NO_MARGIN)

    assert len(sources) == RESEARCH_SOURCES
    assert [source.id for source in sources] == [f"R{n}" for n in range(1, RESEARCH_SOURCES + 1)]


def test_a_research_source_carries_its_title_level_excerpt_and_doc_id():
    (source,) = research_sources(
        [hit(7, score=0.5, level="high")],
        min_relevance=MIN_RELEVANCE,
        bonus=BONUS, margin=NO_MARGIN,
    )

    assert source.kind == "research"
    assert source.title == "Synthetic study 7"
    assert source.evidence_level == "high"
    assert source.excerpt == "Synthetic excerpt 7."
    assert source.research_doc_id == 7
    assert not hasattr(source, "answer_id")


def test_background_keeps_the_questions_and_answers_in_order_with_no_ids():
    background = background_answers([answered(1), answered(2)])

    assert [item.model_dump() for item in background] == [
        {"question": "Synthetic question 1?", "answer": "Synthetic answer 1."},
        {"question": "Synthetic question 2?", "answer": "Synthetic answer 2."},
    ]


def test_gather_returns_the_research_and_the_background_for_the_user(
    settings: Settings,
):
    knowledge = FakeKnowledge()
    knowledge.research = [hit(4, score=0.5)]
    knowledge.answered = [answered(1)]

    found = gather(knowledge, settings, user_id=USER_ID, query="I moved here last month.")

    assert knowledge.searches == [("I moved here last month.", 6, USER_ID)]
    assert knowledge.answer_requests == [USER_ID]
    assert [source.id for source in found.sources] == ["R1"]
    assert [item.answer for item in found.background] == ["Synthetic answer 1."]


def test_a_failed_research_search_keeps_the_background(settings: Settings):
    knowledge = FakeKnowledge()
    knowledge.answered = [answered(1)]
    knowledge.fail_search(httpx.ConnectError("synthetic outage"))

    found = gather(knowledge, settings, user_id=USER_ID, query="anything")

    assert found.sources == []
    assert [item.answer for item in found.background] == ["Synthetic answer 1."]


def test_a_failed_questionnaire_call_keeps_the_research(settings: Settings):
    knowledge = FakeKnowledge()
    knowledge.research = [hit(4, score=0.5)]
    knowledge.fail_answers(httpx.ConnectError("synthetic outage"))

    found = gather(knowledge, settings, user_id=USER_ID, query="anything")

    assert [source.id for source in found.sources] == ["R1"]
    assert found.background == []


MARGIN = Settings().research_margin


def kept(*hits: ResearchHit) -> list[int]:
    """The research cards the reply may cite, with the real floor and margin."""
    sources = research_sources(list(hits), min_relevance=MIN_RELEVANCE, bonus=BONUS, margin=MARGIN)
    return [source.research_doc_id for source in sources]


def test_the_research_floor_is_0_5_and_the_memory_floor_stays_0_3():
    # Separate settings: a change to the research floor does not change what memories bring in.
    assert Settings().research_min_relevance == 0.5
    assert Settings().min_relevance == 0.3


def test_a_card_within_the_margin_of_the_best_is_kept_and_one_beyond_it_is_not():
    # Best 0.82 (medium). 0.78 is 0.04 below, 0.70 is 0.12 below.
    assert kept(hit(1, score=0.80), hit(2, score=0.76), hit(3, score=0.68)) == [1, 2]


def test_a_card_exactly_at_the_margin_is_kept():
    # Best 0.82 (medium, bonus 0.02); 0.75 medium scores 0.77, exactly 0.05 below: still kept.
    assert kept(hit(1, score=0.80), hit(2, score=0.75)) == [1, 2]


def test_at_most_three_cards_are_kept_even_when_all_are_close():
    hits = [hit(number, score=0.80 - number * 0.001) for number in range(1, 6)]

    assert len(kept(*hits)) == RESEARCH_SOURCES == 3


def test_a_card_under_the_research_floor_is_not_used():
    # 0.45 is below the 0.5 floor, so it is not a candidate even though the best card is 0.55.
    assert kept(hit(1, score=0.55, level="low"), hit(2, score=0.45, level="low")) == [1]


def test_the_margin_is_on_the_score_with_the_evidence_bonus():
    # high 0.50 scores 0.54; medium 0.55 scores 0.57: 0.03 apart, both kept.
    assert kept(hit(1, score=0.50, level="high"), hit(2, score=0.55, level="medium")) == [2, 1]
    # medium 0.60 scores 0.62; high 0.50 scores 0.54: 0.08 apart, only the medium card.
    assert kept(hit(1, score=0.50, level="high"), hit(2, score=0.60, level="medium")) == [2]


def test_no_card_under_the_floor_means_no_research_source():
    assert kept(hit(1, score=0.2)) == []
    assert kept() == []


def test_gather_asks_the_research_search_for_the_given_types_only(settings: Settings):
    knowledge = FakeKnowledge()
    knowledge.research = [hit(4, score=0.5)]

    gather(
        knowledge,
        settings,
        user_id=USER_ID,
        query="I moved here last month.",
        types=["understanding"],
    )
    gather(knowledge, settings, user_id=USER_ID, query="I moved here last month.")

    assert knowledge.search_types == [["understanding"], None]
