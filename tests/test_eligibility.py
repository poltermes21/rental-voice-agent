from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from rental_agent.tools.eligibility import LeadProfile, check_eligibility

LISTING = {
    "available_from": date(2027, 1, 1),
    "max_occupants": 2,
    "pets_allowed": False,
    "accepted_contract_types": ["permanent", "temporary"],
    "min_income_ratio": Decimal("3.0"),
    "monthly_rent_eur": 1000,
}
GOOD = LeadProfile(date(2027, 1, 1), 2, False, "permanent", 3000)


def test_eligible_at_the_exact_limits():
    result = check_eligibility(GOOD, LISTING)
    assert result.status == "eligible"
    assert result.reasons == result.missing == result.to_confirm == []


@pytest.mark.parametrize("change, text", [
    ({"move_in_date": date(2026, 12, 31)}, "available only from 2027-01-01"),
    ({"occupants": 3}, "maximum 2 occupants"),
    ({"has_pets": True}, "pets are not allowed"),
    ({"contract_type": "self_employed"}, "accepted contract types"),
    ({"monthly_income_eur": 2999}, "at least 3000 EUR"),
])
def test_each_rule_can_reject(change, text):
    result = check_eligibility(replace(GOOD, **change), LISTING)
    assert result.status == "not_eligible"
    assert len(result.reasons) == 1 and text in result.reasons[0]


def test_empty_profile_lists_missing_fields_in_qualification_order():
    result = check_eligibility(LeadProfile(), LISTING)
    assert result.status == "missing_info"
    assert result.missing == [
        "move_in_date", "occupants", "has_pets", "contract_type", "monthly_income_eur",
    ]


def test_a_failed_rule_wins_over_missing_information():
    result = check_eligibility(LeadProfile(has_pets=True), LISTING)
    assert result.status == "not_eligible"
    assert "monthly_income_eur" in result.missing


def test_conditions_not_stated_in_the_ad_are_to_confirm_and_do_not_block():
    listing = LISTING | {"max_occupants": None, "pets_allowed": None, "min_income_ratio": None}
    result = check_eligibility(replace(GOOD, has_pets=True), listing)
    assert result.status == "eligible"
    assert result.to_confirm == ["max_occupants", "pets_allowed", "min_income_ratio"]


def test_nothing_to_ask_when_the_ad_allows_it():
    listing = LISTING | {"pets_allowed": True}
    profile = replace(GOOD, has_pets=None)
    assert check_eligibility(profile, listing).status == "eligible"
