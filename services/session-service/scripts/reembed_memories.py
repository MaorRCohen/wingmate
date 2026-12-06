"""Writes every memory again with the current embedding model, inside the session-service container.

    docker compose exec -T session-service python - < scripts/reembed_memories.py

A memory that was embedded by another model is put back with the same value and the current model
marker. The store embeds its text again then. Memories already on the current model are skipped, so
a re-run does nothing. Only counts are printed, never memory text.

Until this has run, memories from the old model are not searched (app/memories.py): a run that has
not happened means fewer memories recalled, never a wrong one. Run it after the deploy that brings
the new model, and after a pg_dump of the database.
"""

from __future__ import annotations

import os
import sys

from app.agent.llm import build_embeddings
from app.agent.memory_store import postgres_memory_store
from app.db import make_engine
from app.memories import NAMESPACE, PAGE_SIZE
from app.settings import Settings

SECRET_HINTS = ("PASSWORD", "SECRET", "TOKEN", "KEY", "URL")


def scrub(text: str) -> str:
    """Hides the values of secret-looking environment variables in an error message."""
    for name, value in os.environ.items():
        if value and len(value) >= 6 and any(hint in name.upper() for hint in SECRET_HINTS):
            text = text.replace(value, "***")
    return text


def every_item(store, namespace) -> list:
    items: list = []
    offset = 0
    while True:
        page = store.search(namespace, limit=PAGE_SIZE, offset=offset)
        items += page
        if len(page) < PAGE_SIZE:
            return items
        offset += PAGE_SIZE


def main() -> int:
    settings = Settings()
    model = settings.embed_model_id
    engine = make_engine(settings.database_url)
    try:
        with postgres_memory_store(engine, build_embeddings(settings), model) as store:
            namespaces = store.list_namespaces(prefix=(NAMESPACE,), limit=100_000)
            total = redone = 0
            for namespace in namespaces:
                for item in every_item(store, namespace):
                    total += 1
                    if item.value.get("embed_model") != model:
                        store.put(namespace, item.key, {**item.value, "embed_model": model})
                        redone += 1
            left = sum(
                item.value.get("embed_model") != model
                for namespace in namespaces
                for item in every_item(store, namespace)
            )
        print(f"memories: {total}; written again: {redone}; on another model now: {left}")
        return 0 if left == 0 else 1
    except Exception as exc:  # the message is scrubbed; the traceback is not printed
        print(scrub(f"failed: {type(exc).__name__}: {exc}"), file=sys.stderr)
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
