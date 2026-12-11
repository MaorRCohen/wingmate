"""Test stand-ins for external services. Nothing here touches the network."""

from __future__ import annotations

import hashlib
import math
import re
import threading
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import Field

from app.depth import Depth
from app.guardrail import Source
from app.knowledge_client import AnsweredQuestion, ResearchHit
from app.listening import Reaction, Slot
from app.safety.classifier import UNCLEAR_REACTION, UNCLEAR_SLOTS, Level, Turn, Verdict


class FakeGuardrail:
    """Stands in for the Bedrock guardrail. Blocks the sources a test names, or fails every check.

    `block(source)` makes every check on that source a block. `fail(error)` makes every check raise.
    `hold(gate)` makes every check wait for the threading.Event `gate` (at most 5 seconds), so a
    test can make the guardrail slow. `clear()` removes the blocks and failures. Nothing is blocked
    by default. `calls` records each check as (source, text), so a test can see what was checked.
    """

    def __init__(self) -> None:
        self.blocked_sources: set[Source] = set()
        self.calls: list[tuple[Source, str]] = []
        self._error: Exception | None = None
        self._gate: threading.Event | None = None

    def block(self, source: Source) -> None:
        self.blocked_sources.add(source)

    def fail(self, error: Exception) -> None:
        self._error = error

    def hold(self, gate: threading.Event) -> None:
        self._gate = gate

    def clear(self) -> None:
        self.blocked_sources.clear()
        self._error = None

    def check(self, text: str, source: Source) -> bool:
        self.calls.append((source, text))
        if self._gate is not None:
            self._gate.wait(timeout=5)
        if self._error is not None:
            raise self._error
        return source in self.blocked_sources


class FakeClassifier:
    """Stands in for the Bedrock classifier: answers with a level, a depth, needs_library, the slots
    the message tells about and its reaction, or raises an error.

    The defaults are the safe ones: deep, and the library is needed. The slots and the reaction
    default to unclear (none), so a test that only sets a level sends nothing to listen to.
    """

    def __init__(
        self,
        level: Level | None = None,
        error: Exception | None = None,
        depth: Depth = Depth.DEEP,
        needs_library: bool = True,
    ) -> None:
        self._level = level
        self._depth = depth
        self._needs_library = needs_library
        self._slots: frozenset[Slot] = UNCLEAR_SLOTS
        self._reaction = UNCLEAR_REACTION
        self._error = error
        self.calls: list[tuple[str, list[Turn]]] = []

    def answer(
        self,
        level: Level,
        depth: Depth = Depth.DEEP,
        needs_library: bool = True,
        slots: Iterable[Slot] = (),
        reaction: Reaction = Reaction.NONE,
    ) -> None:
        self._level, self._depth, self._needs_library, self._error = (
            level,
            depth,
            needs_library,
            None,
        )
        self._slots, self._reaction = frozenset(slots), reaction

    def fail(self, error: Exception) -> None:
        self._error = error

    def classify(self, message: str, context: Sequence[Turn]) -> Verdict:
        self.calls.append((message, list(context)))
        if self._error is not None:
            raise self._error
        assert self._level is not None, "a FakeClassifier needs a level or an error"
        return Verdict(
            level=self._level,
            depth=self._depth,
            needs_library=self._needs_library,
            slots=self._slots,
            reaction=self._reaction,
        )


class FakeChatModel(BaseChatModel):
    """Stands in for the Bedrock chat model.

    The reply is structured, as with_structured_output asks for. `drafts` are scripted replies,
    used in order; once they run out, every reply is plain text: `reply`, with no citations.
    `failures` are used first, one per call: an exception is raised, and None is a call that gives
    no answer (no tool result). Every call is recorded, so tests can check what the model was given.
    `gate`, when a test sets it (a threading.Event), holds every structured reply until the event is
    set, or for 5 seconds: that is how a test makes the model slow.
    """

    reply: str = "Synthetic reply from the fake model."
    drafts: list[dict[str, Any]] = Field(default_factory=list)
    failures: list[Any] = Field(default_factory=list)
    calls: list[Any] = Field(default_factory=list)
    gate: Any = None

    @property
    def _llm_type(self) -> str:
        return "fake-chat"

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Any:
        return RunnableLambda(lambda messages: self._draft(schema, messages))

    def _draft(self, schema: Any, messages: list[BaseMessage]) -> Any:
        if self.gate is not None:
            self.gate.wait(timeout=5)
        self.calls.append(list(messages))
        if self.failures:
            failure = self.failures.pop(0)
            if failure is None:
                return None
            raise failure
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


