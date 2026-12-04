"""Viewings: availability is computed (shifts - time off - visits), rules live here."""
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

from rental_agent.tools.eligibility import Eligibility, LeadProfile, check_eligibility
from rental_agent.tools.leads import LeadRepository, normalize_phone, same_person, save_lead

HORIZON_DAYS = 14
OFFERED_SLOTS = 3
AFTERNOON_FROM = time(14, 0)
SPREAD = timedelta(hours=2)


@dataclass(frozen=True)
class Settings:
    timezone: str
    visit_minutes: int
    min_lead_minutes: int
    hold_minutes: int


@dataclass
class Availability:
    status: str  # ok | listing_not_available
    slots: list[datetime] = field(default_factory=list)  # start times, agency local time


@dataclass
class BookingResult:
    # held | confirmed | cancelled | rescheduled
    # listing_not_available | not_eligible | missing_info | slot_taken | hold_not_found
    # invalid_phone | missing_name | no_consent | name_mismatch | visit_not_found
    status: str
    visit_id: str | None = None
    starts_at: datetime | None = None
    eligibility: Eligibility | None = None


class SlotTaken(Exception):
    pass


class BookingRepository(Protocol):
    def transaction(self) -> AbstractContextManager:
        """Everything inside is undone if an exception leaves the block."""

    def settings(self) -> Settings: ...

    def shifts(self) -> list[tuple[int, int, time, time]]:
        """(agent_id, ISO weekday, start, end) of active agents."""

    def time_off(self, start: datetime, end: datetime) -> list[tuple[int, datetime, datetime]]: ...

    def busy(self, start: datetime, end: datetime) -> list[tuple[int, str, datetime, datetime]]:
        """(agent_id, listing_id, start, end) of confirmed visits and unexpired holds."""

    def expire_holds(self) -> None: ...

    def insert_hold(self, listing_id: str, agent_id: int, start: datetime, end: datetime,
                    minutes: int) -> str | None:
        """Visit id, or None if it overlaps another visit."""

    def get_visit(self, visit_id: str) -> dict | None:
        """listing_id, agent_id, status, starts_at, ends_at, lead_id."""

    def confirm(self, visit_id: str, lead_id: str) -> bool:
        """Confirm a held or expired hold. False if someone else has the time now."""

    def set_status(self, visit_id: str, status: str) -> None: ...

    def insert_confirmed(self, listing_id: str, agent_id: int, start: datetime, end: datetime,
                         lead_id: str) -> str | None: ...


class CalendarProvider(Protocol):
    def get_availability(self, listing_id: str, day: date | None = None,
                         part: str | None = None) -> Availability: ...

    def hold_slot(self, listing_id: str, start: datetime, profile: LeadProfile,
                  replaces: str | None = None) -> BookingResult: ...

    def confirm_booking(self, visit_id: str, phone: str, name: str, profile: LeadProfile,
                        consent: bool, email: str | None = None) -> BookingResult: ...

    def cancel(self, visit_id: str, phone: str, name: str) -> BookingResult: ...

    def reschedule(self, visit_id: str, start: datetime, phone: str,
                   name: str) -> BookingResult: ...


def _overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


def free_slots(settings: Settings, shifts, time_off, busy, listing_id: str,
               now: datetime) -> dict[datetime, list[int]]:
    """Start time -> free agents (least busy that day first), within the booking window."""
    zone = ZoneInfo(settings.timezone)
    length = timedelta(minutes=settings.visit_minutes)
    earliest = now + timedelta(minutes=settings.min_lead_minutes)
    today = now.astimezone(zone).date()
    slots: dict[datetime, list[int]] = {}
    for offset in range(HORIZON_DAYS + 1):
        day = today + timedelta(days=offset)
        load: dict[int, int] = {}
        for agent, _, start, _ in busy:
            if start.astimezone(zone).date() == day:
                load[agent] = load.get(agent, 0) + 1
        for agent, weekday, opens, closes in shifts:
            if weekday != day.isoweekday():
                continue
            start = datetime.combine(day, opens, zone)
            while start + length <= datetime.combine(day, closes, zone):
                end = start + length
                taken = (
                    any(a == agent and _overlaps(start, end, s, e) for a, s, e in time_off)
                    or any((a == agent or flat == listing_id) and _overlaps(start, end, s, e)
                           for a, flat, s, e in busy)
                )
                if start >= earliest and not taken:
                    slots.setdefault(start, []).append(agent)
                start = end
        for start, agents in slots.items():
            if start.date() == day:
                agents.sort(key=lambda a: (load.get(a, 0), a))
    return dict(sorted(slots.items()))


def spread(starts: list[datetime], count: int = OFFERED_SLOTS) -> list[datetime]:
    """Pick options that differ: other days first, then at least two hours apart."""
    picked: list[datetime] = []
    for differs in (
        lambda s: all(s.date() != p.date() for p in picked),
        lambda s: all(abs(s - p) >= SPREAD for p in picked),
        lambda s: s not in picked,
    ):
        for start in starts:
            if len(picked) < count and differs(start):
                picked.append(start)
    return sorted(picked)


