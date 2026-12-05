"""Text cleaning, the token estimate, dedupe hashes, and the Gutenberg filters."""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from enum import Enum

CHARS_PER_TOKEN = 4  # documented estimate until our tokenizer exists (Phase 2)


class Drop(Enum):
    """Why a document was not stored; counted per reason in the build state."""

    EMPTY = "empty"
    TOO_SHORT = "too_short"
    DUPLICATE = "duplicate"
    NOT_ENGLISH = "not_english"
    NOT_FICTION = "not_fiction"
    AUTHOR_NOT_PD = "author_not_public_domain"
    BAD_METADATA = "bad_metadata"


_MANY_BLANK_LINES = re.compile(r"\n{4,}")


def clean_text(text: str) -> str:
    """NFC-normalize, unify line endings, keep at most two blank lines in a row, trim."""
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    return _MANY_BLANK_LINES.sub("\n\n\n", text).strip()


def est_tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def text_sha1(text: str) -> bytes:
    """20-byte SHA-1 digest of the cleaned text (the dedupe key; stored as hex in shards)."""
    return hashlib.sha1(text.encode("utf-8")).digest()


# One lifespan per author: "1859-1930", "1564?-1616", "70 BCE-19 BCE", "1950-" (no death year).
_ROLE = re.compile(r"\s*\[[^\]]*\]\s*$")  # "[Translator]", "[Illustrator]"…
_LIFESPAN = re.compile(r"(\d{1,4})\??(\s*BCE)?\s*-\s*(?:(\d{1,4})\??(\s*BCE)?)?")


def _field(meta: dict, key: str) -> str:
    """Metadata as text, whatever shape it arrived in (str, list, number, missing)."""
    value = meta.get(key)
    if isinstance(value, list | tuple):
        return "; ".join(str(v) for v in value)
    return "" if value is None else str(value)


def _authors_public_domain(authors: str, cutoff: int) -> bool:
    """True only if every listed person (authors, translators, illustrators…) has a known death
    year at or before `cutoff`. Gutenberg separates people with "; "."""
    people = [p.strip() for p in authors.split(";") if p.strip()]
    if not people:
        return False
    for person in people:
        person = _ROLE.sub("", person)
        lifespans = list(_LIFESPAN.finditer(person))
        # exactly one lifespan, closing the entry: nothing undated may hide before or after it
        if len(lifespans) != 1 or lifespans[0].end() != len(person.rstrip()):
            return False
        _, _, death, death_bce = lifespans[0].groups()
        if not death or (not death_bce and int(death) > cutoff):
            return False
    return True


def gutenberg_keep(metadata: str, cutoff: int, locc_prefixes: tuple[str, ...]) -> Drop | None:
    """None if the book is public-domain English fiction, else the reason to drop it."""
    try:
        meta = json.loads(metadata)
    except (TypeError, ValueError):
        return Drop.BAD_METADATA
    if not isinstance(meta, dict):
        return Drop.BAD_METADATA
    if (_field(meta, "language") or "en").strip().lower() != "en":
        return Drop.NOT_ENGLISH
    loccs = [c.strip() for c in _field(meta, "locc").split(";")]
    genre = f"{_field(meta, 'subjects')} {_field(meta, 'bookshelves')}".lower()
    if not any(c.startswith(locc_prefixes) for c in loccs if c) and "fiction" not in genre:
        return Drop.NOT_FICTION
    if not _authors_public_domain(_field(meta, "authors"), cutoff):
        return Drop.AUTHOR_NOT_PD
    return None


_START = re.compile(
    r"^(?:\*{3}\s*START OF (?:THE|THIS) PROJECT GUTENBERG|\*END\*THE SMALL PRINT).*$", re.M | re.I
)
_END = re.compile(
    r"^\*{3}\s*(?:END OF (?:THE|THIS) PROJECT GUTENBERG|START: FULL LICENSE).*$", re.M | re.I
)
_PARAGRAPH_BREAK = re.compile(r"\n[ \t]*\n+")
_NEWLINE_RUN = re.compile(r"\n+")


def gutenberg_text(raw: str) -> str:
    """Book body only: cut at the Gutenberg START/END markers, then join hard-wrapped lines."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    if start := _START.search(text):
        text = text[start.end() :]
    if end := _END.search(text):
        text = text[: end.start()]
    if _double_spaced(text):  # a blank line is a wrap here; two blank lines end a paragraph
        text = re.sub(r"\n[ \t]*\n(?![ \t]*\n)", "\n", text)
    paragraphs = (
        " ".join(line.strip() for line in p.splitlines()) for p in _PARAGRAPH_BREAK.split(text)
    )
    return clean_text("\n\n".join(p for p in paragraphs if p))


def _double_spaced(text: str) -> bool:
    """True when most line breaks are followed by exactly one blank line (2/3 of this dataset)."""
    runs = [len(m.group(0)) for m in _NEWLINE_RUN.finditer(text)]
    return bool(runs) and sum(r == 2 for r in runs) > len(runs) / 2
