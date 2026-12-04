import pytest

from rental_agent.tools.find_listing import SearchRequest, find_listing, score


def row(listing_id="BCN-1", **over):
    base = {"listing_id": listing_id, "neighborhood": "Vila de Gràcia", "monthly_rent_eur": 1400,
            "street": "Carrer de Verdi", "has_terrace": False, "has_lift": False,
            "exterior": None, "text_distance": None, "zone_meters": None}
    return base | over


class FakeRepo:
    """Returns one prepared answer per call and records the filters it received."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def catalogue(self):
        return {"Gràcia": ["Vila de Gràcia"]}

    def search(self, filters, query_vector):
        self.calls.append(filters)
        return self.answers[min(len(self.calls), len(self.answers)) - 1]


def run(request, *answers):
    repo = FakeRepo(*answers)
    return find_listing(request, repo, lambda text: [0.0]), repo


def test_only_mentioned_things_are_scored():
    request = SearchRequest(features=["has_terrace"])
    assert score(request, row(has_terrace=True, has_lift=False), []) == 1.0
    assert score(request, row(has_terrace=False, has_lift=True), []) == 0.0
    assert score(SearchRequest(), row(has_terrace=True), []) == 0.0


def test_weights_are_redistributed_among_present_components():
    request = SearchRequest(features=["has_terrace"], rent_around=1400)
    assert score(request, row(has_terrace=True), []) == pytest.approx(1.0)
    assert score(request, row(has_terrace=False), []) == pytest.approx(0.2 / 0.6)


def test_unknown_values_neither_add_nor_subtract():
    request = SearchRequest(features=["has_terrace", "exterior"])
    assert score(request, row(has_terrace=True, exterior=None), []) == 1.0


def test_identify_includes_every_status_and_search_only_available():
    _, repo = run(SearchRequest(mode="identify"), [row()])
    assert repo.calls[0].only_available is False
    _, repo = run(SearchRequest(mode="search"), [row(), row("BCN-2")])
    assert repo.calls[0].only_available is True


def test_price_tolerance_and_no_price_filter_when_not_mentioned():
    _, repo = run(SearchRequest(rent_around=1400), [row()])
    assert (repo.calls[0].rent_min, repo.calls[0].rent_max) == (1120, 1680)
    _, repo = run(SearchRequest(), [row()])
    assert (repo.calls[0].rent_min, repo.calls[0].rent_max) == (None, None)


def test_relaxes_price_then_zone_and_never_bedrooms():
    request = SearchRequest(zone="gracia", bedrooms=2, rent_around=1400)
    result, repo = run(request, [], [], [row()])
    assert result.relaxed == ["price", "zone"]
    assert repo.calls[1].rent_max == 1890 and repo.calls[1].nearby_meters is None
    assert repo.calls[2].nearby_meters == 1500
    assert all(f.bedrooms == 2 for f in repo.calls)


def test_strict_zone_is_never_widened():
    result, repo = run(SearchRequest(zone="gracia", zone_strict=True), [])
    assert result.status == "none"
    assert all(f.nearby_meters is None for f in repo.calls)


def test_single_or_clearly_better_candidate_is_identified():
    request = SearchRequest(features=["has_terrace"])
    assert run(request, [row()])[0].status == "identified"
    result, _ = run(request, [row("BCN-1"), row("BCN-2", has_terrace=True)])
    assert result.status == "identified"
    assert result.candidates[0]["listing_id"] == "BCN-2"


def test_close_candidates_ask_which_and_say_what_differs():
    result, _ = run(SearchRequest(), [row("BCN-1"), row("BCN-2", street="Torrent de l'Olla")])
    assert result.status == "ask_which"
    assert result.differs == ["street"]


def test_many_close_candidates_need_narrowing():
    result, _ = run(SearchRequest(), [row(f"BCN-{i}") for i in range(6)])
    assert result.status == "narrow_down"
    assert result.total == 6 and len(result.candidates) == 3


def test_unknown_zone_is_reported_not_filtered():
    result, repo = run(SearchRequest(zone="Madrid"), [row()])
    assert result.unknown_zone is True
    assert repo.calls[0].neighbourhoods == []


def test_unknown_feature_is_rejected():
    with pytest.raises(ValueError):
        SearchRequest(features=["has_jacuzzi"])


def test_dropping_required_features_restarts_from_the_strict_filters():
    request = SearchRequest(mode="search", zone="gracia", rent_around=1400,
                            required_features=["has_pool"])
    # with pool: strict, price, zone -> nothing; without pool the strict filters are enough
    result, repo = run(request, [], [], [], [row("BCN-1"), row("BCN-2")])
    assert result.relaxed == ["features"]
    last = repo.calls[-1]
    assert (last.rent_min, last.rent_max, last.nearby_meters) == (1120, 1680, None)
    assert last.required_features == []


def test_required_features_are_kept_when_something_matches():
    request = SearchRequest(mode="search", required_features=["has_pool"])
    result, repo = run(request, [row()])
    assert result.relaxed == []
    assert all(f.required_features == ["has_pool"] for f in repo.calls)


def test_misheard_street_still_scores_and_asks_to_confirm():
    rows = [row("BCN-1"), row("BCN-2", street="Torrent de l'Olla")]
    result, _ = run(SearchRequest(street="Berdi"), rows)
    assert result.candidates[0]["listing_id"] == "BCN-1"
    assert result.streets_to_confirm == ["Carrer de Verdi"]
    assert result.unknown_street is False


def test_unknown_street_is_reported_not_filtered():
    result, _ = run(SearchRequest(street="Melbourne"), [row()])
    assert result.unknown_street is True
    assert result.total == 1
