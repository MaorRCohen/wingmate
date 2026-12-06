"""Retrieval and verified citations in /chat: what the model sees, and the checks on its reply.

The model and knowledge-service are fakes, so each test sets exactly what the model replies and
what knowledge-service returns. The questionnaire is background: never a source, never cited.
Synthetic data only (persona "Noa").
"""

import uuid

import httpx
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.agent.prompts import BACKGROUND_RULES, FALLBACK_TEXT, NO_SOURCES_RULES
from app.agent.retrieval import RESEARCH_CANDIDATES
from app.db import Citation
from app.knowledge_client import AnsweredQuestion, ResearchHit
from app.safety.classifier import Level
from fakes import FakeChatModel, FakeClassifier, FakeKnowledge
from helpers import (
    send,
    signup,
    start_part,
    thread_messages,
    week_id_of_part,
)


def research_hit(
    doc_id: int, *, score: float, level: str = "medium", title: str = ""
) -> ResearchHit:
    return ResearchHit(
        id=doc_id,
        title=title or f"Synthetic study {doc_id}",
        url=None,
        evidence_level=level,
        chunk_text=f"Synthetic excerpt {doc_id}.",
        score=score,
    )


def answered() -> AnsweredQuestion:
    return AnsweredQuestion(question_text="Synthetic question?", text="Synthetic answer.")


def system_prompt(llm: FakeChatModel, call: int = 0) -> str:
    return llm.calls[call][0].content


def test_research_below_the_threshold_is_neither_shown_to_the_model_nor_cited(
    client: TestClient, llm: FakeChatModel, knowledge: FakeKnowledge
):
    user = signup(client).json()
    part_id = start_part(client)
    knowledge.research = [
        research_hit(1, score=0.2, title="Synthetic weak match"),
        research_hit(2, score=0.5, title="Synthetic good match"),
    ]

    body = send(client, part_id, "I moved here last month.").json()

    assert knowledge.searches == [("I moved here last month.", RESEARCH_CANDIDATES, user["id"])]
    assert "Synthetic good match" in system_prompt(llm)
    assert "Synthetic weak match" not in system_prompt(llm)
    assert body["citations"] == []


def test_relevance_comes_first_so_a_clearly_more_relevant_card_is_cited_first(
    client: TestClient, llm: FakeChatModel, knowledge: FakeKnowledge
):
    signup(client)
    part_id = start_part(client)
    # 0.775 high scores 0.815 and 0.8 medium scores 0.82: the medium card wins although the high one
    # is better evidence. Both are within the relative margin, so both are sources.
    knowledge.research = [
        research_hit(1, score=0.775, level="high", title="Synthetic high-evidence study"),
        research_hit(2, score=0.8, level="medium", title="Synthetic medium-evidence study"),
    ]

    send(client, part_id, "I moved here last month.")

    prompt = system_prompt(llm)
    assert prompt.index("Synthetic medium-evidence study") < prompt.index(
        "Synthetic high-evidence study"
    )
    assert "[R1] Synthetic medium-evidence study" in prompt


def test_an_unknown_id_is_dropped_from_the_text_and_the_citations(
    client: TestClient, llm: FakeChatModel, knowledge: FakeKnowledge
):
    signup(client)
    part_id = start_part(client)
    knowledge.research = [research_hit(1, score=0.5)]
    llm.drafts = [
        {
            "text": "Short walks help [R4] and a call helps [R1].",
            "cited_ids": ["R4", "R1"],
            "gives_advice": True,
        }
    ]

    body = send(client, part_id, "I moved here last month.").json()

    assert body["text"] == "Short walks help and a call helps [R1]."
    assert [citation["id"] for citation in body["citations"]] == ["R1"]
    assert len(llm.calls) == 1  # a valid citation means no retry


