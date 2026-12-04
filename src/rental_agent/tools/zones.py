"""Resolve a spoken or typed place name to dataset neighbourhoods."""
import re
import unicodedata
from dataclasses import dataclass
from difflib import get_close_matches

FUZZY_CUTOFF = 0.75
MIN_FUZZY_CHARS = 4

_ARTICLES = {"el", "la", "les", "els", "las", "los", "l", "de", "d", "del", "i", "en"}
_FILLERS = {"in", "the", "near", "around", "area", "neighbourhood", "neighborhood", "district"}

# normalised spoken name -> dataset neighbourhood or district
ALIASES = {
    "gothic quarter": "El Gòtic",
    "gothic": "El Gòtic",
    "born": "Sant Pere - Santa Caterina i la Ribera",
    "ribera": "Sant Pere - Santa Caterina i la Ribera",
    "old town": "Ciutat Vella",
    "olympic village": "La Vila Olímpica del Poblenou",
    "gotico": "El Gòtic",
    "barrio gotico": "El Gòtic",
    "casco antiguo": "Ciutat Vella",
    "villa olimpica": "La Vila Olímpica del Poblenou",
}


def normalize(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.lower()).split())


def _key(name: str) -> str:
    """Normalised name without articles or filler words."""
    return " ".join(w for w in normalize(name).split() if w not in _ARTICLES | _FILLERS)


@dataclass
class ZoneMatch:
    neighbourhoods: list[str]  # [] if unknown: ask the caller to repeat
    approximate: str | None = None  # name guessed by resemblance: confirm it with the caller


def _silent_h(key: str) -> str:
    return re.sub(r"\bh", "", key)


def match_zone(query: str, catalogue: dict[str, list[str]]) -> ZoneMatch:
    """Find the neighbourhoods meant by `query`.

    catalogue maps each district to its neighbourhoods.
    Order: alias, exact district, exact neighbourhood, all words contained (these are
    certain), then silent h and fuzzy (approximate).
    """
    spoken = " ".join(w for w in normalize(query).split() if w not in _FILLERS | {"el", "la"})
    wanted = _key(ALIASES.get(spoken, query))
    if not wanted:
        return ZoneMatch([])

    districts = {_key(d): (d, sorted(ns)) for d, ns in catalogue.items()}
    neighbourhoods = {_key(n): (n, [n]) for ns in catalogue.values() for n in ns}
    names = {**neighbourhoods, **districts}

    if wanted in names:
        return ZoneMatch(names[wanted][1])

    words = set(wanted.split())
    found = {n for key, (n, _) in neighbourhoods.items() if words <= set(key.split())}
    for key, (_, hoods) in districts.items():
        if words <= set(key.split()):
            found.update(hoods)
    if found:
        return ZoneMatch(sorted(found))

    if len(wanted) < MIN_FUZZY_CHARS:
        return ZoneMatch([])
    # also compare with each half of "A - B" names and with the aliases
    candidates = dict(names)
    for name, hoods in list(names.values()):
        for part in name.split(" - "):
            candidates.setdefault(_key(part), (part, hoods))
    for alias, target in ALIASES.items():
        if hit := names.get(_key(target)):
            candidates.setdefault(alias, (alias.title(), hit[1]))

    same_sound = [k for k in candidates if _silent_h(k) == _silent_h(wanted)]
    close = same_sound or get_close_matches(wanted, candidates, n=1, cutoff=FUZZY_CUTOFF)
    if not close:
        return ZoneMatch([])
    name, hoods = candidates[close[0]]
    return ZoneMatch(hoods, approximate=name)


def resolve_zone(query: str, catalogue: dict[str, list[str]]) -> list[str]:
    return match_zone(query, catalogue).neighbourhoods
