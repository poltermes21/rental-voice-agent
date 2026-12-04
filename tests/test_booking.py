import copy
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from rental_agent.tools.booking import AgencyCalendar, Settings, spread
from rental_agent.tools.eligibility import LeadProfile

MADRID = ZoneInfo("Europe/Madrid")
NOW = datetime(2030, 1, 7, 9, 0, tzinfo=MADRID)  # a Monday
LISTING = {
    "status": "available", "available_from": date(2030, 1, 1), "max_occupants": 3,
    "pets_allowed": True, "accepted_contract_types": ["permanent"], "min_income_ratio": 2,
    "monthly_rent_eur": 1000,
}
OK = LeadProfile(date(2030, 2, 1), 2, False, "permanent", 3000)


def at(day, hour, minute=0):
    return datetime(2030, 1, day, hour, minute, tzinfo=MADRID)


class FakeRepo:
    """Two agents, Monday to Friday 10:00-19:00."""

    def __init__(self):
        self.visits: dict[str, dict] = {}
        self.leads: dict[str, dict] = {}
        self.off: list = []
        self.clock = NOW

    @contextmanager
    def transaction(self):
        before = copy.deepcopy((self.visits, self.leads))
        try:
            yield
        except Exception:
            self.visits, self.leads = before
            raise

    def settings(self):
        return Settings("Europe/Madrid", 30, 120, 5)

    def shifts(self):
        return [(a, d, time(10), time(19)) for a in (1, 2) for d in range(1, 6)]

    def time_off(self, start, end):
        return self.off

    def _active(self, v):
        return v["status"] == "confirmed" or (v["status"] == "held" and v["expires"] > self.clock)

    def busy(self, start, end):
        return [(v["agent_id"], v["listing_id"], v["starts_at"], v["ends_at"])
                for v in self.visits.values() if self._active(v)]

    def expire_holds(self):
        for v in self.visits.values():
            if v["status"] == "held" and v["expires"] <= self.clock:
                v["status"] = "expired"

    def _clash(self, listing_id, agent_id, start, end, ignore=None):
        return any(
            v["status"] in ("held", "confirmed") and key != ignore
            and (v["agent_id"] == agent_id or v["listing_id"] == listing_id)
            and v["starts_at"] < end and start < v["ends_at"]
            for key, v in self.visits.items()
        )

    def _add(self, listing_id, agent_id, start, end, **extra):
        if self._clash(listing_id, agent_id, start, end):
            return None
        visit_id = f"v{len(self.visits)}"
        self.visits[visit_id] = {"listing_id": listing_id, "agent_id": agent_id,
                                 "starts_at": start, "ends_at": end, "lead_id": None, **extra}
        return visit_id

    def insert_hold(self, listing_id, agent_id, start, end, minutes):
        return self._add(listing_id, agent_id, start, end, status="held",
                         expires=self.clock + timedelta(minutes=minutes))

    def insert_confirmed(self, listing_id, agent_id, start, end, lead_id):
        visit_id = self._add(listing_id, agent_id, start, end, status="confirmed")
        if visit_id:
            self.visits[visit_id]["lead_id"] = lead_id
        return visit_id

    def get_visit(self, visit_id):
        return self.visits.get(visit_id)

    def confirm(self, visit_id, lead_id):
        v = self.visits[visit_id]
        if self._clash(v["listing_id"], v["agent_id"], v["starts_at"], v["ends_at"], visit_id):
            return False
        v.update(status="confirmed", lead_id=lead_id)
        return True

    def set_status(self, visit_id, status):
        self.visits[visit_id]["status"] = status

    # lead repository
    def find(self, phone):
        return self.leads.get(phone)

    def upsert(self, phone, name, email, profile):
        self.leads[phone] = {"lead_id": phone, "name": name}
        return phone


class Listings:
    def __init__(self, **changes):
        self.row = {**LISTING, **changes}

    def get_listing(self, listing_id):
        return self.row


@pytest.fixture
def repo():
    return FakeRepo()


def calendar(repo, **changes):
    return AgencyCalendar(repo, Listings(**changes), repo, now=lambda: repo.clock)


def book(cal, start, phone="612345678", name="Ana"):
    held = cal.hold_slot("A", start, OK)
    assert held.status == "held"
    return cal.confirm_booking(held.visit_id, phone, name, OK, consent=True)


def test_offers_three_slots_on_different_days_after_the_lead_time(repo):
    slots = calendar(repo).get_availability("A").slots
    assert slots == [at(7, 11), at(8, 10), at(9, 10)]


def test_filter_by_day_and_part_spreads_the_hours(repo):
    slots = calendar(repo).get_availability("A", day=date(2030, 1, 10), part="afternoon").slots
    assert slots == [at(10, 14), at(10, 16), at(10, 18)]