def test_advice_without_a_citation_gets_one_retry_with_the_exact_feedback(
    client: TestClient, llm: FakeChatModel, knowledge: FakeKnowledge
):
    signup(client)
    part_id = start_part(client)
    # Both at the 0.5 research floor, so both are candidates and keep their order.
    knowledge.research = [research_hit(1, score=0.5), research_hit(2, score=0.5)]
    llm.drafts = [
        {"text": "Try a short walk.", "gives_advice": True},
        {
            "text": "Studies show a short walk helps [R2].",
            "cited_ids": ["R2"],
            "gives_advice": True,
        },
    ]

    body = send(client, part_id, "I moved here last month.").json()

    assert len(llm.calls) == 2
    feedback = llm.calls[1][-1]
    assert isinstance(feedback, HumanMessage)
    assert feedback.content == (
        "Your reply gives advice but cites no source. Cite at least one of R1, R2 in square "
        "brackets, or set gives_advice to false."
    )
    assert body["text"] == "Studies show a short walk helps [R2]."
    assert [citation["id"] for citation in body["citations"]] == ["R2"]


def test_a_second_failed_reply_gets_the_fallback_text_and_no_citations(
    client: TestClient, llm: FakeChatModel, knowledge: FakeKnowledge
):
    signup(client)
    part_id = start_part(client)
    knowledge.research = [research_hit(1, score=0.5)]
    llm.drafts = [
        {"text": "Try a walk.", "gives_advice": True},
        {"text": "Try a run [R9].", "cited_ids": ["R9"], "gives_advice": True},
    ]

    body = send(client, part_id, "I moved here last month.").json()

    assert len(llm.calls) == 2
    assert body == {
        "type": "reply",
        "text": FALLBACK_TEXT,
        "show_discreet_line": False,
        "minutes_left": 50,
        "week_closed": False,
        "citations": [],
        "week_end_message": None,
        "time_notice": None,
    }
    assert thread_messages(client, part_id)[-1].content == FALLBACK_TEXT


def test_knowledge_down_still_answers_with_zero_sources_and_no_advice_rule(
    client: TestClient, llm: FakeChatModel, knowledge: FakeKnowledge
):
    signup(client)
    part_id = start_part(client)
    knowledge.fail(httpx.ConnectError("knowledge-service is down"))

    response = send(client, part_id, "I moved here last month.")

    assert response.status_code == 200
    assert response.json()["text"] == llm.reply
    assert response.json()["citations"] == []
    assert NO_SOURCES_RULES in system_prompt(llm)


def test_with_no_sources_the_model_is_told_not_to_give_advice(
    client: TestClient, llm: FakeChatModel
):
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "I moved here last month.")

    assert NO_SOURCES_RULES in system_prompt(llm)


def test_small_talk_without_a_citation_is_fine(
    client: TestClient, llm: FakeChatModel, knowledge: FakeKnowledge
):
    signup(client)
    part_id = start_part(client)
    knowledge.research = [research_hit(1, score=0.5)]
    llm.drafts = [{"text": "You're welcome. How are you feeling now?"}]

    body = send(client, part_id, "thanks").json()

    assert body["text"] == "You're welcome. How are you feeling now?"
    assert body["citations"] == []
    assert len(llm.calls) == 1


def test_a_questionnaire_answer_is_background_and_never_a_source(
    client: TestClient, engine: Engine, llm: FakeChatModel, knowledge: FakeKnowledge
):
    signup(client)
    part_id = start_part(client)
    knowledge.answered = [answered()]
    llm.drafts = [
        {
            "text": "Early research suggests a hello helps [Q1].",
            "cited_ids": ["Q1"],
            "gives_advice": True,
        },
        {"text": "How did that feel?"},
    ]

    body = send(client, part_id, "I moved here last month.").json()

    prompt = system_prompt(llm)
    background = (
        "<background>\nQuestion: Synthetic question?\nAnswer: Synthetic answer.\n</background>"
    )
    assert BACKGROUND_RULES in prompt
    assert background in prompt
    assert "[Q1]" not in prompt  # the answer has no id the model could cite
    assert NO_SOURCES_RULES in prompt  # background alone gives no source and no advice
    assert knowledge.answer_requests  # the answers were read for the prompt
    assert body == {
        "type": "reply",
        "text": "How did that feel?",
        "show_discreet_line": False,
        "minutes_left": 50,
        "week_closed": False,
        "citations": [],
        "week_end_message": None,
        "time_notice": None,
    }
    assert saved_citations(engine, part_id) == []


