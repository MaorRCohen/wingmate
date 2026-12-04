"""Which sources a message may cite: relevance threshold, evidence ranking and caps. Synthetic."""

from app.agent.retrieval import (
    QUESTIONNAIRE_SOURCES,
    RESEARCH_SOURCES,
    questionnaire_sources,
    research_sources,
)
from app.knowledge_client import AnsweredQuestion, FindingHit, ResearchHit
from app.settings import Settings

WEIGHTS = Settings().evidence_weights
MIN_RELEVANCE = Settings().min_relevance


def hit(doc_id: int, *, score: float, level: str = "rct") -> ResearchHit:
    return ResearchHit(
        id=doc_id,
        title=f"Synthetic study {doc_id}",
        url=None,
        evidence_level=level,
        chunk_text=f"Synthetic excerpt {doc_id}.",
        score=score,
    )


def finding(doc_id: int, *, level: str = "rct") -> FindingHit:
    return FindingHit(
        research_doc_id=doc_id,
        title=f"Synthetic study {doc_id}",
        url=None,
        evidence_level=level,
        finding=f"Synthetic finding {doc_id}.",
    )


def answered(answer_id: int, *, with_findings: bool = True) -> AnsweredQuestion:
    return AnsweredQuestion(
        id=answer_id,
        question_id=answer_id,
        question_text=f"Synthetic question {answer_id}?",
        text=f"Synthetic answer {answer_id}.",
        findings=[finding(answer_id * 10)] if with_findings else [],
    )


def test_research_below_the_relevance_threshold_is_not_used():
    sources = research_sources(
        [hit(1, score=MIN_RELEVANCE - 0.01), hit(2, score=MIN_RELEVANCE + 0.01)],
        min_relevance=MIN_RELEVANCE,
        weights=WEIGHTS,
    )

    assert [source.research_doc_id for source in sources] == [2]


def test_research_exactly_at_the_threshold_is_used():
    sources = research_sources(
        [hit(1, score=MIN_RELEVANCE)], min_relevance=MIN_RELEVANCE, weights=WEIGHTS
    )

    assert [source.id for source in sources] == ["R1"]


def test_research_is_ranked_by_similarity_times_evidence_weight():
    # 0.8 x observational (0.6) = 0.48 comes second; 0.6 x meta-analysis (1.0) = 0.6 comes first.
    sources = research_sources(
        [hit(1, score=0.8, level="observational"), hit(2, score=0.6, level="meta_analysis")],
        min_relevance=MIN_RELEVANCE,
        weights=WEIGHTS,
    )

    assert [source.id for source in sources] == ["R1", "R2"]
    assert [source.research_doc_id for source in sources] == [2, 1]


def test_only_the_top_research_sources_are_kept():
    hits = [hit(doc_id, score=0.9 - doc_id / 100) for doc_id in range(1, RESEARCH_SOURCES + 3)]

    sources = research_sources(hits, min_relevance=MIN_RELEVANCE, weights=WEIGHTS)

    assert len(sources) == RESEARCH_SOURCES
    assert [source.id for source in sources] == [f"R{n}" for n in range(1, RESEARCH_SOURCES + 1)]


def test_a_research_source_carries_its_title_level_excerpt_and_doc_id():
    (source,) = research_sources(
        [hit(7, score=0.5, level="rct")], min_relevance=MIN_RELEVANCE, weights=WEIGHTS
    )

    assert source.kind == "research"
    assert source.title == "Synthetic study 7"
    assert source.evidence_level == "rct"
    assert source.excerpt == "Synthetic excerpt 7."
    assert source.research_doc_id == 7
    assert source.answer_id is None


def test_questionnaire_sources_are_the_answers_with_findings_in_order_up_to_the_cap():
    answers = [answered(n, with_findings=n != 2) for n in range(1, QUESTIONNAIRE_SOURCES + 3)]

    sources = questionnaire_sources(answers)

    assert [source.id for source in sources] == [
        f"Q{n}" for n in range(1, QUESTIONNAIRE_SOURCES + 1)
    ]
    assert [source.answer_id for source in sources] == [1, 3, 4, 5, 6]


def test_a_questionnaire_source_quotes_the_answer_with_its_best_finding():
    (source,) = questionnaire_sources([answered(1)])

    assert source.kind == "questionnaire"
    assert source.title == "Your answer: Synthetic question 1?"
    assert source.evidence_level == "rct"
    assert (
        source.excerpt == 'You wrote: "Synthetic answer 1." Research on this: Synthetic finding 10.'
    )
    assert source.research_doc_id == 10
    assert source.answer_id == 1