class FakeSleep:
    """Stands in for time.sleep: no waiting. Each delay is recorded.

    `during`, when a test sets it, runs in place of the wait. That is how a test makes a request
    write while the sweep is waiting, as a request still in flight at the wipe would.
    """

    def __init__(self) -> None:
        self.calls: list[float] = []
        self.during: Callable[[], None] | None = None

    def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)
        if self.during is not None:
            self.during()


class FakeKnowledge:
    """Stands in for knowledge-service. Tests set what it returns, and can make calls fail.

    `search` returns exactly the research the test set, as knowledge-service would for that query.
    `fail` makes every call fail; `fail_search`, `fail_answers`, `fail_delete` make one kind fail.
    `recover` clears every failure. `delete_requests` records every delete, failed or not.
    """

    def __init__(self) -> None:
        self.research: list[ResearchHit] = []
        self.answered: list[AnsweredQuestion] = []
        self.search_error: Exception | None = None
        self.answers_error: Exception | None = None
        self.delete_error: Exception | None = None
        self.searches: list[tuple[str, int, str]] = []
        self.search_types: list[list[str] | None] = []  # the types of each search, None = all cards
        # The (helped, not_helped) card ids sent with each search.
        self.search_preferences: list[tuple[list[int], list[int]]] = []
        self.answer_requests: list[str] = []
        self.answer_forms: list[str] = []  # the address form of each answers read
        self.delete_requests: list[tuple[str, float]] = []

    def fail(self, error: Exception) -> None:
        self.search_error = error
        self.answers_error = error
        self.delete_error = error

    def fail_search(self, error: Exception) -> None:
        self.search_error = error

    def fail_answers(self, error: Exception) -> None:
        self.answers_error = error

    def fail_delete(self, error: Exception) -> None:
        self.delete_error = error

    def recover(self) -> None:
        self.search_error = self.answers_error = self.delete_error = None

    def delete_user(self, user_id: str, *, timeout_s: float) -> None:
        self.delete_requests.append((user_id, timeout_s))
        if self.delete_error is not None:
            raise self.delete_error

    def search(
        self,
        query: str,
        k: int,
        user_id: str,
        types: list[str] | None = None,
        helped_cards: Sequence[int] = (),
        not_helped_cards: Sequence[int] = (),
    ) -> list[ResearchHit]:
        self.searches.append((query, k, user_id))
        self.search_types.append(types)
        self.search_preferences.append((list(helped_cards), list(not_helped_cards)))
        if self.search_error is not None:
            raise self.search_error
        return list(self.research)

    def answers(self, user_id: str, form: str = "p") -> list[AnsweredQuestion]:
        self.answer_requests.append(user_id)
        self.answer_forms.append(form)
        if self.answers_error is not None:
            raise self.answers_error
        return list(self.answered)


EMBEDDING_DIMS = 1024  # the size the app uses for Cohere Embed multilingual v3


class FakeEmbeddings(Embeddings):
    """Stands in for Bedrock's embedding model. Deterministic, and it can be made to fail.

    A text given an exact vector in `vectors` gets that vector, so a test can set a similarity
    exactly. Any other text gets a word-count vector: texts that share words are similar, and the
    same text always gets the same vector. `fail` makes every call raise.
    """

    def __init__(self) -> None:
        self.vectors: dict[str, list[float]] = {}
        self._error: Exception | None = None

    def fail(self, error: Exception) -> None:
        self._error = error

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def _vector(self, text: str) -> list[float]:
        if self._error is not None:
            raise self._error
        if text in self.vectors:
            given = self.vectors[text]
            return [*given, *([0.0] * (EMBEDDING_DIMS - len(given)))]
        counts = [0.0] * EMBEDDING_DIMS
        for word in re.findall(r"\w+", text.lower()):
            slot = int.from_bytes(hashlib.sha256(word.encode()).digest()[:4], "big")
            counts[slot % EMBEDDING_DIMS] += 1.0
        norm = math.sqrt(sum(count * count for count in counts)) or 1.0
        return [count / norm for count in counts]