class AgencyCalendar:
    """CalendarProvider over the agency's own database."""

    def __init__(self, repo: BookingRepository, listings, leads: LeadRepository,
                 now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self.repo = repo
        self.listings = listings  # get_listing(listing_id) -> row | None
        self.leads = leads
        self.now = now

    def _available_listing(self, listing_id: str) -> dict | None:
        listing = self.listings.get_listing(listing_id)
        return listing if listing and listing["status"] == "available" else None

    def _slots(self, listing_id: str) -> tuple[Settings, dict[datetime, list[int]]]:
        settings, now = self.repo.settings(), self.now()
        until = now + timedelta(days=HORIZON_DAYS + 1)
        return settings, free_slots(settings, self.repo.shifts(), self.repo.time_off(now, until),
                                    self.repo.busy(now, until), listing_id, now)

    def get_availability(self, listing_id: str, day: date | None = None,
                         part: str | None = None) -> Availability:
        """part: "morning" or "afternoon"."""
        if not self._available_listing(listing_id):
            return Availability("listing_not_available")
        _, slots = self._slots(listing_id)
        starts = [
            s for s in slots
            if (day is None or s.date() == day)
            and (part is None or (s.time() >= AFTERNOON_FROM) == (part == "afternoon"))
        ]
        return Availability("ok", spread(starts))

    def hold_slot(self, listing_id: str, start: datetime, profile: LeadProfile,
                  replaces: str | None = None) -> BookingResult:
        """`start` must be timezone-aware. `replaces` is an earlier hold of the same caller,
        released only if the new one succeeds."""
        listing = self._available_listing(listing_id)
        if not listing:
            return BookingResult("listing_not_available")
        eligibility = check_eligibility(profile, listing)
        if eligibility.status != "eligible":
            return BookingResult(eligibility.status, eligibility=eligibility)
        try:
            with self.repo.transaction():
                self.repo.expire_holds()
                old = self.repo.get_visit(replaces) if replaces else None
                if old and old["status"] == "held":
                    self.repo.set_status(replaces, "expired")  # so it does not block the new time
                settings, slots = self._slots(listing_id)
                end = start + timedelta(minutes=settings.visit_minutes)
                for agent in slots.get(start, []):
                    visit_id = self.repo.insert_hold(listing_id, agent, start, end,
                                                     settings.hold_minutes)
                    if visit_id:
                        return BookingResult("held", visit_id, start, eligibility)
                raise SlotTaken
        except SlotTaken:
            return BookingResult("slot_taken")

    def confirm_booking(self, visit_id: str, phone: str, name: str, profile: LeadProfile,
                        consent: bool, email: str | None = None) -> BookingResult:
        """An expired hold is still confirmed if nobody has taken the time since."""
        visit = self.repo.get_visit(visit_id)
        if not visit or visit["status"] not in ("held", "expired"):
            return BookingResult("hold_not_found")
        listing = self._available_listing(visit["listing_id"])
        if not listing:
            return BookingResult("listing_not_available")
        eligibility = check_eligibility(profile, listing)
        if eligibility.status != "eligible":
            return BookingResult(eligibility.status, eligibility=eligibility)
        if visit["starts_at"] <= self.now():
            return BookingResult("slot_taken")
        try:
            with self.repo.transaction():  # no lead is stored if the visit cannot be confirmed
                self.repo.expire_holds()
                saved = save_lead(self.leads, phone, name, profile, consent, email)
                if saved.status != "saved":
                    return BookingResult(saved.status)
                if not self.repo.confirm(visit_id, saved.lead_id):
                    raise SlotTaken
        except SlotTaken:
            return BookingResult("slot_taken")
        return BookingResult("confirmed", visit_id, visit["starts_at"], eligibility)

    def _own_visit(self, visit_id: str, phone: str, name: str) -> dict | None:
        """The confirmed future visit, only if phone and name match its lead."""
        number = normalize_phone(phone)
        lead = self.leads.find(number) if number else None
        visit = self.repo.get_visit(visit_id)
        if (not lead or not visit or not same_person(name, lead["name"])
                or visit["lead_id"] != lead["lead_id"] or visit["status"] != "confirmed"
                or visit["starts_at"] <= self.now()):
            return None
        return visit

    def cancel(self, visit_id: str, phone: str, name: str) -> BookingResult:
        visit = self._own_visit(visit_id, phone, name)
        if not visit:
            return BookingResult("visit_not_found")
        with self.repo.transaction():
            self.repo.set_status(visit_id, "cancelled")
        return BookingResult("cancelled", visit_id, visit["starts_at"])

    def reschedule(self, visit_id: str, start: datetime, phone: str, name: str) -> BookingResult:
        """The old visit is kept if the new time cannot be booked."""
        visit = self._own_visit(visit_id, phone, name)
        if not visit:
            return BookingResult("visit_not_found")
        listing_id = visit["listing_id"]
        if not self._available_listing(listing_id):
            return BookingResult("listing_not_available")
        try:
            with self.repo.transaction():
                self.repo.expire_holds()
                self.repo.set_status(visit_id, "cancelled")  # so it does not block the new time
                settings, slots = self._slots(listing_id)
                end = start + timedelta(minutes=settings.visit_minutes)
                for agent in slots.get(start, []):
                    new_id = self.repo.insert_confirmed(listing_id, agent, start, end,
                                                        visit["lead_id"])
                    if new_id:
                        return BookingResult("rescheduled", new_id, start)
                raise SlotTaken
        except SlotTaken:
            return BookingResult("slot_taken")
