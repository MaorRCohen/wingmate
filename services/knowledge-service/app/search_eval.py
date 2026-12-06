"""Metrics for the research-search eval set (data/eval_queries.json). Pure functions: no database,
no Bedrock. scripts/eval_search.py runs the real search and feeds the results in here.

A ranking is a list of Ranked, best first. Each eval case names the cards that should be found.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

HIT_K = 3  # the metric is hit@3: an expected card in the top 3 results


@dataclass(frozen=True)
class Ranked:
    card_id: int
    score: float  # the card's search score (its similarity, best of card and phrasings)


@dataclass(frozen=True)
class Case:
    id: int
    query: str
    expected: frozenset[int]


@dataclass(frozen=True)
class ThresholdRow:
    threshold: float
    recall: float  # share of expected (query, card) pairs with a score at or above the threshold
    kept_other: float  # non-expected cards at or above the threshold, per query on average


def expected_ranks(ranked: Sequence[Ranked], expected: frozenset[int]) -> dict[int, int]:
    """The 1-based rank of each expected card that is in the ranking."""
    return {
        hit.card_id: rank for rank, hit in enumerate(ranked, start=1) if hit.card_id in expected
    }


def is_hit(ranked: Sequence[Ranked], expected: frozenset[int], k: int = HIT_K) -> bool:
    return any(hit.card_id in expected for hit in ranked[:k])


def hit_rate(hits: Sequence[bool]) -> float:
    return sum(hits) / len(hits) if hits else 0.0


def similarity_split(
    cases: Sequence[tuple[Sequence[Ranked], frozenset[int]]],
) -> tuple[list[float], list[float]]:
    """Every score, split into those of expected cards and those of the other cards."""
    expected_scores: list[float] = []
    other_scores: list[float] = []
    for ranked, expected in cases:
        for hit in ranked:
            (expected_scores if hit.card_id in expected else other_scores).append(hit.score)
    return expected_scores, other_scores


def threshold_table(
    cases: Sequence[tuple[Sequence[Ranked], frozenset[int]]], thresholds: Sequence[float]
) -> list[ThresholdRow]:
    expected_scores, _ = similarity_split(cases)
    rows: list[ThresholdRow] = []
    for threshold in thresholds:
        recall = (
            sum(score >= threshold for score in expected_scores) / len(expected_scores)
            if expected_scores
            else 0.0
        )
        kept_other = (
            sum(
                sum(hit.card_id not in expected and hit.score >= threshold for hit in ranked)
                for ranked, expected in cases
            )
            / len(cases)
            if cases
            else 0.0
        )
        rows.append(ThresholdRow(round(threshold, 3), recall, kept_other))
    return rows


def suggest_threshold(rows: Sequence[ThresholdRow], min_recall: float = 0.8) -> ThresholdRow | None:
    """The highest threshold that still keeps min_recall of the expected cards, or None.

    The highest one keeps the fewest other cards for that recall. It is a suggestion: the threshold
    is chosen by a person from the table.
    """
    candidates = [row for row in rows if row.recall >= min_recall]
    return max(candidates, key=lambda row: row.threshold) if candidates else None


def quantiles(values: Sequence[float]) -> dict[str, float]:
    """min, 25th percentile, median, 75th percentile and max (nearest rank)."""
    if not values:
        return {}
    ordered = sorted(values)

    def at(share: float) -> float:
        return ordered[min(len(ordered) - 1, int(share * len(ordered)))]

    return {
        "min": ordered[0],
        "p25": at(0.25),
        "median": at(0.5),
        "p75": at(0.75),
        "max": ordered[-1],
    }


def negative_floor(negative_max: Sequence[float], rank1_expected: Sequence[float]) -> float | None:
    """A floor between the highest score a negative (an off-topic message) reaches and the lowest
    score of an expected card ranked first, or None when the two overlap.

    The midpoint is a suggestion: the floor is chosen by a person from the eval output.
    """
    if not negative_max or not rank1_expected:
        return None
    highest_negative = max(negative_max)
    lowest_expected = min(rank1_expected)
    if highest_negative >= lowest_expected:
        return None
    return round((highest_negative + lowest_expected) / 2, 3)
