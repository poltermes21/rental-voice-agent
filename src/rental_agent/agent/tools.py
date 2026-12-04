"""Run the model's tool calls, keeping in code what the model must not make up."""
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from rental_agent.tools.booking import AgencyCalendar
from rental_agent.tools.eligibility import LeadProfile, check_eligibility
from rental_agent.tools.find_alternatives import find_alternatives
from rental_agent.tools.find_listing import SearchRequest, find_listing
from rental_agent.tools.leads import my_visits
from rental_agent.tools.search_agency_docs import search_agency_docs

CONTRACT_TYPES = {"permanent", "temporary", "self_employed", "other"}
_WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
           "septiembre", "octubre", "noviembre", "diciembre")
_SUMMARY = ("listing_id", "status", "street", "neighborhood", "monthly_rent_eur", "area_m2",
            "bedrooms", "floor", "has_terrace", "has_lift", "title")


def spoken_date(when: date) -> str:
    return f"{_WEEKDAYS[when.weekday()]} {when.day} de {_MONTHS[when.month - 1]}"


class ToolError(Exception):
    """Told to the model so it can correct itself or ask the caller."""


@dataclass
class CallState:
    profile: LeadProfile = field(default_factory=LeadProfile)
    listing_id: str | None = None  # the flat being discussed
    known_listings: set[str] = field(default_factory=set)
    offered: dict[str, set[datetime]] = field(default_factory=dict)  # listing_id -> slots
    hold_id: str | None = None
    caller: tuple[str, str] | None = None  # phone, name
    visits: dict[str, str] = field(default_factory=dict)  # visit_id -> listing_id


