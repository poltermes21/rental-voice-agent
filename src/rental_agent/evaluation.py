"""Retrieval metrics."""


def tied_rank(scores: dict[str, float], target: str) -> float | None:
    """1-based rank of target (higher score is better); ties share their average position."""
    if target not in scores:
        return None
    mine = scores[target]
    better = sum(s > mine for s in scores.values())
    tied = sum(s == mine for s in scores.values())
    return better + (tied + 1) / 2


def rank_metrics(ranks: list[float | None], ks: tuple[int, ...] = (1, 3, 5)) -> dict[str, float]:
    """recall@k and mean reciprocal rank; None means the target was not retrieved."""
    n = len(ranks)
    result = {f"recall@{k}": sum(r is not None and r <= k for r in ranks) / n for k in ks}
    result["mrr"] = sum(1 / r for r in ranks if r is not None) / n
    result["found"] = sum(r is not None for r in ranks) / n
    return result