def test_the_research_behind_a_users_answer_is_cited_as_research(
    client: TestClient, engine: Engine, llm: FakeChatModel, knowledge: FakeKnowledge
):
    user = signup(client).json()
    part_id = start_part(client)
    # knowledge-service adds the research behind the user's findings to the search results.
    knowledge.research = [research_hit(40, score=0.5, title="Synthetic study for an answer")]
    llm.drafts = [
        {
            "text": "Early research suggests a hello helps [R1].",
            "cited_ids": ["R1"],
            "gives_advice": True,
        }
    ]

    body = send(client, part_id, "I moved here last month.").json()

    assert knowledge.searches == [("I moved here last month.", RESEARCH_CANDIDATES, user["id"])]
    assert body["citations"] == [
        {
            "id": "R1",
            "kind": "research",
            "title": "Synthetic study for an answer",
            "url": None,
            "evidence_level": "medium",
            "excerpt": "Synthetic excerpt 40.",
        }
    ]
    assert saved_citations(engine, part_id) == [("research", 40)]


def test_cited_sources_are_saved_returned_and_shown_in_the_week_history(
    client: TestClient, engine: Engine, llm: FakeChatModel, knowledge: FakeKnowledge
):
    signup(client)
    part_id = start_part(client)
    knowledge.research = [research_hit(4, score=0.5, title="Synthetic study four")]
    llm.drafts = [
        {
            "text": "Early research suggests a short walk helps [R1].",
            "cited_ids": ["R1"],
            "gives_advice": True,
        }
    ]

    body = send(client, part_id, "I moved here last month.").json()

    assert body["citations"] == [
        {
            "id": "R1",
            "kind": "research",
            "title": "Synthetic study four",
            "url": None,
            "evidence_level": "medium",
            "excerpt": "Synthetic excerpt 4.",
        }
    ]
    assert saved_citations(engine, part_id) == [("research", 4)]
    week_id = week_id_of_part(client, part_id)
    messages = client.get(f"/history/weeks/{week_id}").json()["messages"]
    assert messages[0]["citations"] == []
    assert messages[1]["citations"] == body["citations"]


def test_deleting_a_week_conversation_deletes_its_citation_rows(
    client: TestClient, engine: Engine, llm: FakeChatModel, knowledge: FakeKnowledge
):
    signup(client)
    part_id = start_part(client)
    knowledge.research = [research_hit(4, score=0.5)]
    llm.drafts = [
        {
            "text": "Early research suggests a walk helps [R1].",
            "cited_ids": ["R1"],
            "gives_advice": True,
        }
    ]
    send(client, part_id, "I moved here last month.")
    assert saved_citations(engine, part_id) == [("research", 4)]
    week_id = week_id_of_part(client, part_id)

    assert client.delete(f"/history/weeks/{week_id}").status_code == 204

    assert saved_citations(engine, part_id) == []


def test_a_stop_never_searches_the_knowledge_service(
    client: TestClient, knowledge: FakeKnowledge, classifier: FakeClassifier
):
    signup(client)
    part_id = start_part(client)
    classifier.answer(Level.CURRENT)

    body = send(client, part_id, "I feel like I want to disappear.").json()

    assert body["type"] == "stop"
    assert knowledge.searches == []
    assert knowledge.answer_requests == []


def saved_citations(engine: Engine, part_id: str) -> list[tuple[str, int | None]]:
    with Session(engine) as session:
        rows = session.execute(
            select(Citation.kind, Citation.research_doc_id).where(
                Citation.part_id == uuid.UUID(part_id)
            )
        ).all()
    return [tuple(row) for row in rows]
