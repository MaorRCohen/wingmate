"""Test stand-ins for external services. Nothing here touches the network."""

from __future__ import annotations

from collections.abc import Sequence

from app.safety.classifier import Level, Turn


class FakeClassifier:
    """Stands in for the Bedrock classifier: answers with a fixed level, or raises a fixed error."""

    def __init__(self, level: Level | None = None, error: Exception | None = None) -> None:
        self._level = level
        self._error = error
        self.calls: list[tuple[str, list[Turn]]] = []

    def classify(self, message: str, context: Sequence[Turn]) -> Level:
        self.calls.append((message, list(context)))
        if self._error is not None:
            raise self._error
        assert self._level is not None, "a FakeClassifier needs a level or an error"
        return self._level
