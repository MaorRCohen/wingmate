"""The eval metrics (app/search_eval.py): the math on hand-made rankings, and the same metrics on
the real search run over unit vectors, where every score is known in advance."""

import pytest
from sqlalchemy.orm import Session

from app.search_eval import (
    Ranked,
    expected_ranks,
    hit_rate,
    negative_floor,
    is_hit,
    quantiles,
    similarity_split,
    suggest_threshold,
    threshold_table,
)
from app.service import KnowledgeService
from vectors import VectorEmbedder, add_card, unit


def ranking(*pairs: tuple[int, float]) -> list[Ranked]:
    return [Ranked(card_id=card_id, score=score) for card_id, score in pairs]


def test_expected_ranks_are_one_based_and_leave_out_missing_cards():
    ranked = ranking((5, 0.9), (2, 0.8), (7, 0.7), (1, 0.6))

    assert expected_ranks(ranked, frozenset({2, 1, 99})) == {2: 2, 1: 4}


def test_hit_at_3_is_an_expected_card_in_the_top_3():
    ranked = ranking((5, 0.9), (2, 0.8), (7, 0.7), (1, 0.6))

    assert is_hit(ranked, frozenset({7}))  # rank 3
    assert not is_hit(ranked, frozenset({1}))  # rank 4


def test_overall_hit_rate_is_the_share_of_hits():
    assert hit_rate([True, False, True, True]) == 0.75
    assert hit_rate([]) == 0.0


def test_similarity_split_separates_expected_cards_from_the_others():
    cases = [
        (ranking((1, 0.9), (2, 0.4)), frozenset({1})),
        (ranking((3, 0.5)), frozenset({9})),
    ]

    expected, other = similarity_split(cases)

    assert expected == [0.9]
    assert sorted(other) == [0.4, 0.5]


def test_threshold_table_counts_recall_and_other_cards_kept_per_query():
    cases = [
        (ranking((1, 0.9), (2, 0.4), (3, 0.2)), frozenset({1})),
        (ranking((4, 0.35), (5, 0.31)), frozenset({4})),
    ]

    rows = {row.threshold: row for row in threshold_table(cases, [0.3, 0.5])}

    # Expected scores 0.9 and 0.35. Other scores 0.4, 0.2 and 0.31.
    assert rows[0.3].recall == 1.0
    assert rows[0.3].kept_other == 1.0  # 0.4 and 0.31 pass, over 2 queries
    assert rows[0.5].recall == 0.5
    assert rows[0.5].kept_other == 0.0


def test_the_suggested_threshold_is_the_highest_that_keeps_enough_expected_cards():
    cases = [(ranking((1, 0.9), (2, 0.4)), frozenset({1})), (ranking((4, 0.35)), frozenset({4}))]
    rows = threshold_table(cases, [0.3, 0.35, 0.5])

    assert suggest_threshold(rows, min_recall=0.8).threshold == 0.35
    assert suggest_threshold(rows, min_recall=1.1) is None


def test_quantiles_use_the_nearest_rank():
    assert quantiles([0.4, 0.1, 0.3, 0.2]) == {
        "min": 0.1,
        "p25": 0.2,
        "median": 0.3,
        "p75": 0.4,
        "max": 0.4,
    }
    assert quantiles([]) == {}


def test_the_metrics_over_the_real_search_with_unit_vectors(db: Session):
    # Card 1 is the query exactly; card 3 is orthogonal to it. Expected: card 1 at rank 1, and
    # card 3 at rank 3 (still a hit@3, with similarity 0).
    add_card(db, 1, unit(0))
    add_card(db, 2, unit(1))
    add_card(db, 3, unit(2))
    db.commit()
    service = KnowledgeService(db, VectorEmbedder({"query": unit(0)}))
    ranked = [Ranked(hit.doc.card_id, hit.score) for hit in service.search("query", k=3)]

    expected = frozenset({1, 3})
    assert ranked[0].card_id == 1
    assert expected_ranks(ranked, expected)[1] == 1
    assert is_hit(ranked, expected)  # card 3 is in the top 3 as well, though it scores 0
    expected_scores, _ = similarity_split([(ranked, expected)])
    assert sorted(expected_scores) == pytest.approx([0.0, 1.0])
    rows = threshold_table([(ranked, expected)], [0.5])
    assert rows[0].recall == 0.5  # card 1 passes 0.5, card 3 does not


def test_the_floor_sits_between_the_highest_negative_and_the_lowest_rank_one_expected_card():
    # Negatives reach at most 0.12; the weakest expected card at rank 1 scores 0.30: floor 0.21.
    assert negative_floor([0.05, 0.12], [0.30, 0.45]) == 0.21


def test_overlapping_negatives_give_no_floor():
    assert negative_floor([0.31], [0.30, 0.45]) is None
    assert negative_floor([0.30], [0.30]) is None  # touching is not a gap


def test_no_negatives_or_no_rank_one_expected_card_gives_no_floor():
    assert negative_floor([], [0.30]) is None
    assert negative_floor([0.1], []) is None
