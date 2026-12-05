"""The memory store: LangGraph's PostgresStore with a semantic index, in the session schema.

Each user's memories live under one namespace, ("memories", user id). Only the text is embedded.
The vector size comes from the embedding model, so a model change needs a new schema.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from langchain_core.embeddings import Embeddings
from langgraph.store.postgres import PostgresStore
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy.engine import Engine

from app.agent.checkpoint import libpq_url
from app.db import SCHEMA

# Vector sizes by embedding model. Titan Text Embeddings V2 is the default.
EMBEDDING_DIMS: dict[str, int] = {"amazon.titan-embed-text-v2:0": 1024}

# The pgvector type lives in public, so public stays on the path next to the session schema.
SEARCH_PATH = f"{SCHEMA},public"


def embedding_dims(model_id: str) -> int:
    try:
        return EMBEDDING_DIMS[model_id]
    except KeyError as exc:
        raise ValueError(f"no vector size known for embedding model {model_id}") from exc


@contextmanager
def postgres_memory_store(
    engine: Engine, embeddings: Embeddings, model_id: str
) -> Iterator[PostgresStore]:
    """Opens a small pool, creates the store tables if needed, and closes the pool on exit."""
    pool = ConnectionPool(
        libpq_url(engine),
        min_size=1,
        max_size=5,
        open=False,
        kwargs={
            "autocommit": True,  # the store expects autocommit connections
            "prepare_threshold": 0,
            "row_factory": dict_row,
            "options": f"-c search_path={SEARCH_PATH}",
        },
    )
    pool.open(wait=True)
    try:
        store = PostgresStore(
            pool,
            index={
                "dims": embedding_dims(model_id),
                "embed": embeddings,
                "fields": ["text"],
            },
        )
        store.setup()
        yield store
    finally:
        pool.close()
