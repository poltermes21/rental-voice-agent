"""Extract title, sections and clean body text from text-based PDFs (no OCR)."""
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pymupdf

MARGIN_RATIO = 0.07          # outer page band where headers/footers live
MAX_MARGIN_LINE_CHARS = 100  # only short lines in the margin band are dropped
REPEAT_BAND_RATIO = 0.15     # repeated lines count only in this top/bottom band
REPEAT_MIN_PAGES = 3         # repeated-line rule needs at least this many pages
REPEAT_PAGE_SHARE = 0.6      # a short line on this share of pages is a running header/footer
HEADING_SIZE_RATIO = 1.12    # heading font size relative to the body size
MAX_HEADING_CHARS = 120

_BULLET = re.compile(r"^(?:[-•–*]|\d+[.)])\s+")
_SENTENCE_END = (".", "!", "?", ":", ";")


@dataclass
class ParsedDocument:
    title: str
    sections: list[tuple[str | None, str]]


@dataclass
class _Line:
    text: str
    size: float
    bold: bool


@dataclass
class _Block:
    lines: list[_Line]
    page: int


def _norm(text: str) -> str:
    return re.sub(r"\d+", "#", text.lower())


def _in_band(bbox: tuple, height: float, ratio: float) -> bool:
    return bbox[3] < height * ratio or bbox[1] > height * (1 - ratio)


def _repeated_lines(doc: pymupdf.Document) -> set[str]:
    if doc.page_count < REPEAT_MIN_PAGES:
        return set()
    pages_with: Counter = Counter()
    for page in doc:
        seen = {_norm("".join(s["text"] for s in ln["spans"]).strip())
                for b in page.get_text("dict")["blocks"] if b["type"] == 0 for ln in b["lines"]
                if _in_band(ln["bbox"], page.rect.height, REPEAT_BAND_RATIO)}
        pages_with.update(s for s in seen if 0 < len(s) < MAX_MARGIN_LINE_CHARS)
    return {s for s, n in pages_with.items() if n >= doc.page_count * REPEAT_PAGE_SHARE}


def _extract_blocks(doc: pymupdf.Document) -> list[_Block]:
    blocks = []
    repeated = _repeated_lines(doc)
    for page in doc:
        height = page.rect.height
        for raw in page.get_text("dict")["blocks"]:
            if raw["type"] != 0:
                continue
            lines = []
            for line in raw["lines"]:
                spans = [s for s in line["spans"] if s["text"].strip()]
                if not spans:
                    continue
                text = "".join(s["text"] for s in line["spans"]).strip()
                in_margin = _in_band(line["bbox"], height, MARGIN_RATIO)
                running = _in_band(line["bbox"], height, REPEAT_BAND_RATIO) and _norm(text) in repeated
                if running or (in_margin and len(text) < MAX_MARGIN_LINE_CHARS):
                    continue  # running header, footer or page number
                size = round(max(s["size"] for s in spans), 1)
                bold = all(s["flags"] & 16 or "bold" in s["font"].lower() for s in spans)
                lines.append(_Line(text, size, bold))
            if lines:
                blocks.append(_Block(lines, page.number))
    return blocks


def _body_size(blocks: list[_Block]) -> float:
    weight: Counter = Counter()
    for b in blocks:
        for ln in b.lines:
            weight[ln.size] += len(ln.text)
    return weight.most_common(1)[0][0]


def _is_heading(block: _Block, body_size: float) -> bool:
    text = " ".join(ln.text for ln in block.lines)
    if len(text) > MAX_HEADING_CHARS:
        return False
    if all(ln.size >= body_size * HEADING_SIZE_RATIO for ln in block.lines):
        return True
    return all(ln.bold for ln in block.lines) and not text.endswith(_SENTENCE_END)


def _block_text(lines: list[_Line]) -> str:
    out = ""
    for ln in lines:
        if not out:
            out = ln.text
        elif _BULLET.match(ln.text):
            out += "\n" + ln.text
        elif out.endswith("-") and ln.text[:1].islower():
            out = out[:-1] + ln.text  # word hyphenated by the line wrap
        else:
            out += " " + ln.text
    return out


def load_pdf(path: Path) -> ParsedDocument:
    with pymupdf.open(path) as doc:
        blocks = _extract_blocks(doc)
        meta_title = (doc.metadata or {}).get("title") or ""
    if not blocks:
        raise ValueError(f"{path.name}: no extractable text (scanned PDF? OCR is not supported)")

    body = _body_size(blocks)
    headings = [b for b in blocks if _is_heading(b, body)]

    title = meta_title.strip() or path.stem.replace("_", " ").title()
    title_block = None
    if headings:
        sizes = [h.lines[0].size for h in headings]
        top = max(sizes)
        if sizes.count(top) == 1 and len(set(sizes)) > 1 and headings[0].lines[0].size == top:
            title_block = headings[0]
            title = _block_text(title_block.lines)

    sections: list[tuple[str | None, list[tuple[str, int]]]] = [(None, [])]
    for b in blocks:
        if b is title_block:
            continue
        if b in headings:
            sections.append((_block_text(b.lines), []))
            continue
        paragraphs = sections[-1][1]
        text = _block_text(b.lines)
        if paragraphs and paragraphs[-1][1] != b.page and not paragraphs[-1][0].endswith(_SENTENCE_END) \
                and text[:1].islower():
            paragraphs[-1] = (paragraphs[-1][0] + " " + text, b.page)  # paragraph split across pages
        else:
            paragraphs.append((text, b.page))

    result = [(h, "\n\n".join(p for p, _ in paras)) for h, paras in sections if paras]
    return ParsedDocument(title, result)
