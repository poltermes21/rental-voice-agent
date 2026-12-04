"""Match a spoken street name against the streets of the candidate listings."""
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from rental_agent.tools.zones import normalize, silent_h

FUZZY_CUTOFF = 0.7
FUZZY_MARGIN = 0.08  # names this close to the best one are also offered
MIN_FUZZY_CHARS = 4
MAX_GUESSES = 3

_TYPES = {
    "carrer", "calle", "avinguda", "avenida", "passeig", "paseo", "placa", "plaza", "ronda",
    "torrente", "rambla", "via", "passatge", "pasaje", "travessera", "travesia", "torrent", "carretera",
}
_ARTICLES = {"de", "del", "d", "la", "las", "les", "los", "els", "el", "l"}


@dataclass
class StreetMatch:
    streets: list[str]  # [] if nothing resembles it
    approximate: bool = False  # guessed by resemblance: confirm with the caller


def bare_name(street: str) -> str:
    """'Carrer de Verdi' -> 'verdi'."""
    words = normalize(street).split()
    rest = list(words)
    while rest and rest[0] in _TYPES | _ARTICLES:
        rest.pop(0)
    return " ".join(w for w in (rest or words) if w not in _ARTICLES)


# spellings that sound alike to a Spanish speaker, applied in order
_SOUNDS = (("ny", "n"), (r"c(?=[ei])", "s"), ("z", "s"), ("ss", "s"), ("v", "b"))


def _sound(name: str) -> str:
    key = silent_h(name)
    for pattern, replacement in _SOUNDS:
        key = re.sub(pattern, replacement, key)
    return key


def match_street(query: str, streets: list[str]) -> StreetMatch:
    wanted = bare_name(query)
    if not wanted:
        return StreetMatch([])
    names = {s: bare_name(s) for s in dict.fromkeys(streets)}

    exact = [s for s, name in names.items() if name == wanted]
    if exact:
        return StreetMatch(exact)
    words = set(wanted.split())
    contained = [s for s, name in names.items() if words <= set(name.split())]
    if contained:
        return StreetMatch(contained)

    same_sound = [s for s, name in names.items() if _sound(name) == _sound(wanted)]
    if same_sound:
        return StreetMatch(same_sound, approximate=True)
    if len(wanted) < MIN_FUZZY_CHARS:
        return StreetMatch([])

    def resemblance(name: str) -> float:
        # also against single words, for "Güell" said instead of "Eusebi Güell"
        parts = [name, *(w for w in name.split() if len(w) >= MIN_FUZZY_CHARS)]
        said = _sound(wanted)
        return max(SequenceMatcher(None, said, _sound(part)).ratio() for part in parts)

    ratios = sorted(((resemblance(n), s) for s, n in names.items()), key=lambda p: (-p[0], p[1]))
    if not ratios or ratios[0][0] < FUZZY_CUTOFF:
        return StreetMatch([])
    floor = max(FUZZY_CUTOFF, ratios[0][0] - FUZZY_MARGIN)
    guesses = [s for ratio, s in ratios if ratio >= floor][:MAX_GUESSES]
    return StreetMatch(guesses, approximate=True)
