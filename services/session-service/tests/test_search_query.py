"""The search query: the last three user messages, oldest first, capped in length.

Synthetic data only.
"""

from langchain_core.messages import AIMessage, HumanMessage

from app.agent.graph import SEARCH_QUERY_MAX_CHARS, search_query


def test_the_query_is_the_last_three_user_messages_oldest_first():
    messages = [
        HumanMessage("one"),
        AIMessage("reply"),
        HumanMessage("two"),
        AIMessage("reply"),
        HumanMessage("three"),
        AIMessage("reply"),
        HumanMessage("four"),
    ]

    assert search_query(messages) == "two\nthree\nfour"


def test_fewer_user_messages_than_three_use_what_there_is():
    assert search_query([HumanMessage("only one")]) == "only one"


def test_assistant_messages_are_never_part_of_the_query():
    messages = [AIMessage("the assistant speaks"), HumanMessage("Noa is new in town")]

    assert search_query(messages) == "Noa is new in town"


def test_a_message_given_as_content_blocks_is_read_as_text():
    messages = [HumanMessage(content=[{"type": "text", "text": "in blocks"}])]

    assert search_query(messages) == "in blocks"


def test_a_long_query_keeps_the_newest_text_within_the_limit():
    messages = [HumanMessage("old"), HumanMessage("b" * 600), HumanMessage("c" * 600)]

    query = search_query(messages)

    assert len(query) == SEARCH_QUERY_MAX_CHARS
    assert query.endswith("c" * 600)
