"""Constants and helpers shared by listing search and alternatives."""

PRICE_TOLERANCE = 0.20
RELAXED_PRICE_TOLERANCE = 0.35
NEARBY_METERS = 1500
ZONE_DECAY_METERS = 3000
TEXT_BEST_DISTANCE = 0.2  # cosine distance scored 1.0
TEXT_WORST_DISTANCE = 0.6  # cosine distance scored 0.0


def clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def price_range(around: int | None, tolerance: float) -> tuple[int | None, int | None]:
    if not around:
        return None, None
    return round(around * (1 - tolerance)), round(around * (1 + tolerance))


def text_score(distance: float) -> float:
    span = TEXT_WORST_DISTANCE - TEXT_BEST_DISTANCE
    return clamp((TEXT_WORST_DISTANCE - float(distance)) / span)


def weighted(parts: dict[str, float], weights: dict[str, float]) -> float:
    """Weighted mean over the parts present: missing ones give their weight to the rest."""
    if not parts:
        return 0.0
    return sum(weights[k] * v for k, v in parts.items()) / sum(weights[k] for k in parts)
