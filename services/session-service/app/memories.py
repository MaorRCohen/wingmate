"""What the assistant remembers about a user: one store namespace per user, found by similarity.

insight-service writes facts through the internal API (write_facts). The user reads, edits and
deletes their own memories. The chat searches them. Every call works inside one user's namespace,
so another user's key is simply not found.

A new fact replaces the memory of the same kind it nearly repeats (similarity at or above the
setting), keeping the key. Otherwise it is added. Store and embedding failures raise
MemoryUnavailable: the chat treats that as "no memories", and the APIs answer 503.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from langgraph.store.base import BaseStore

from app.clock import Clock
from app.settings import Settings

logger = logging.getLogger(__name__)

MemoryKind = Literal["fact", "goal", "preference", "feeling"]
SOURCE_CONVERSATION = "from a conversation"
SOURCE_EDITED = "edited by you"
MEMORY_TEXT_MAX = 500
NAMESPACE = "memories"
PAGE_SIZE = 100


class MemoryUnavailable(Exception):
    """The memory store or the embedding model failed. Callers decide what that means."""


@dataclass(frozen=True)
class NewFact:
    kind: MemoryKind
    text: str


@dataclass(frozen=True)
class Memory:
    key: str
    kind: str
    text: str
    source: str
    created_at: datetime
    updated_at: datetime
    score: float = 0.0  # similarity to the query: set by search, 0.0 otherwise


@contextmanager
def _unavailable() -> Iterator[None]:
    try:
        yield
    except Exception as exc:  # any store or embedding failure: the caller decides what it means
        logger.warning("memory store failed (%s)", type(exc).__name__)
        raise MemoryUnavailable(type(exc).__name__) from exc


def _namespace(user_id: uuid.UUID | str) -> tuple[str, str]:
    return (NAMESPACE, str(user_id))


def _to_memory(key: str, value: dict, score: float = 0.0) -> Memory:
    return Memory(
        key=key,
        kind=value["kind"],
        text=value["text"],
        source=value["source"],
        created_at=datetime.fromisoformat(value["created_at"]),
        updated_at=datetime.fromisoformat(value["updated_at"]),
        score=score,
    )


class MemoryService:
    def __init__(self, store: BaseStore, clock: Clock, settings: Settings) -> None:
        self._store = store
        self._clock = clock
        self._settings = settings

    def write_facts(self, user_id: uuid.UUID, facts: Sequence[NewFact]) -> None:
        """Adds each fact, or replaces the same-kind memory it nearly repeats, in order."""
        namespace = _namespace(user_id)
        for fact in facts:
            now = self._clock()
            with _unavailable():
                twin = self._closest_same_kind(namespace, fact)
                if twin is not None and twin.score >= self._settings.memory_replace_similarity:
                    key, created_at = twin.key, twin.created_at
                else:
                    key, created_at = uuid.uuid4().hex, now
                self._store.put(
                    namespace,
                    key,
                    {
                        "kind": fact.kind,
                        "text": fact.text,
                        "source": SOURCE_CONVERSATION,
                        "created_at": created_at.isoformat(),
                        "updated_at": now.isoformat(),
                    },
                )

    def search(self, user_id: uuid.UUID, query: str, limit: int) -> list[Memory]:
        """The user's memories nearest to the query, most similar first."""
        with _unavailable():
            items = self._store.search(_namespace(user_id), query=query, limit=limit)
        return [_to_memory(item.key, item.value, score=item.score or 0.0) for item in items]

    def list_for(self, user_id: uuid.UUID) -> list[Memory]:
        """Every memory of the user, newest first (by when its text was last written)."""
        namespace = _namespace(user_id)
        found: list[Memory] = []
        offset = 0
        while True:
            with _unavailable():
                page = self._store.search(namespace, limit=PAGE_SIZE, offset=offset)
            found += [_to_memory(item.key, item.value) for item in page]
            if len(page) < PAGE_SIZE:
                break
            offset += PAGE_SIZE
        return sorted(found, key=lambda memory: memory.updated_at, reverse=True)

    def edit(self, user_id: uuid.UUID, key: str, text: str) -> Memory | None:
        """Replaces the text. The store embeds the new text again. None: no such memory."""
        namespace = _namespace(user_id)
        with _unavailable():
            item = self._store.get(namespace, key)
            if item is None:
                return None
            value = {
                **item.value,
                "text": text,
                "source": SOURCE_EDITED,
                "updated_at": self._clock().isoformat(),
            }
            self._store.put(namespace, key, value)
        return _to_memory(key, value)

    def delete(self, user_id: uuid.UUID, key: str) -> bool:
        """True when the memory existed and is now gone."""
        namespace = _namespace(user_id)
        with _unavailable():
            if self._store.get(namespace, key) is None:
                return False
            self._store.delete(namespace, key)
        return True

    def delete_all(self, user_id: uuid.UUID) -> None:
        """Removes every memory of the user: the whole namespace, for account delete."""
        namespace = _namespace(user_id)
        keys = [memory.key for memory in self.list_for(user_id)]
        with _unavailable():
            for key in keys:
                self._store.delete(namespace, key)

    def _closest_same_kind(self, namespace: tuple[str, str], fact: NewFact) -> Memory | None:
        found = self._store.search(namespace, query=fact.text, filter={"kind": fact.kind}, limit=1)
        if not found:
            return None
        item = found[0]
        return _to_memory(item.key, item.value, score=item.score or 0.0)
