"""Each memory records the embedding model that made its vector. Only the current model's memories
are searched or count as a replacement twin. Real LangGraph store, fake embeddings, synthetic data.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.engine import Engine

from app.agent.memory_store import postgres_memory_store
from app.memories import NAMESPACE, MemoryService, NewFact
from app.settings import Settings
from fakes import FakeEmbeddings
from helpers import FakeClock

NOW = datetime(2026, 12, 6, 9, 0, tzinfo=UTC)
CURRENT = "cohere.embed-multilingual-v3"
OLD = "amazon.titan-embed-text-v2:0"


def put_memory(store, user_id: uuid.UUID, key: str, text: str, embed_model: str | None) -> None:
    value = {
        "kind": "fact",
        "text": text,
        "source": "from a conversation",
        "created_at": NOW.isoformat(),
        "updated_at": NOW.isoformat(),
    }
    if embed_model is not None:
        value["embed_model"] = embed_model
    store.put((NAMESPACE, str(user_id)), key, value)


def test_search_finds_only_memories_embedded_by_the_current_model(
    db, engine: Engine, embeddings: FakeEmbeddings
):
    user = uuid.uuid4()
    settings = Settings(embed_model_id=CURRENT)
    with postgres_memory_store(engine, embeddings, CURRENT) as store:
        put_memory(store, user, "current", "Noa likes tea", CURRENT)
        put_memory(store, user, "old", "Noa likes tea too", OLD)
        put_memory(store, user, "unmarked", "Noa likes tea as well", None)

        found = MemoryService(store, FakeClock(NOW), settings).search(user, "Noa likes tea", 10)

    assert [memory.key for memory in found] == ["current"]


def test_a_new_fact_is_marked_with_the_current_model(
    db, engine: Engine, embeddings: FakeEmbeddings
):
    user = uuid.uuid4()
    settings = Settings(embed_model_id=CURRENT)
    with postgres_memory_store(engine, embeddings, CURRENT) as store:
        MemoryService(store, FakeClock(NOW), settings).write_facts(
            user, [NewFact(kind="fact", text="Noa is new in town")]
        )

        (item,) = store.search((NAMESPACE, str(user)), limit=10)

    assert item.value["embed_model"] == CURRENT


def test_an_old_model_memory_is_not_replaced_by_a_fact_it_nearly_repeats(
    db, engine: Engine, embeddings: FakeEmbeddings
):
    user = uuid.uuid4()
    settings = Settings(embed_model_id=CURRENT, memory_replace_similarity=0.5)
    embeddings.vectors["Noa is new in town"] = [1.0]
    with postgres_memory_store(engine, embeddings, CURRENT) as store:
        put_memory(store, user, "old", "Noa is new in town", OLD)

        MemoryService(store, FakeClock(NOW), settings).write_facts(
            user, [NewFact(kind="fact", text="Noa is new in town")]
        )

        keys = sorted(item.key for item in store.search((NAMESPACE, str(user)), limit=10))

    assert len(keys) == 2  # the old one is kept as it is, and the new fact is added beside it
    assert "old" in keys
