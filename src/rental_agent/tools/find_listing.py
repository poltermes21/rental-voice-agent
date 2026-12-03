"""Find the listing(s) a caller describes: SQL filters, then a score over what was mentioned."""
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Protocol

from rental_agent.tools.zones import normalize, resolve_zone

PRICE_TOLERANCE = 0.20
RELAXED_PRICE_TOLERANCE = 0.35
NEARBY_METERS = 1500
ZONE_DECAY_METERS = 3000
AREA_TOLERANCE = 0.15
METRO_FAR_KM = 1.0
CENTER_FAR_KM = 5.0
NEW_BUILDING_YEAR = 2005
TEXT_BEST_DISTANCE = 0.2  # cosine distance scored 1.0
TEXT_WORST_DISTANCE = 0.6  # cosine distance scored 0.0
CLEAR_LEAD = 0.12  # high on purpose: asking beats identifying the wrong flat
MAX_CHOICES = 3
MIN_RESULTS = {"identify": 1, "search": 2}
WEIGHTS = {"features": 0.4, "text": 0.3, "price": 0.2, "zone": 0.1}

BOOLEAN_FEATURES = {
    "has_terrace", "has_lift", "has_parking", "has_air_conditioning", "has_pool", "has_garden",
    "has_storage_room", "exterior", "is_studio", "is_duplex", "is_top_floor",
}
FEATURES = BOOLEAN_FEATURES | {"furnished"}
_DIFFERENTIATORS = ("street", "monthly_rent_eur", "area_m2", "floor", "has_terrace", "has_lift")


@dataclass
class SearchRequest:
    """Only fill in what the caller actually said."""

    mode: str = "identify"  # "identify": all statuses; "search": only available
    zone: str | None = None
    zone_strict: bool = False
    bedrooms: int | None = None
    rent_around: int | None = None  # leave empty if the caller does not care about price
    features: list[str] = field(default_factory=list)  # mentioned or preferred (the default)
    # only if the caller says it is a must; when in doubt use features
    required_features: list[str] = field(default_factory=list)
    description: str | None = None
    street: str | None = None
    floor: int | None = None
    area_m2: int | None = None
    bathrooms: int | None = None
    near_metro: bool = False
    near_center: bool = False
    new_building: bool = False

    def __post_init__(self) -> None:
        if self.mode not in MIN_RESULTS:
            raise ValueError(f"unknown mode: {self.mode}")
        unknown = set(self.features + self.required_features) - FEATURES
        if unknown:
            raise ValueError(f"unknown features: {sorted(unknown)}")


@dataclass
class Filters:
    only_available: bool
    bedrooms: int | None
    rent_min: int | None
    rent_max: int | None
    neighbourhoods: list[str]  # the mentioned zone, [] for the whole city
    nearby_meters: int | None  # also accept listings this close to the zone
    required_features: list[str]


@dataclass
class SearchResult:
    status: str  # identified | ask_which | narrow_down | options | none
    candidates: list[dict]
    total: int
    relaxed: list[str]
    unknown_zone: bool
    differs: list[str]


class ListingRepository(Protocol):
    def catalogue(self) -> dict[str, list[str]]: ...

    def search(self, filters: Filters, query_vector: list[float] | None) -> list[dict]:
        """Rows with listing columns plus text_distance and zone_meters (may be None)."""


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def _feature_values(req: SearchRequest, row: dict) -> list[float]:
    """One value in [0, 1] per mentioned item. Unknown (NULL) data is skipped."""
    values: list[float] = []
    for name in dict.fromkeys(req.features + req.required_features):
        value = row.get(name)
        if value is None:
            continue
        values.append(float(value == "furnished" if name == "furnished" else bool(value)))
    if req.street and row.get("street"):
        values.append(float(normalize(req.street) in normalize(row["street"])))
    for name, wanted in (("floor", req.floor), ("bathrooms", req.bathrooms)):
        if wanted is not None and row.get(name) is not None:
            values.append(float(row[name] == wanted))
    if req.area_m2 and row.get("area_m2"):
        values.append(float(abs(row["area_m2"] - req.area_m2) <= req.area_m2 * AREA_TOLERANCE))
    if req.near_metro and row.get("distance_to_metro_km") is not None:
        values.append(_clamp(1 - float(row["distance_to_metro_km"]) / METRO_FAR_KM))
    if req.near_center and row.get("distance_to_center_km") is not None:
        values.append(_clamp(1 - float(row["distance_to_center_km"]) / CENTER_FAR_KM))
    if req.new_building:
        year = row.get("construction_year")
        values.append(float(row.get("condition") == "new_build"
                            or (year is not None and year >= NEW_BUILDING_YEAR)))
    return values


