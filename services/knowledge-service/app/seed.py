"""Startup seeding. Safe to run on every start.

- The questions are not seeded here. Migration 004 loads them (app/questions_he.json), so startup
  never writes to the question table: no placeholder can come back, and nothing is duplicated.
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

logger = logging.getLogger(__name__)


def require_schema(session: Session) -> None:
    # Raises (ProgrammingError) when the migrations have not run, so the service does not start on
    # an unmigrated database. The research seed below catches its own errors, so it cannot do this.
    session.scalar(select(func.count()).select_from(Question))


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
