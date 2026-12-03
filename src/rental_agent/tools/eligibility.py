"""Deterministic eligibility rules. Only solvency and rental conditions, never personal traits."""
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date


@dataclass
class LeadProfile:
    """What the applicant has told us so far. None means not asked or not answered."""

    move_in_date: date | None = None
    occupants: int | None = None
    has_pets: bool | None = None
    contract_type: str | None = None  # permanent | temporary | self_employed | other
    monthly_income_eur: float | None = None


@dataclass
class Eligibility:
    status: str  # eligible | not_eligible | missing_info
    reasons: list[str] = field(default_factory=list)  # why not eligible
    missing: list[str] = field(default_factory=list)  # profile fields still to ask, in order
    to_confirm: list[str] = field(default_factory=list)  # conditions the ad does not state


def check_eligibility(profile: LeadProfile, listing: Mapping) -> Eligibility:
    """Checks run in qualification order: quick knockouts first, income last."""
    reasons: list[str] = []
    missing: list[str] = []
    to_confirm: list[str] = []

    if profile.move_in_date is None:
        missing.append("move_in_date")
    elif profile.move_in_date < listing["available_from"]:
        reasons.append(f"available only from {listing['available_from'].isoformat()}")

    max_occupants = listing["max_occupants"]
    if max_occupants is None:
        to_confirm.append("max_occupants")
    elif profile.occupants is None:
        missing.append("occupants")
    elif profile.occupants > max_occupants:
        reasons.append(f"maximum {max_occupants} occupants")

    # Smoking is not a condition: smoking_allowed only says whether one may smoke indoors.
    if profile.has_pets is not False and listing["pets_allowed"] is not True:
        if listing["pets_allowed"] is None:
            to_confirm.append("pets_allowed")
        elif profile.has_pets is None:
            missing.append("has_pets")
        else:
            reasons.append("pets are not allowed")

    accepted = listing["accepted_contract_types"]
    if profile.contract_type is None:
        missing.append("contract_type")
    elif profile.contract_type not in accepted:
        reasons.append(f"accepted contract types: {', '.join(accepted)}")

    ratio = listing["min_income_ratio"]
    if ratio is None:
        to_confirm.append("min_income_ratio")
    elif profile.monthly_income_eur is None:
        missing.append("monthly_income_eur")
    else:
        required = float(ratio) * listing["monthly_rent_eur"]
        if profile.monthly_income_eur < required:
            reasons.append(f"monthly income of at least {required:.0f} EUR is required")

    if reasons:
        status = "not_eligible"
    elif missing:
        status = "missing_info"
    else:
        status = "eligible"
    return Eligibility(status, reasons, missing, to_confirm)
