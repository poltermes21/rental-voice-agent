"""Resolve a spoken or typed place name to dataset neighbourhoods."""
import re
import unicodedata
from difflib import get_close_matches

FUZZY_CUTOFF = 0.75
MIN_FUZZY_CHARS = 4

_ARTICLES = {"el", "la", "les", "els", "l", "de", "d", "del", "i", "en"}
_FILLERS = {"in", "the", "near", "around", "area", "neighbourhood", "neighborhood", "district"}

# normalised spoken name -> dataset neighbourhood or district
ALIASES = {
    "gothic quarter": "El Gòtic",
    "gothic": "El Gòtic",
    "born": "Sant Pere - Santa Caterina i la Ribera",
    "ribera": "Sant Pere - Santa Caterina i la Ribera",
    "old town": "Ciutat Vella",
    "olympic village": "La Vila Olímpica del Poblenou",
}


def normalize(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.lower()).split())


def _key(name: str) -> str:
    """Normalised name without articles or filler words."""
    return " ".join(w for w in normalize(name).split() if w not in _ARTICLES | _FILLERS)


def resolve_zone(query: str, catalogue: dict[str, list[str]]) -> list[str]:
    """Return the neighbourhoods meant by `query` ([] if unknown).

    catalogue maps each district to its neighbourhoods.
    Order: alias, exact district, exact neighbourhood, all words contained, fuzzy.
    """
    spoken = " ".join(w for w in normalize(query).split() if w not in _FILLERS | {"el", "la"})
    query = ALIASES.get(spoken, query)
    wanted = _key(query)
    if not wanted:
        return []

    districts = {_key(d): ns for d, ns in catalogue.items()}
    neighbourhoods = {_key(n): n for ns in catalogue.values() for n in ns}

    if wanted in districts:
        return sorted(districts[wanted])
    if wanted in neighbourhoods:
        return [neighbourhoods[wanted]]

    words = set(wanted.split())
    found = {n for key, n in neighbourhoods.items() if words <= set(key.split())}
    for key, names in districts.items():
        if words <= set(key.split()):
            found.update(names)
    if found:
        return sorted(found)

    if len(wanted) < MIN_FUZZY_CHARS:
        return []
    close = get_close_matches(wanted, [*districts, *neighbourhoods], n=1, cutoff=FUZZY_CUTOFF)
    if not close:
        return []
    if close[0] in districts:
        return sorted(districts[close[0]])
    return [neighbourhoods[close[0]]]
