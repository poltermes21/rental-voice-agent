"""Available listings similar to one the caller cannot or will not take.

Eligibility never discards a listing: it is annotated, and not eligible ones go last.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from rental_agent.tools.eligibility import Eligibility, LeadProfile, check_eligibility
from rental_agent.tools.find_listing import (
    NEARBY_METERS,
    PRICE_TOLERANCE,
    RELAXED_PRICE_TOLERANCE,
    TEXT_BEST_DISTANCE,
    TEXT_WORST_DISTANCE,
    ZONE_DECAY_METERS,
)
from rental_agent.tools.zones import resolve_zone

LIMIT = 3
AREA_SPAN = 0.4  # area gap (share of the original) scored 0
COMPARED_FEATURES = (
    "has_terrace", "has_lift", "has_parking", "has_air_conditioning", "has_pool", "has_garden",
    "has_storage_room", "exterior",
)
WEIGHTS = {"price": 0.25, "features": 0.25, "area": 0.2, "distance": 0.15, "text": 0.15}


@dataclass
class AlternativeFilters:
    bedrooms: int
    rent_min: int
    rent_max: int
    neighbourhoods: list[str]
    nearby_meters: int | None  # also listings this close to the original
    district: str | None  # also the whole district


@dataclass
class Alternative:
    listing: dict
    score: float
    eligibility: Eligibility


@dataclass
class AlternativesResult:
    original: dict
    alternatives: list[Alternative]
    widened: list[str]  # nearby | district | price
    unknown_zone: bool


class AlternativesRepository(Protocol):
    def catalogue(self) -> dict[str, list[str]]: ...

    def get_listing(self, listing_id: str) -> dict | None: ...

    def similar(self, original_id: str, filters: AlternativeFilters) -> list[dict]:
        """Available listings except the original, with meters and text_distance to it."""


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def similarity(original: Mapping, other: Mapping, use_text: bool = True) -> float:
    rent = original["monthly_rent_eur"]
    area = original["area_m2"]
    parts = {
        "price": _clamp(1 - abs(other["monthly_rent_eur"] - rent) / (rent * RELAXED_PRICE_TOLERANCE)),
        "area": _clamp(1 - abs(other["area_m2"] - area) / (area * AREA_SPAN)),
    }
    wanted = [f for f in COMPARED_FEATURES if original.get(f) is True]
    matches = [float(other[f]) for f in wanted if other.get(f) is not None]
    if original.get("furnished") == "furnished":
        matches.append(float(other.get("furnished") == "furnished"))
    if matches:
        parts["features"] = sum(matches) / len(matches)
    if other.get("meters") is not None:
        parts["distance"] = _clamp(1 - float(other["meters"]) / ZONE_DECAY_METERS)
    if use_text and other.get("text_distance") is not None:
        span = TEXT_WORST_DISTANCE - TEXT_BEST_DISTANCE
        parts["text"] = _clamp((TEXT_WORST_DISTANCE - float(other["text_distance"])) / span)
    return sum(WEIGHTS[k] * v for k, v in parts.items()) / sum(WEIGHTS[k] for k in parts)


def _price_range(rent: int, tolerance: float) -> tuple[int, int]:
    return round(rent * (1 - tolerance)), round(rent * (1 + tolerance))


def _steps(original: Mapping, neighbourhoods: list[str], zone_requested: bool):
    """(label, filters), each wider than the one before. Bedrooms never change."""
    low, high = _price_range(original["monthly_rent_eur"], PRICE_TOLERANCE)
    base = dict(bedrooms=original["bedrooms"], rent_min=low, rent_max=high,
                neighbourhoods=neighbourhoods, nearby_meters=None, district=None)
    yield None, AlternativeFilters(**base)
    # A zone asked for by the caller replaces the original's surroundings.
    if not zone_requested:
        base["nearby_meters"] = NEARBY_METERS
        yield "nearby", AlternativeFilters(**base)
        base["district"] = original["district"]
        yield "district", AlternativeFilters(**base)
    base["rent_min"], base["rent_max"] = _price_range(
        original["monthly_rent_eur"], RELAXED_PRICE_TOLERANCE)
    yield "price", AlternativeFilters(**base)


def find_alternatives(
    listing_id: str,
    repo: AlternativesRepository,
    profile: LeadProfile | None = None,
    zone: str | None = None,
    use_text: bool = True,
    limit: int = LIMIT,
) -> AlternativesResult:
    original = repo.get_listing(listing_id)
    if original is None:
        raise ValueError(f"unknown listing: {listing_id}")
    profile = profile or LeadProfile()
    requested = resolve_zone(zone, repo.catalogue()) if zone else []

    found: list[Alternative] = []
    widened: list[str] = []
    applied: list[str] = []
    for label, filters in _steps(original, requested or [original["neighborhood"]], bool(requested)):
        if label:
            applied.append(label)
        rows = repo.similar(listing_id, filters)
        if len(rows) > len(found):
            widened = list(applied)
            found = [
                Alternative(r, similarity(original, r, use_text), check_eligibility(profile, r))
                for r in rows
            ]
        # keep widening until there are enough the caller could actually rent
        if sum(a.eligibility.status != "not_eligible" for a in found) >= limit:
            break

    found.sort(key=lambda a: (
        a.eligibility.status == "not_eligible", -a.score, a.listing["listing_id"]))
    return AlternativesResult(original, found[:limit], widened, bool(zone) and not requested)
