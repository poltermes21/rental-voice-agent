import pytest

from rental_agent.evaluation import rank_metrics, tied_rank


def test_tied_rank_averages_equal_scores():
    scores = {"a": 0.9, "b": 0.5, "c": 0.5, "d": 0.5}
    assert tied_rank(scores, "a") == 1
    assert tied_rank(scores, "c") == 3
    assert tied_rank(scores, "z") is None


def test_rank_metrics_count_misses():
    metrics = rank_metrics([1, 3, None, 10])
    assert metrics["recall@1"] == 0.25
    assert metrics["recall@3"] == 0.5
    assert metrics["found"] == 0.75
    assert metrics["mrr"] == pytest.approx((1 + 1 / 3 + 1 / 10) / 4)
