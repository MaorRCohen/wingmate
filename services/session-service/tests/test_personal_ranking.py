"""The personal ranking in session-service: the user's card preferences reach the research search,
and their pref_bonus only orders the cards the floor, margin and cap already chose. Synthetic
data only (persona "Noa").
"""

from typing import Any
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.agent.retrieval import RESEARCH_SOURCES, research_sources
from app.insight_client import InsightUnavailable
from app.knowledge_client import ResearchHit
from fakes import FakeChatModel, FakeKnowledge
from helpers import send, signup, start_part

BONUS = {"high": 0.04, "medium": 0.02, "low": 0.0}


def hit(card_id: int, score: float, *, level: str = "medium", pref: float = 0.0) -> ResearchHit:
    return ResearchHit(
        id=card_id * 10,
        card_id=card_id,
        title=f"Synthetic card {card_id}",
        url=None,
        evidence_level=level,
        chunk_text=f"Synthetic excerpt {card_id}.",
        score=score,
        pref_bonus=pref,
    )


def chosen_ids(sources) -> list[int]:
    return [source.card_id for source in sources]


def ranking(hits: list[ResearchHit]) -> list[int]:
    return chosen_ids(research_sources(hits, min_relevance=0.5, bonus=BONUS, margin=0.05))


def test_without_preferences_the_order_is_unchanged():
    hits = [hit(1, 0.80), hit(2, 0.82), hit(3, 0.81)]

    assert ranking(hits) == [2, 3, 1]


def test_a_helped_card_in_the_chosen_set_moves_up():
    hits = [hit(1, 0.80), hit(2, 0.82), hit(3, 0.81, pref=0.04)]

    assert ranking(hits) == [3, 2, 1]  # 0.81 + 0.04 is the best ordered score


def test_a_not_helped_card_in_the_chosen_set_moves_down_but_stays():
    hits = [hit(1, 0.80), hit(2, 0.82, pref=-0.04), hit(3, 0.81)]

    chosen = ranking(hits)

    assert chosen == [3, 1, 2]
    assert sorted(chosen) == [1, 2, 3]  # nothing removed


def test_a_preference_never_adds_a_card_the_cap_left_out():
    # Four cards are close to the best; the cap keeps the best three by similarity. A preference
    # on the fourth must not bring it in.
    hits = [hit(1, 0.90), hit(2, 0.89), hit(3, 0.88), hit(4, 0.87, pref=0.04)]

    chosen = ranking(hits)

    assert len(chosen) == RESEARCH_SOURCES
    assert 4 not in chosen


def test_a_preference_never_adds_a_card_below_the_floor():
    hits = [hit(1, 0.80), hit(2, 0.40, pref=0.04)]  # 0.40 is under the 0.5 floor

    assert ranking(hits) == [1]


def test_a_preference_never_adds_a_card_outside_the_margin():
    # The best is 0.90 with margin 0.05, so 0.80 (+0.04 = 0.84) is still outside the chosen set.
    hits = [hit(1, 0.90), hit(2, 0.80, pref=0.04)]

    assert ranking(hits) == [1]


def test_the_chat_sends_the_users_preferences_with_the_first_search(
    client: TestClient, insight: Mock, knowledge: FakeKnowledge
):
    insight.card_prefs.return_value = {"helped": [7], "not_helped": [9]}
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "Synthetic first message.")

    assert knowledge.search_preferences[-1] == ([7], [9])


def test_later_messages_of_the_part_keep_the_same_preferences_without_asking_again(
    client: TestClient, insight: Mock, knowledge: FakeKnowledge
):
    insight.card_prefs.return_value = {"helped": [7], "not_helped": []}
    signup(client)
    part_id = start_part(client)
    send(client, part_id, "Synthetic first message.")

    send(client, part_id, "Synthetic second message.")

    assert insight.card_prefs.call_count == 1
    assert knowledge.search_preferences[-1] == ([7], [])


def test_insight_down_means_no_preferences_and_the_chat_answers(
    client: TestClient, insight: Mock, knowledge: FakeKnowledge, llm: FakeChatModel
):
    insight.card_prefs.side_effect = InsightUnavailable("synthetic outage")
    signup(client)
    part_id = start_part(client)

    response = send(client, part_id, "Synthetic first message.")

    assert response.status_code == 200
    assert response.json()["text"] == llm.reply
    assert knowledge.search_preferences[-1] == ([], [])


def test_a_broken_preferences_answer_means_none(
    client: TestClient, insight: Mock, knowledge: FakeKnowledge
):
    insight.card_prefs.return_value = {"helped": "seven", "not_helped": [True, 4]}
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "Synthetic first message.")

    assert knowledge.search_preferences[-1] == ([], [4])


def test_the_helped_card_is_listed_first_in_the_prompt(
    client: TestClient, insight: Mock, knowledge: FakeKnowledge, llm: FakeChatModel
):
    insight.card_prefs.return_value = {"helped": [2], "not_helped": []}
    knowledge.research = [
        hit(1, 0.80),
        hit(2, 0.80, pref=0.04),  # the search ordered it by the bonus; session keeps that order
    ]
    signup(client)
    part_id = start_part(client)

    send(client, part_id, "Synthetic first message.")

    prompt: Any = llm.calls[0][0].content
    assert prompt.index("Synthetic card 2") < prompt.index("Synthetic card 1")
