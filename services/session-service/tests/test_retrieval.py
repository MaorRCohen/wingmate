"""Which sources a message may cite, and what the model knows as background. Synthetic only.

The ranking rule: relevance first. Similarities are grouped into bands of EVIDENCE_TIE_BAND. Two
cards in the same band are "similar relevance", and then the evidence level decides (high, then
medium, then low); within one band and one level the more similar card wins. A card in a higher
band always ranks first, whatever its evidence level.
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

WEIGHTS = Settings().evidence_weights
TIE_BAND = Settings().evidence_tie_band
MIN_RELEVANCE = Settings().min_relevance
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
        list(hits), min_relevance=MIN_RELEVANCE, weights=WEIGHTS, tie_band=TIE_BAND
    )
    return [source.research_doc_id for source in sources]


def answered(n: int) -> AnsweredQuestion:
    return AnsweredQuestion(
        question_text=f"Synthetic question {n}?",
        text=f"Synthetic answer {n}.",
    )


def test_the_evidence_weights_are_the_three_levels_in_order():
    assert set(WEIGHTS) == {"high", "medium", "low"}
    assert WEIGHTS["high"] > WEIGHTS["medium"] > WEIGHTS["low"] > 0


def test_research_below_the_relevance_threshold_is_not_used():
    sources = research_sources(
        [hit(1, score=MIN_RELEVANCE - 0.01), hit(2, score=MIN_RELEVANCE + 0.01)],
        min_relevance=MIN_RELEVANCE,
        weights=WEIGHTS,
        tie_band=TIE_BAND,
    )

    assert [source.research_doc_id for source in sources] == [2]


def test_research_exactly_at_the_threshold_is_used():
    sources = research_sources(
        [hit(1, score=MIN_RELEVANCE)],
        min_relevance=MIN_RELEVANCE,
        weights=WEIGHTS,
        tie_band=TIE_BAND,
    )

    assert [source.id for source in sources] == ["R1"]


def test_a_clearly_more_relevant_medium_card_beats_a_weak_high_card():
    # The weak high card (0.35) would win on evidence alone. It is many bands below 0.80.
    assert ranked(hit(1, score=0.35, level="high"), hit(2, score=0.80, level="medium")) == [2, 1]


def test_one_band_of_relevance_is_enough_for_relevance_to_decide():
    # 0.61 and 0.66 fall in different bands, so the 0.66 medium card goes first, not the high one.
    assert ranked(hit(1, score=0.61, level="high"), hit(2, score=0.66, level="medium")) == [2, 1]


def test_the_evidence_level_breaks_a_tie_between_similar_cards():
    # 0.61 and 0.64 are in the same band (0.60 to 0.65): the high card goes first.
    assert ranked(hit(1, score=0.61, level="medium"), hit(2, score=0.64, level="high")) == [2, 1]


def test_within_a_band_and_a_level_the_more_similar_card_wins():
    assert ranked(hit(1, score=0.61, level="medium"), hit(2, score=0.64, level="medium")) == [2, 1]


def test_within_a_band_the_levels_go_high_then_medium_then_low():
    assert ranked(
        hit(1, score=0.61, level="low"),
        hit(2, score=0.63, level="medium"),
        hit(3, score=0.62, level="high"),
    ) == [3, 2, 1]


def test_only_the_top_research_sources_are_kept():
    hits = [hit(doc_id, score=0.9 - doc_id / 100) for doc_id in range(1, RESEARCH_SOURCES + 3)]

    sources = research_sources(
        hits, min_relevance=MIN_RELEVANCE, weights=WEIGHTS, tie_band=TIE_BAND
    )

    assert len(sources) == RESEARCH_SOURCES
    assert [source.id for source in sources] == [f"R{n}" for n in range(1, RESEARCH_SOURCES + 1)]


def test_a_research_source_carries_its_title_level_excerpt_and_doc_id():
    (source,) = research_sources(
        [hit(7, score=0.5, level="high")],
        min_relevance=MIN_RELEVANCE,
        weights=WEIGHTS,
        tie_band=TIE_BAND,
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
