"""Test stand-ins for external services. Nothing here touches the network."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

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
    """Stands in for the Bedrock chat model. Records every call and always answers `reply`."""

    reply: str = "Synthetic reply from the fake model."
    calls: list[Any] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "fake-chat"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls.append(list(messages))
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self.reply))])