def score(req: SearchRequest, row: dict, neighbourhoods: list[str]) -> float:
    """Weighted score over the components that apply; weights are redistributed among them."""
    parts: dict[str, float] = {}
    if values := _feature_values(req, row):
        parts["features"] = sum(values) / len(values)
    if row.get("text_distance") is not None:
        span = TEXT_WORST_DISTANCE - TEXT_BEST_DISTANCE
        parts["text"] = _clamp((TEXT_WORST_DISTANCE - float(row["text_distance"])) / span)
    if req.rent_around:
        gap = abs(row["monthly_rent_eur"] - req.rent_around)
        parts["price"] = _clamp(1 - gap / (req.rent_around * RELAXED_PRICE_TOLERANCE))
    if neighbourhoods:
        if row["neighborhood"] in neighbourhoods:
            parts["zone"] = 1.0
        else:
            parts["zone"] = _clamp(1 - float(row.get("zone_meters") or 0) / ZONE_DECAY_METERS)
    if not parts:
        return 0.0
    return sum(WEIGHTS[k] * v for k, v in parts.items()) / sum(WEIGHTS[k] for k in parts)


def _price_range(around: int | None, tolerance: float) -> tuple[int | None, int | None]:
    if not around:
        return None, None
    return round(around * (1 - tolerance)), round(around * (1 + tolerance))


def _widenings(req: SearchRequest, filters: Filters):
    """Cumulative price and zone widening. Bedrooms are never relaxed."""
    labels: list[str] = []
    if req.rent_around:
        low, high = _price_range(req.rent_around, RELAXED_PRICE_TOLERANCE)
        filters = replace(filters, rent_min=low, rent_max=high)
        labels = [*labels, "price"]
        yield labels, filters
    if filters.neighbourhoods and not req.zone_strict:
        filters = replace(filters, nearby_meters=NEARBY_METERS)
        labels = [*labels, "zone"]
        yield labels, filters


def _search(
    req: SearchRequest,
    repo: ListingRepository,
    strict: Filters,
    vector: list[float] | None,
) -> tuple[list[dict], list[str]]:
    """Return the rows and which filters had to be relaxed to get them."""

    def widen(filters: Filters, base_labels: list[str]) -> tuple[list[dict], list[str]]:
        rows = repo.search(filters, vector)
        used = base_labels if rows else []
        for labels, wider in _widenings(req, filters):
            if len(rows) >= MIN_RESULTS[req.mode]:
                break
            more = repo.search(wider, vector)
            if len(more) > len(rows):
                rows, used = more, [*labels, *base_labels]
        return rows, used

    rows, relaxed = widen(strict, [])
    if not rows and strict.required_features:
        # Nothing has the required features: drop them and start again from the strict filters.
        rows, relaxed = widen(replace(strict, required_features=[]), ["features"])
    return rows, relaxed


def _decide(mode: str, ranked: list[dict]) -> tuple[str, list[dict]]:
    if not ranked:
        return "none", []
    if mode == "search":
        return "options", ranked[:MAX_CHOICES]
    if len(ranked) == 1 or ranked[0]["score"] - ranked[1]["score"] >= CLEAR_LEAD:
        return "identified", ranked[:1]
    if len(ranked) <= MAX_CHOICES:
        return "ask_which", ranked
    return "narrow_down", ranked[:MAX_CHOICES]


def rank_listings(
    req: SearchRequest,
    repo: ListingRepository,
    embed: Callable[[str], list[float]],
) -> tuple[list[dict], list[str], list[str]]:
    """Every matching row with its score, best first; plus relaxed filters and the zone used."""
    neighbourhoods = resolve_zone(req.zone, repo.catalogue()) if req.zone else []
    vector = embed(req.description) if req.description else None
    low, high = _price_range(req.rent_around, PRICE_TOLERANCE)
    filters = Filters(
        only_available=req.mode == "search",
        bedrooms=req.bedrooms,
        rent_min=low,
        rent_max=high,
        neighbourhoods=neighbourhoods,
        nearby_meters=None,
        required_features=req.required_features,
    )
    rows, relaxed = _search(req, repo, filters, vector)
    ranked = sorted(
        ({**row, "score": score(req, row, neighbourhoods)} for row in rows),
        key=lambda r: (-r["score"], r["listing_id"]),
    )
    return ranked, relaxed, neighbourhoods


def find_listing(
    req: SearchRequest,
    repo: ListingRepository,
    embed: Callable[[str], list[float]],
) -> SearchResult:
    ranked, relaxed, neighbourhoods = rank_listings(req, repo, embed)
    status, shown = _decide(req.mode, ranked)
    differs = []
    if status in ("ask_which", "narrow_down"):
        differs = [c for c in _DIFFERENTIATORS if len({r.get(c) for r in shown}) > 1]
    return SearchResult(
        status=status,
        candidates=shown,
        total=len(ranked),
        relaxed=relaxed,
        unknown_zone=bool(req.zone) and not neighbourhoods,
        differs=differs,
    )
