"""Text helpers shared by every document builder: cleaning, the token estimate, hashes."""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata

CHARS_PER_TOKEN = 4  # documented estimate until our tokenizer exists (Phase 2)
ESTIMATE_RULE = f"characters / {CHARS_PER_TOKEN}"

_MANY_BLANK_LINES = re.compile(r"\n{4,}")


def clean_text(text: str) -> str:
    """NFC-normalize, unify line endings, keep at most two blank lines in a row, trim."""
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    return _MANY_BLANK_LINES.sub("\n\n\n", text).strip()


def est_tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def text_sha1(text: str) -> bytes:
    """20-byte SHA-1 digest of the cleaned text (the dedupe key; stored as hex in outputs)."""
    return hashlib.sha1(text.encode("utf-8")).digest()


def fmt_tokens(tokens: int) -> str:
    for unit, size in (("B", 1e9), ("M", 1e6), ("k", 1e3)):
        if tokens >= size:
            return f"{tokens / size:.2f}{unit}"
    return str(tokens)
