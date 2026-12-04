"""Test stand-ins for external services. Nothing here touches the network."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import Field

from app.knowledge_client import AnsweredQuestion, ResearchHit
from app.safety.classifier import Level, Turn


class FakeClassifier:
    """Stands in for the Bedrock classifier: answers with a level, or raises an error."""

    def __init__(self, level: Level | None = None, error: Exception | None = None) -> None:
        self._level = level
        self._error = error
        self.calls: list[tuple[str, list[Turn]]] = []

    def answer(self, level: Level) -> None:
        self._level, self._error = level, None

    def fail(self, error: Exception) -> None:
        self._error = error

    def classify(self, message: str, context: Sequence[Turn]) -> Level:
        self.calls.append((message, list(context)))
        if self._error is not None:
            raise self._error
        assert self._level is not None, "a FakeClassifier needs a level or an error"
        return self._level


class FakeChatModel(BaseChatModel):
    """Stands in for the Bedrock chat model.

    The reply is structured, as with_structured_output asks for. `drafts` are scripted replies,
    used in order; once they run out, every reply is plain text: `reply`, with no citations.
    Every call is recorded, so tests can check what the model was given.
    """

    reply: str = "Synthetic reply from the fake model."
    drafts: list[dict[str, Any]] = Field(default_factory=list)
    calls: list[Any] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "fake-chat"

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Any:
        return RunnableLambda(lambda messages: self._draft(schema, messages))

    def _draft(self, schema: Any, messages: list[BaseMessage]) -> Any:
        self.calls.append(list(messages))
        data = self.drafts.pop(0) if self.drafts else {"text": self.reply}
        return schema.model_validate({"cited_ids": [], "gives_advice": False, **data})

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls.append(list(messages))
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self.reply))])


class FakeKnowledge:
    """Stands in for knowledge-service. Tests set what it returns, and can make calls fail.

    `search` returns exactly the research the test set, as knowledge-service would for that query.
    `fail` makes every call fail; `fail_search` and `fail_answers` make one kind fail.
    """

    def __init__(self) -> None:
        self.research: list[ResearchHit] = []
        self.answered: list[AnsweredQuestion] = []
        self.search_error: Exception | None = None
        self.answers_error: Exception | None = None
        self.searches: list[tuple[str, int, str]] = []
        self.answer_requests: list[str] = []

    def fail(self, error: Exception) -> None:
        self.search_error = error
        self.answers_error = error

    def fail_search(self, error: Exception) -> None:
        self.search_error = error

    def fail_answers(self, error: Exception) -> None:
        self.answers_error = error

    def search(self, query: str, k: int, user_id: str) -> list[ResearchHit]:
        self.searches.append((query, k, user_id))
        if self.search_error is not None:
            raise self.search_error
        return list(self.research)

    def answers(self, user_id: str) -> list[AnsweredQuestion]:
        self.answer_requests.append(user_id)
        if self.answers_error is not None:
            raise self.answers_error
        return list(self.answered)