def test_no_weekend_shifts_and_nothing_beyond_the_horizon(repo):
    cal = calendar(repo)
    assert cal.get_availability("A", day=date(2030, 1, 12)).slots == []
    assert cal.get_availability("A", day=date(2030, 2, 1)).slots == []


def test_spread_fills_up_when_there_are_few_options():
    assert spread([at(7, 10), at(7, 10, 30)]) == [at(7, 10), at(7, 10, 30)]


def test_flat_not_available(repo):
    cal = calendar(repo, status="rented")
    assert cal.get_availability("A").status == "listing_not_available"
    assert cal.hold_slot("A", at(8, 10), OK).status == "listing_not_available"


def test_hold_is_refused_without_eligibility(repo):
    cal = calendar(repo)
    assert cal.hold_slot("A", at(8, 10), LeadProfile()).status == "missing_info"
    poor = LeadProfile(date(2030, 2, 1), 2, False, "permanent", 1000)
    assert cal.hold_slot("A", at(8, 10), poor).status == "not_eligible"
    assert repo.visits == {}


def test_same_flat_cannot_be_held_twice_and_off_grid_times_are_refused(repo):
    cal = calendar(repo)
    assert cal.hold_slot("A", at(8, 10), OK).status == "held"
    assert cal.hold_slot("A", at(8, 10), OK).status == "slot_taken"
    assert cal.hold_slot("A", at(8, 10, 15), OK).status == "slot_taken"
    assert cal.hold_slot("B", at(8, 10), OK).status == "held"  # the other agent


def test_agent_on_time_off_is_not_assigned(repo):
    repo.off = [(1, at(8, 0), at(9, 0))]
    held = calendar(repo).hold_slot("A", at(8, 10), OK)
    assert repo.visits[held.visit_id]["agent_id"] == 2


def test_expired_hold_is_confirmed_if_still_free(repo):
    cal = calendar(repo)
    held = cal.hold_slot("A", at(8, 10), OK)
    repo.clock += timedelta(minutes=10)
    assert cal.confirm_booking(held.visit_id, "612345678", "Ana", OK, True).status == "confirmed"


def test_expired_hold_taken_by_someone_else_stores_nothing(repo):
    cal = calendar(repo)
    first = cal.hold_slot("A", at(8, 10), OK)
    repo.clock += timedelta(minutes=10)
    assert cal.hold_slot("A", at(8, 10), OK).status == "held"
    result = cal.confirm_booking(first.visit_id, "612345678", "Ana", OK, True)
    assert result.status == "slot_taken"
    assert repo.leads == {}


def test_confirm_needs_consent(repo):
    cal = calendar(repo)
    held = cal.hold_slot("A", at(8, 10), OK)
    assert cal.confirm_booking(held.visit_id, "612345678", "Ana", OK, False).status == "no_consent"
    assert repo.visits[held.visit_id]["status"] == "held"


def test_cancel_needs_phone_and_name_and_frees_the_time(repo):
    cal = calendar(repo)
    visit = book(cal, at(8, 10))
    assert cal.cancel(visit.visit_id, "612345678", "Luis").status == "visit_not_found"
    assert cal.cancel(visit.visit_id, "612345678", "Ana").status == "cancelled"
    assert cal.hold_slot("A", at(8, 10), OK).status == "held"


def test_reschedule_keeps_the_old_visit_if_the_new_time_is_taken(repo):
    cal = calendar(repo)
    mine = book(cal, at(8, 10))
    book(cal, at(8, 12), "699999999", "Luis")
    assert cal.reschedule(mine.visit_id, at(8, 12), "612345678", "Ana").status == "slot_taken"
    assert repo.visits[mine.visit_id]["status"] == "confirmed"
    moved = cal.reschedule(mine.visit_id, at(8, 16), "612345678", "Ana")
    assert moved.status == "rescheduled"
    assert repo.visits[mine.visit_id]["status"] == "cancelled"


def test_a_new_hold_releases_the_previous_one(repo):
    cal = calendar(repo)
    first = cal.hold_slot("A", at(8, 10), OK)
    second = cal.hold_slot("A", at(8, 11), OK, replaces=first.visit_id)
    assert second.status == "held"
    assert repo.visits[first.visit_id]["status"] == "expired"


def test_the_previous_hold_is_kept_if_the_new_one_fails(repo):
    cal = calendar(repo)
    first = cal.hold_slot("A", at(8, 10), OK)
    failed = cal.hold_slot("A", at(8, 3), OK, replaces=first.visit_id)
    assert failed.status == "slot_taken"
    assert repo.visits[first.visit_id]["status"] == "held"
