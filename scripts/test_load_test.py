"""Unit tests for the load test's summary math. No network: nothing here calls a server."""

import pytest
from load_test import ChatResult, median, p95, summarize


def test_median_of_odd_and_even_counts():
    assert median([3.0, 1.0, 2.0]) == 2.0
    assert median([1.0, 2.0, 3.0, 4.0]) == 2.5


def test_p95_is_nearest_rank():
    assert p95([float(n) for n in range(1, 21)]) == 19.0  # ceil(0.95 * 20) = 19th value
    assert p95([float(n) for n in range(1, 101)]) == 95.0
    assert p95([float(n) for n in range(1, 25)]) == 23.0  # 24 requests: ceil(22.8) = 23rd value


def test_p95_of_one_value_is_that_value():
    assert p95([0.7]) == 0.7


def test_p95_does_not_depend_on_input_order():
    assert p95([24.0, 1.0, 12.0]) == 24.0  # ceil(0.95 * 3) = 3rd, the largest


def test_p95_of_no_values_is_an_error():
    with pytest.raises(ValueError):
        p95([])


def test_summarize_counts_model_busy_and_other_errors_apart():
    results = [
        ChatResult("loadtest-1@example.com", 1.0, 200, None),
        ChatResult("loadtest-1@example.com", 2.0, 200, None),
        ChatResult("loadtest-2@example.com", 3.0, 503, "model_busy"),
        ChatResult("loadtest-2@example.com", 4.0, 503, "too_slow"),
        ChatResult("loadtest-3@example.com", 5.0, None, "ReadTimeout"),
    ]
    summary = summarize(results)
    assert (summary.requests, summary.ok, summary.model_busy, summary.other_errors) == (5, 2, 1, 2)
    assert summary.median_s == 3.0
    assert summary.p95_s == 5.0
    assert summary.max_s == 5.0
