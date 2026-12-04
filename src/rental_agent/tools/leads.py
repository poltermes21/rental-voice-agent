"""Store a caller's profile when they book, and let them look up their visits."""
import re
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from typing import Protocol

from rental_agent.tools.eligibility import LeadProfile
from rental_agent.tools.zones import normalize

NAME_SIMILARITY = 0.8  # names come from speech recognition


@dataclass
class SaveResult:
    status: str  # saved | invalid_phone | missing_name | no_consent | name_mismatch
    lead_id: str | None = None


class LeadRepository(Protocol):
    def find(self, phone: str) -> dict | None:
        """Row with lead_id and name."""

    def upsert(self, phone: str, name: str, email: str | None, profile: dict) -> str:
        """Create or update by phone, keeping stored values where the new one is None."""

    def upcoming_visits(self, lead_id: str) -> list[dict]: ...


def normalize_phone(text: str) -> str | None:
    """'612 34 56 78' -> '+34612345678'. None if it is not a plausible number."""
    digits = re.sub(r"[\s().-]", "", text)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if re.fullmatch(r"[6-9]\d{8}", digits):
        return "+34" + digits
    if digits.startswith("+34"):
        return digits if re.fullmatch(r"\+34[6-9]\d{8}", digits) else None
    return digits if re.fullmatch(r"\+\d{8,15}", digits) else None


def same_person(said: str, stored: str) -> bool:
    """The first name must match; surnames are often omitted."""
    a, b = normalize(said).split(), normalize(stored).split()
    return bool(a and b) and SequenceMatcher(None, a[0], b[0]).ratio() >= NAME_SIMILARITY


def save_lead(
    repo: LeadRepository,
    phone: str,
    name: str,
    profile: LeadProfile,
    consent: bool,
    email: str | None = None,
) -> SaveResult:
    """Call only once the caller has confirmed the number out loud."""
    number = normalize_phone(phone)
    if not number or not name.strip():
        return SaveResult("invalid_phone" if not number else "missing_name")
    if not consent:
        return SaveResult("no_consent")
    existing = repo.find(number)
    if existing and not same_person(name, existing["name"]):
        return SaveResult("name_mismatch")
    return SaveResult("saved", repo.upsert(number, name.strip(), email, asdict(profile)))


def my_visits(repo: LeadRepository, phone: str, name: str) -> dict | None:
    """Name and upcoming visits if phone and name match, else None. Never the rental profile."""
    number = normalize_phone(phone)
    lead = repo.find(number) if number else None
    if not lead or not same_person(name, lead["name"]):
        return None
    return {"name": lead["name"], "visits": repo.upcoming_visits(lead["lead_id"])}
