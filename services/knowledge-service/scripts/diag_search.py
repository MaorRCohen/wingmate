"""Diagnoses research search inside a running knowledge-service container (real DB, real Bedrock).

Read-only. Prints counts, card ids, titles and similarity scores. It never prints secrets,
connection strings or card text. The script is not in the image; feed it to the container on stdin:

    docker compose exec -T knowledge-service python - < scripts/diag_search.py

The threshold and the candidate count are the values session-service uses (min_relevance and
RESEARCH_CANDIDATES in services/session-service/app).
"""

from __future__ import annotations

import os
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import ResearchDoc, database_url_from_env, make_engine
from app.embeddings import BedrockEmbeddingClient
from app.service import KnowledgeService

THRESHOLD = 0.5  # session-service research_min_relevance, on raw cosine similarity
CANDIDATES = 6  # session-service RESEARCH_CANDIDATES
TOP = 5
QUERIES = (
    "עברתי לבאר שבע ללימודים ואני לא מכירה אף אחד, יש לך רעיון מה לעשות?",
    "אני מרגישה לבד מאז המלחמה",
    "קשה לי לסמוך על אנשים",
)
SECRET_HINTS = ("PASSWORD", "SECRET", "TOKEN", "KEY", "URL")


def scrub(text: str) -> str:
    """Hides the values of secret-looking environment variables in an error message."""
    for name, value in os.environ.items():
        if value and len(value) >= 6 and any(hint in name.upper() for hint in SECRET_HINTS):
            text = text.replace(value, "***")
    return text


class OncePerText:
    """Embeds each query text once: one query costs one Bedrock call, however many searches run."""

    def __init__(self, inner) -> None:
        self._inner = inner
        self.model_id = inner.model_id
        self._cache: dict[str, list[float]] = {}

    def embed_documents(self, texts):
        return self._inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        if text not in self._cache:
            self._cache[text] = self._inner.embed_query(text)
        return self._cache[text]


def diagnose(session: Session, embedder: OncePerText) -> None:
    total = session.scalar(select(func.count()).select_from(ResearchDoc))
    embedded = session.scalar(select(func.count(ResearchDoc.embedding)).select_from(ResearchDoc))
    print(f"cards: {total} total, {embedded} with an embedding")
    service = KnowledgeService(session, embedder)

    for query in QUERIES:
        print(f"\nquery: {query}")
        distance = ResearchDoc.embedding.cosine_distance(embedder.embed_query(query))
        rows = session.execute(
            select(ResearchDoc.card_id, ResearchDoc.title, distance.label("distance"))
            .order_by(distance)
            .limit(TOP)
        ).all()
        print(f"  top {TOP} by raw similarity (no threshold, no types filter):")
        for card_id, title, dist in rows:
            print(f"    card {card_id}  {1.0 - float(dist):.3f}  {title}")

        for label, types in (("types=understanding", ["understanding"]), ("no types filter", None)):
            top = service.search(query, CANDIDATES, types=types)
            everything = service.search(query, total, types=types)
            passing_top = sum(hit.score >= THRESHOLD for hit in top)
            passing_all = sum(hit.score >= THRESHOLD for hit in everything)
            best = max((hit.score for hit in everything), default=0.0)
            print(
                f"  {label}: top {CANDIDATES} pass {THRESHOLD}: {passing_top} of {len(top)};"
                f" all cards pass: {passing_all} of {len(everything)} (best {best:.3f})"
            )


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    engine = make_engine(database_url_from_env())
    embedder = OncePerText(BedrockEmbeddingClient.from_env())
    try:
        with Session(engine) as session:
            diagnose(session, embedder)
    except Exception as exc:  # the message is scrubbed; the traceback is not printed
        print(scrub(f"failed: {type(exc).__name__}: {exc}"), file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
