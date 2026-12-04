from datetime import date

import pytest

from rental_agent.tools.eligibility import LeadProfile
from rental_agent.tools.leads import my_visits, normalize_phone, save_lead


class FakeRepo:
    def __init__(self):
        self.leads: dict[str, dict] = {}

    def find(self, phone):
        return self.leads.get(phone)

    def upsert(self, phone, name, email, profile):
        lead = self.leads.setdefault(phone, {"lead_id": f"id-{len(self.leads)}"})
        lead.update({"name": name, **{k: v for k, v in profile.items() if v is not None}})
        return lead["lead_id"]

    def upcoming_visits(self, lead_id):
        return [{"listing_id": "BCN-0001"}]


PROFILE = LeadProfile(move_in_date=date(2027, 1, 15), occupants=2, monthly_income_eur=3200)


@pytest.mark.parametrize("said, expected", [
    ("612 34 56 78", "+34612345678"),
    ("+34 612-345-678", "+34612345678"),
    ("0033 612345678", "+33612345678"),
    ("12345", None),
    ("512345678", None),
    ("+34 61234", None),
])
def test_normalize_phone(said, expected):
    assert normalize_phone(said) == expected


def test_nothing_is_stored_without_consent_or_a_valid_phone():
    repo = FakeRepo()
    assert save_lead(repo, "612345678", "Ana", PROFILE, consent=False).status == "no_consent"
    assert save_lead(repo, "123", "Ana", PROFILE, consent=True).status == "invalid_phone"
    assert repo.leads == {}


def test_returning_caller_updates_the_same_record():
    repo = FakeRepo()
    first = save_lead(repo, "612345678", "Ana Pérez", PROFILE, consent=True)
    again = save_lead(repo, "+34612345678", "Ana", LeadProfile(occupants=3), consent=True)
    assert again.lead_id == first.lead_id
    assert repo.leads["+34612345678"]["occupants"] == 3
    assert repo.leads["+34612345678"]["monthly_income_eur"] == 3200


def test_another_name_cannot_overwrite_a_record():
    repo = FakeRepo()
    save_lead(repo, "612345678", "Ana", PROFILE, consent=True)
    assert save_lead(repo, "612345678", "Luis", PROFILE, consent=True).status == "name_mismatch"
    assert repo.leads["+34612345678"]["name"] == "Ana"


def test_visits_need_matching_name_and_never_return_the_profile():
    repo = FakeRepo()
    save_lead(repo, "612345678", "Marta Soler", PROFILE, consent=True)
    assert my_visits(repo, "612345678", "Luis") is None
    assert my_visits(repo, "699999999", "Marta") is None
    assert my_visits(repo, "612345678", "marta") == {
        "name": "Marta Soler", "visits": [{"listing_id": "BCN-0001"}],
    }
