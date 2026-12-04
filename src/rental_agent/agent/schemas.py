"""Tool definitions the model sees (OpenAI function format)."""
from rental_agent.tools.find_listing import FEATURES

_FEATURE_LIST = {"type": "array", "items": {"type": "string", "enum": sorted(FEATURES)}}
_STRING = {"type": "string"}
_INTEGER = {"type": "integer"}
_BOOLEAN = {"type": "boolean"}


def _tool(name: str, description: str, properties: dict, required: tuple = ()) -> dict:
    return {"type": "function", "function": {
        "name": name,
        "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(required),
                       "additionalProperties": False},
    }}


TOOLS = [
    _tool(
        "find_listing",
        "Find flats from what the caller said. Fill in only what they actually said. "
        "mode 'identify': they are asking about an ad they saw. mode 'search': they are looking "
        "for any available flat.",
        {
            "mode": {"type": "string", "enum": ["identify", "search"]},
            "zone": _STRING,
            "zone_strict": {**_BOOLEAN, "description": "Only if they reject nearby areas."},
            "street": _STRING,
            "bedrooms": _INTEGER,
            "rent_around": {**_INTEGER, "description": "EUR per month."},
            "features": {**_FEATURE_LIST, "description": "Mentioned or preferred."},
            "required_features": {
                **_FEATURE_LIST,
                "description": "Only if the caller says it is a must. When in doubt use features.",
            },
            "description": {**_STRING, "description": "Anything else, in the caller's words."},
            "floor": _INTEGER,
            "area_m2": _INTEGER,
            "bathrooms": _INTEGER,
            "near_metro": _BOOLEAN,
            "near_center": _BOOLEAN,
            "new_building": _BOOLEAN,
        },
        ("mode",),
    ),
    _tool(
        "get_listing_details",
        "Full record of one flat returned by another tool. Also makes it the flat being "
        "discussed, which availability, eligibility and alternatives refer to.",
        {"listing_id": _STRING}, ("listing_id",),
    ),
    _tool(
        "search_agency_docs",
        "Passages from the agency documents: fees, deposit, documents, process, visits.",
        {"question": {**_STRING, "description": "In Spanish."}}, ("question",),
    ),
    _tool(
        "update_profile",
        "Record what the caller has explicitly said about themselves in this call. Send only the "
        "fields they stated: never assume, default or guess one (today is not a move-in date). "
        "If they have not said it, ask instead of calling. Returns whether they meet the "
        "conditions of the flat being discussed.",
        {
            "move_in_date": {**_STRING, "description": "YYYY-MM-DD"},
            "occupants": _INTEGER,
            "has_pets": _BOOLEAN,
            "contract_type": {
                "type": "string",
                "enum": ["permanent", "temporary", "self_employed", "other"],
            },
            "monthly_income_eur": {"type": "number", "description": "Net, whole household."},
        },
    ),
    _tool(
        "find_alternatives",
        "Available flats similar to the one being discussed.",
        {"zone": {**_STRING, "description": "Only if they ask for a different area."}},
    ),
    _tool(
        "get_availability",
        "Free viewing times for the flat being discussed.",
        {
            "day": {**_STRING, "description": "YYYY-MM-DD"},
            "part": {"type": "string", "enum": ["morning", "afternoon"]},
            "visit_id": {**_STRING, "description": "Only when moving an existing visit."},
        },
    ),
    _tool(
        "hold_slot",
        "Reserve for a few minutes one of the times returned by get_availability.",
        {"start": _STRING}, ("start",),
    ),
    _tool(
        "confirm_booking",
        "Book the held time. Only after the caller has confirmed the phone number read back to "
        "them and has agreed to their data being stored.",
        {"phone": _STRING, "name": _STRING, "consent": _BOOLEAN, "email": _STRING},
        ("phone", "name", "consent"),
    ),
    _tool(
        "my_visits",
        "The caller's upcoming visits. Needs their phone number and name.",
        {"phone": _STRING, "name": _STRING}, ("phone", "name"),
    ),
    _tool("cancel_visit", "Cancel a visit returned by my_visits.",
          {"visit_id": _STRING}, ("visit_id",)),
    _tool(
        "reschedule_visit",
        "Move a visit to a time returned by get_availability with that visit_id.",
        {"visit_id": _STRING, "start": _STRING}, ("visit_id", "start"),
    ),
]
