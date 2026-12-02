"""Load the PLACEHOLDER seed data on startup. Only fills empty tables, so restarts are safe."""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import Question, ResearchDoc
from app.embeddings import EmbeddingClient
from app.seed_data import PLACEHOLDER_QUESTIONS, PLACEHOLDER_RESEARCH_DOCS
from app.service import REQUIRED_QUESTION_COUNT

logger = logging.getLogger(__name__)


def seed_placeholder_data(session: Session, embedder: EmbeddingClient) -> None:
    if session.scalar(select(func.count()).select_from(Question)) == 0:
        session.add_all(
            Question(
                order=question["order"],
                text=question["text"],
                depth=question["depth"],
                is_required=question["order"] <= REQUIRED_QUESTION_COUNT,
            )
            for question in PLACEHOLDER_QUESTIONS
        )
        session.commit()

    # Embedding goes through Bedrock. If it is down, keep the service up (health checks must
    # pass) and try again on the next start. Nothing is written unless every chunk embeds.
    try:
        if session.scalar(select(func.count()).select_from(ResearchDoc)) == 0:
            for doc in PLACEHOLDER_RESEARCH_DOCS:
                session.add(ResearchDoc(**doc, embedding=embedder.embed(doc["chunk_text"])))
            session.commit()
    except Exception:
        session.rollback()
        logger.exception(
            "Research library not seeded (embedding failed). It is retried on the next start."
        )
