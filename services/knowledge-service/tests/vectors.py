"""Unit-vector helpers for search tests: every similarity is known in advance. Tests only."""

from sqlalchemy.orm import Session

from app.db import CardPhrasing, ResearchDoc
from app.embeddings import EMBEDDING_DIM

MODEL = "vector-model"


def unit(index: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIM
    vector[index] = 1.0
    return vector


class VectorEmbedder:
    """Returns the vector given for each query text. Documents are not embedded here."""

    def __init__(self, queries: dict[str, list[float]], model_id: str = MODEL) -> None:
        self.model_id = model_id
        self._queries = queries

    def embed_documents(self, texts):
        raise AssertionError("not used by these tests")

    def embed_query(self, text: str) -> list[float]:
        return self._queries[text]


def add_card(
    db: Session,
    card_id: int,
    vector: list[float],
    model: str | None = MODEL,
    types: list[str] | None = None,
) -> None:
    db.add(
        ResearchDoc(
            card_id=card_id,
            title=f"Synthetic card {card_id}",
            publisher="synthetic test source",
            url=None,
            evidence_level="high",
            topic="synthetic",
            chunk_text=f"Synthetic finding {card_id}.",
            types=types or ["understanding"],
            embedding=vector,
            embed_model=model,
        )
    )
    db.flush()


def add_phrasing(
    db: Session, card_id: int, text: str, vector: list[float], model: str | None = MODEL
) -> None:
    db.add(CardPhrasing(card_id=card_id, text=text, embedding=vector, embed_model=model))
    db.flush()
