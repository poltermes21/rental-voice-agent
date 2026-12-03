from datetime import date

import pytest

from rental_agent.tools.eligibility import LeadProfile
from rental_agent.tools.find_alternatives import find_alternatives, similarity


def listing(listing_id="BCN-0", **over):
    base = {
        "listing_id": listing_id, "monthly_rent_eur": 1000, "area_m2": 60, "bedrooms": 2,
        "neighborhood": "Vila de Gràcia", "district": "Gràcia", "has_terrace": True,
        "has_lift": False, "furnished": "unfurnished", "available_from": date(2027, 1, 1),
        "max_occupants": 4, "pets_allowed": True, "accepted_contract_types": ["permanent"],
        "min_income_ratio": 3.0, "meters": 100.0, "text_distance": None,
    }
    return base | over


class FakeRepo:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def catalogue(self):
        return {"Gràcia": ["Vila de Gràcia"], "Sant Martí": ["El Clot"]}

    def get_listing(self, listing_id):
        return listing() if listing_id == "BCN-0" else None

    def similar(self, original_id, filters):
        self.calls.append(filters)
        return self.answers[min(len(self.calls), len(self.answers)) - 1]


THREE = [listing(f"BCN-{i}") for i in (1, 2, 3)]


def test_same_neighbourhood_is_enough():
    repo = FakeRepo(THREE)
    result = find_alternatives("BCN-0", repo)
    assert result.widened == [] and len(repo.calls) == 1
    first = repo.calls[0]
    assert first.neighbourhoods == ["Vila de Gràcia"]
    assert (first.rent_min, first.rent_max, first.bedrooms) == (800, 1200, 2)


def test_widens_nearby_then_district_then_price():
    repo = FakeRepo([], [], [], [listing("BCN-1")])
    result = find_alternatives("BCN-0", repo)
    assert result.widened == ["nearby", "district", "price"]
    assert repo.calls[1].nearby_meters == 1500 and repo.calls[1].district is None
    assert repo.calls[2].district == "Gràcia"
    assert repo.calls[3].rent_max == 1350
    assert all(f.bedrooms == 2 for f in repo.calls)


def test_requested_zone_replaces_the_original_surroundings():
    repo = FakeRepo([])
    find_alternatives("BCN-0", repo, zone="Clot")
    assert all(f.neighbourhoods == ["El Clot"] for f in repo.calls)
    assert all(f.nearby_meters is None and f.district is None for f in repo.calls)


def test_not_eligible_listings_are_kept_but_ranked_last():
    rows = [listing("BCN-1", pets_allowed=False), listing("BCN-2", monthly_rent_eur=1150)]
    result = find_alternatives("BCN-0", FakeRepo(rows), LeadProfile(has_pets=True))
    assert [a.listing["listing_id"] for a in result.alternatives] == ["BCN-2", "BCN-1"]
    assert result.alternatives[1].eligibility.reasons == ["pets are not allowed"]


def test_without_profile_nothing_is_rejected():
    result = find_alternatives("BCN-0", FakeRepo(THREE))
    assert {a.eligibility.status for a in result.alternatives} == {"missing_info"}


def test_closer_in_price_size_and_features_scores_higher():
    original = listing()
    twin = listing("BCN-1")
    worse = listing("BCN-2", monthly_rent_eur=1200, area_m2=75, has_terrace=False)
    assert similarity(original, twin) > similarity(original, worse)


def test_text_similarity_can_be_switched_off():
    original = listing()
    other = listing("BCN-1", text_distance=0.6)
    assert similarity(original, other, use_text=False) > similarity(original, other)


def test_unknown_listing_is_an_error():
    with pytest.raises(ValueError):
        find_alternatives("BCN-999", FakeRepo([]))
