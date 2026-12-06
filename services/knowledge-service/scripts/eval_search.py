"""Measures research search on the eval set, inside a running knowledge-service container.

Real database and real Bedrock. Read-only: it prints the numbers and a threshold suggestion, and it
changes nothing. The threshold stays where it is until a person chooses it. Card text is not
printed, and secrets are scrubbed from errors.

    docker compose exec -T knowledge-service python - < scripts/eval_search.py

The eval set is data/eval_queries.json. The working directory in the container is /app, where the
image has it.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import ResearchDoc, database_url_from_env, make_engine
from app.embeddings import BedrockEmbeddingClient
from app.search_eval import (
    Case,
    Ranked,
    expected_ranks,
    hit_rate,
    is_hit,
    quantiles,
    similarity_split,
    suggest_threshold,
    threshold_table,
)
from app.service import KnowledgeService

EVAL_PATH = Path("data") / "eval_queries.json"
CURRENT_THRESHOLD = 0.3  # session-service min_relevance, shown for reference only
THRESHOLDS = [round(0.10 + 0.01 * step, 2) for step in range(51)]
SHOWN = [round(0.20 + 0.02 * step, 2) for step in range(16)]  # 0.20 to 0.50, in the table
SECRET_HINTS = ("PASSWORD", "SECRET", "TOKEN", "KEY", "URL")


def scrub(text: str) -> str:
    """Hides the values of secret-looking environment variables in an error message."""
    for name, value in os.environ.items():
        if value and len(value) >= 6 and any(hint in name.upper() for hint in SECRET_HINTS):
            text = text.replace(value, "***")
    return text


def load_cases() -> list[Case]:
    data = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    return [
        Case(id=item["id"], query=item["query"], expected=frozenset(item["expected_cards"]))
        for item in data["queries"]
    ]


def report(session: Session, embedder: BedrockEmbeddingClient, cases: list[Case]) -> None:
    total = session.scalar(select(func.count()).select_from(ResearchDoc))
    service = KnowledgeService(session, embedder)
    print(f"model: {embedder.model_id}; cards: {total}; eval queries: {len(cases)}")

    pairs: list[tuple[list[Ranked], frozenset[int]]] = []
    hits: list[bool] = []
    for case in cases:
        ranked = [
            Ranked(card_id=hit.doc.card_id, score=hit.score)
            for hit in service.search(case.query, total)
        ]
        pairs.append((ranked, case.expected))
        hits.append(is_hit(ranked, case.expected))
        ranks = expected_ranks(ranked, case.expected)
        scores = {hit.card_id: hit.score for hit in ranked}
        print(f"\nq{case.id} hit@3: {'yes' if hits[-1] else 'no'}  {case.query}")
        for card_id in sorted(case.expected):
            if card_id in ranks:
                print(
                    f"    card {card_id}: rank {ranks[card_id]}, similarity {scores[card_id]:.3f}"
                )
            else:
                print(f"    card {card_id}: not returned")

    print(f"\noverall hit@3: {sum(hits)} of {len(hits)} ({hit_rate(hits):.3f})")

    expected_scores, other_scores = similarity_split(pairs)
    for label, values in (("expected cards", expected_scores), ("other cards", other_scores)):
        summary = quantiles(values)
        if summary:
            print(
                f"{label}: "
                + ", ".join(f"{name} {value:.3f}" for name, value in summary.items())
            )

    rows = {row.threshold: row for row in threshold_table(pairs, THRESHOLDS)}
    print("\nthreshold  recall  other cards kept per query")
    for threshold in SHOWN:
        row = rows[threshold]
        marker = "  <- current" if threshold == CURRENT_THRESHOLD else ""
        print(f"{threshold:9.2f}  {row.recall:6.3f}  {row.kept_other:8.2f}{marker}")

    suggestion = suggest_threshold(list(rows.values()), min_recall=0.8)
    if suggestion is None:
        print("\nno threshold keeps 80% of the expected cards")
    else:
        print(
            f"\nsuggested threshold: {suggestion.threshold:.2f} keeps "
            f"{suggestion.recall:.0%} of expected cards, {suggestion.kept_other:.2f} other "
            f"cards per query. Not applied: the threshold stays at {CURRENT_THRESHOLD}."
        )


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    engine = make_engine(database_url_from_env())
    try:
        with Session(engine) as session:
            report(session, BedrockEmbeddingClient.from_env(), load_cases())
    except Exception as exc:  # the message is scrubbed; the traceback is not printed
        print(scrub(f"failed: {type(exc).__name__}: {exc}"), file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
