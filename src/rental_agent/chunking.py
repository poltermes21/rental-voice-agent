"""Structure-aware chunking: sections first, then size-based packing with overlap."""
import re
from dataclasses import dataclass
from functools import lru_cache

import tiktoken

TARGET_TOKENS = 300
MAX_UNIT_TOKENS = 400
OVERLAP_TOKENS = 50
MIN_CHUNK_TOKENS = 80

_ABBREVIATIONS = {"art.", "arts.", "no.", "mr.", "mrs.", "dr.", "e.g.", "i.e."}
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(¿¡])")


@dataclass
class Chunk:
    section: str | None
    text: str
    content: str  # title + section + text: what gets embedded


@dataclass
class _Unit:
    text: str
    tokens: int
    joiner: str  # separator placed before this unit when joined to the previous one


@lru_cache(maxsize=1)
def _encoding() -> tiktoken.Encoding:
    return tiktoken.get_encoding("cl100k_base")


def n_tokens(text: str) -> int:
    return len(_encoding().encode(text))


def split_sentences(text: str) -> list[str]:
    sentences: list[str] = []
    for piece in _SENTENCE_END.split(text.strip()):
        if sentences and sentences[-1].split()[-1].lower() in _ABBREVIATIONS:
            sentences[-1] += " " + piece
        else:
            sentences.append(piece)
    return [s for s in sentences if s]


def hard_split(text: str, max_tokens: int) -> list[str]:
    """Last resort for text with no usable sentence boundaries."""
    ids = _encoding().encode(text)
    return [_encoding().decode(ids[i : i + max_tokens]) for i in range(0, len(ids), max_tokens)]


def _make_units(text: str) -> list[_Unit]:
    units: list[_Unit] = []
    for para in re.split(r"\n\s*\n", text.strip()):
        para = re.sub(r"[ \t]+", " ", para).strip()
        if not para:
            continue
        if n_tokens(para) <= MAX_UNIT_TOKENS:
            units.append(_Unit(para, n_tokens(para), "\n\n"))
            continue
        for sentence in split_sentences(para):
            parts = [sentence]
            if n_tokens(sentence) > MAX_UNIT_TOKENS:
                parts = hard_split(sentence, MAX_UNIT_TOKENS)
            units.extend(_Unit(p, n_tokens(p), " ") for p in parts)
    return units


def _tail(units: list[_Unit]) -> list[_Unit]:
    """Trailing units (up to OVERLAP_TOKENS) repeated at the start of the next chunk."""
    picked: list[_Unit] = []
    total = 0
    for u in reversed(units):
        if total + u.tokens > OVERLAP_TOKENS:
            break
        picked.insert(0, u)
        total += u.tokens
    if not picked:
        last = split_sentences(units[-1].text)[-1]
        if n_tokens(last) <= OVERLAP_TOKENS:
            picked = [_Unit(last, n_tokens(last), " ")]
    return picked


def _join(units: list[_Unit]) -> str:
    return units[0].text + "".join(u.joiner + u.text for u in units[1:])


def chunk_text(text: str) -> list[str]:
    units = _make_units(text)
    if not units:
        return []
    chunks: list[tuple[list[_Unit], int]] = []  # (units, how many are overlap)
    current: list[_Unit] = []
    n_overlap = 0
    for u in units:
        new_tokens = sum(x.tokens for x in current[n_overlap:])
        total = sum(x.tokens for x in current)
        if new_tokens >= MIN_CHUNK_TOKENS and total + u.tokens > TARGET_TOKENS:
            chunks.append((current, n_overlap))
            current = _tail(current)
            n_overlap = len(current)
        current.append(u)
    if chunks and sum(x.tokens for x in current[n_overlap:]) < MIN_CHUNK_TOKENS:
        chunks[-1][0].extend(current[n_overlap:])  # merge a tiny final chunk into the previous
    else:
        chunks.append((current, n_overlap))
    return [_join(c) for c, _ in chunks]


def chunk_document(title: str, sections: list[tuple[str | None, str]]) -> list[Chunk]:
    chunks = []
    for heading, body in sections:
        for text in chunk_text(body):
            content = "\n".join(p for p in (title, heading, text) if p)
            chunks.append(Chunk(heading, text, content))
    return chunks
