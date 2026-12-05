"""Startup seeding. Safe to run on every start.

- The questionnaire is still a placeholder: its questions are inserted only into an empty table.
- The research library is the cards file, upserted by card_id (see app/research_library.py).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import Question
from app.embeddings import EmbeddingClient
from app.research_library import ResearchCard, load_research_library
from app.seed_data import PLACEHOLDER_QUESTIONS
from app.service import REQUIRED_QUESTION_COUNT

logger = logging.getLogger(__name__)


def seed_questions(session: Session) -> None:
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


def seed_research_library(
    session: Session, embedder: EmbeddingClient, cards: Sequence[ResearchCard]
) -> None:
    # Embedding goes through Bedrock. If it is down, keep the service up (health checks must
    # pass) and try again on the next start. Nothing is written unless every card embeds.
    try:
        load_research_library(session, embedder, cards)
    except Exception:
        session.rollback()
        logger.exception(
            "Research library not loaded (embedding failed). It is retried on the next start."
        )