class Toolbox:
    def __init__(self, listings, docs, leads, calendar: AgencyCalendar,
                 embed: Callable[[str], list[float]], timezone: str) -> None:
        self.listings = listings
        self.docs = docs
        self.leads = leads
        self.calendar = calendar
        self.embed = embed
        self.zone = ZoneInfo(timezone)
        self.state = CallState()

    def execute(self, name: str, args: dict) -> dict:
        handler = getattr(self, f"_tool_{name}", None)
        if handler is None:
            return {"error": f"unknown tool: {name}"}
        try:
            return _plain(handler(**args))
        except (ToolError, ValueError, TypeError) as error:
            return {"error": str(error)}

    def _current(self) -> str:
        if not self.state.listing_id:
            raise ToolError("no flat selected yet: call get_listing_details first")
        return self.state.listing_id

    def _slot(self, listing_id: str, start: str) -> datetime:
        when = datetime.fromisoformat(start)
        if when.tzinfo is None:
            when = when.replace(tzinfo=self.zone)
        if when not in self.state.offered.get(listing_id, set()):
            raise ToolError("that time was not offered: call get_availability and use one of them")
        return when

    def _time(self, when: datetime) -> dict:
        local = when.astimezone(self.zone)
        return {"start": local.isoformat(), "spoken": f"{spoken_date(local)} a las {local:%H:%M}"}

    def _eligibility(self) -> dict | None:
        if not self.state.listing_id:
            return None
        listing = self.listings.get_listing(self.state.listing_id)
        return asdict(check_eligibility(self.state.profile, listing))

    def _tool_find_listing(self, **args) -> dict:
        result = find_listing(SearchRequest(**args), self.listings, self.embed)
        self.state.known_listings.update(c["listing_id"] for c in result.candidates)
        return {
            **asdict(replace(result, candidates=[])),
            "candidates": [{k: c.get(k) for k in _SUMMARY} for c in result.candidates],
        }

    def _tool_get_listing_details(self, listing_id: str) -> dict:
        if listing_id not in self.state.known_listings:
            raise ToolError("unknown listing_id: use one returned by another tool")
        self.state.listing_id = listing_id
        return {"listing": self.listings.get_details(listing_id),
                "eligibility": self._eligibility()}

    def _tool_search_agency_docs(self, question: str) -> dict:
        passages = search_agency_docs(question, self.docs, self.embed)
        return {"passages": [{"section": p["section"], "content": p["content"]} for p in passages]}

    def _tool_update_profile(self, **changes) -> dict:
        if "move_in_date" in changes:
            changes["move_in_date"] = date.fromisoformat(changes["move_in_date"])
            if changes["move_in_date"] < self.calendar.now().astimezone(self.zone).date():
                raise ToolError("move_in_date is in the past: check the year")
        if "occupants" in changes and not 1 <= changes["occupants"] <= 20:
            raise ToolError("occupants out of range: ask again")
        if "contract_type" in changes and changes["contract_type"] not in CONTRACT_TYPES:
            raise ToolError("unknown contract_type")
        if "monthly_income_eur" in changes and not 0 <= changes["monthly_income_eur"] <= 100_000:
            raise ToolError("monthly income out of range: ask again")
        self.state.profile = replace(self.state.profile, **changes)
        return {"profile": asdict(self.state.profile), "eligibility": self._eligibility()}

    def _tool_find_alternatives(self, zone: str | None = None) -> dict:
        result = find_alternatives(self._current(), self.listings, self.state.profile, zone)
        self.state.known_listings.update(a.listing["listing_id"] for a in result.alternatives)
        return {
            "widened": result.widened,
            "unknown_zone": result.unknown_zone,
            "alternatives": [
                {**{k: a.listing.get(k) for k in _SUMMARY}, "eligibility": asdict(a.eligibility)}
                for a in result.alternatives
            ],
        }

    def _visit_listing(self, visit_id: str) -> str:
        if visit_id not in self.state.visits:
            raise ToolError("unknown visit_id: call my_visits first")
        return self.state.visits[visit_id]

    def _tool_get_availability(self, day: str | None = None, part: str | None = None,
                               visit_id: str | None = None) -> dict:
        listing_id = self._visit_listing(visit_id) if visit_id else self._current()
        found = self.calendar.get_availability(
            listing_id, date.fromisoformat(day) if day else None, part)
        self.state.offered.setdefault(listing_id, set()).update(found.slots)
        return {"status": found.status, "slots": [self._time(s) for s in found.slots]}

    def _booking(self, result) -> dict:
        reply = {"status": result.status}
        if result.visit_id:
            reply["visit_id"] = result.visit_id
        if result.starts_at:
            reply["time"] = self._time(result.starts_at)
        if result.eligibility:
            reply["eligibility"] = asdict(result.eligibility)
        return reply

    def _tool_hold_slot(self, start: str) -> dict:
        listing_id = self._current()
        when = self._slot(listing_id, start)
        result = self.calendar.hold_slot(
            listing_id, when, self.state.profile, replaces=self.state.hold_id)
        if result.status == "held":
            self.state.hold_id = result.visit_id
        return self._booking(result)

    def _tool_confirm_booking(self, phone: str, name: str, consent: bool,
                              email: str | None = None) -> dict:
        if not self.state.hold_id:
            raise ToolError("no time is held: call hold_slot first")
        result = self.calendar.confirm_booking(
            self.state.hold_id, phone, name, self.state.profile, consent is True, email)
        if result.status == "confirmed":
            visit = self.calendar.repo.get_visit(result.visit_id)
            self.state.visits[result.visit_id] = visit["listing_id"]
            self.state.caller = (phone, name)
            self.state.hold_id = None
        return self._booking(result)

    def _tool_my_visits(self, phone: str, name: str) -> dict:
        found = my_visits(self.leads, phone, name)
        if not found:
            return {"status": "not_found"}
        self.state.caller = (phone, name)
        visits = []
        for visit in found["visits"]:
            self.state.visits[visit["visit_id"]] = visit["listing_id"]
            self.state.known_listings.add(visit["listing_id"])
            visits.append({**visit, "starts_at": self._time(visit["starts_at"])})
        return {"status": "ok", "name": found["name"], "visits": visits}

    def _tool_cancel_visit(self, visit_id: str) -> dict:
        self._visit_listing(visit_id)
        return self._booking(self.calendar.cancel(visit_id, *self.state.caller))

    def _tool_reschedule_visit(self, visit_id: str, start: str) -> dict:
        listing_id = self._visit_listing(visit_id)
        when = self._slot(listing_id, start)
        result = self.calendar.reschedule(visit_id, when, *self.state.caller)
        if result.status == "rescheduled":
            self.state.visits[result.visit_id] = self.state.visits.pop(visit_id)
        return self._booking(result)


def _plain(value):
    """Make a tool result JSON serialisable."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value
