"""`configs/cosmere.yaml` loaded into frozen dataclasses; every error names the bad field."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dndllm.config_util import (
    ConfigError,
    check_keys,
    fraction,
    load_yaml,
    seed,
    text_field,
)

BOOK_KINDS = ("core", "setting", "adventure", "supplement", "magazine")
MAX_LEVEL = 4  # 1 chapter, 2 section, 3 subsection, 4 minor heading (kept inside a section)
_KEY = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_LISTS = ("skip_titles", "watermark_fonts", "logo_texts", "handwritten_fonts")
_TOP = {
    "source_dir",
    "out_dir",
    "seed",
    "val_fraction",
    "quiz_fraction",
    "headings",
    "cut_levels",
    "max_tokens",
    "books",
    *_LISTS,
}


@dataclass(frozen=True)
class HeadingRule:
    """A line at least `min_size` points tall (in a font containing `font`) is a heading."""

    level: int
    min_size: float
    font: str = ""


@dataclass(frozen=True)
class BookConfig:
    file: str  # path relative to source_dir
    key: str = ""  # short id used in document ids
    title: str = ""
    setting: str = ""  # Stormlight, Mistborn, … or "none" for general material (open list)
    book_kind: str = ""
    skip: str = ""  # reason; a skipped book contributes no documents


@dataclass(frozen=True)
class CosmereConfig:
    source_dir: Path
    out_dir: Path
    seed: int
    val_fraction: float
    quiz_fraction: float
    headings: tuple[HeadingRule, ...]  # largest first
    cut_levels: int  # headings at levels 1..cut_levels start a new section
    max_tokens: int  # a longer section is cut again at its minor headings
    skip_titles: tuple[str, ...]  # lowercase
    watermark_fonts: tuple[str, ...]
    logo_texts: tuple[str, ...]
    handwritten_fonts: tuple[str, ...]
    books: tuple[BookConfig, ...]


def _int(raw: dict, key: str, low: int, high: int) -> int:
    value = raw.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise ConfigError(f"{key} must be a whole number from {low} to {high}, got {value!r}")
    return value


def _strings(raw: dict, key: str) -> tuple[str, ...]:
    value = raw.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ConfigError(f"{key} must be a list of non-empty texts, got {value!r}")
    return tuple(v.strip() for v in value)


def _heading(raw: Any, i: int) -> HeadingRule:
    where = f"headings[{i}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be a mapping, got {raw!r}")
    check_keys(raw, {"level", "min_size", "font"}, where)
    level = raw.get("level")
    if not isinstance(level, int) or isinstance(level, bool) or not 1 <= level <= MAX_LEVEL:
        raise ConfigError(f"{where}.level must be 1 to {MAX_LEVEL}, got {level!r}")
    size = raw.get("min_size")
    if not isinstance(size, int | float) or isinstance(size, bool) or size <= 0:
        raise ConfigError(f"{where}.min_size must be a positive number, got {size!r}")
    font = raw.get("font", "")
    if not isinstance(font, str):
        raise ConfigError(f"{where}.font must be text, got {font!r}")
    return HeadingRule(level=level, min_size=float(size), font=font.strip())


def _book(raw: Any, i: int) -> BookConfig:
    where = f"books[{i}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be a mapping, got {raw!r}")
    file = text_field(raw, "file", where)
    where = f"books[{i}] ({file})"
    if "skip" in raw:
        check_keys(raw, {"file", "skip"}, where)
        return BookConfig(file=file, skip=text_field(raw, "skip", where))
    check_keys(raw, {"file", "key", "title", "setting", "book_kind"}, where)
    key = text_field(raw, "key", where)
    if not _KEY.match(key):
        raise ConfigError(f"{where}.key must be lowercase letters, digits and dashes, got {key!r}")
    kind = text_field(raw, "book_kind", where)
    if kind not in BOOK_KINDS:
        raise ConfigError(f"{where}.book_kind must be one of {', '.join(BOOK_KINDS)}, got {kind!r}")
    return BookConfig(
        file=file,
        key=key,
        title=text_field(raw, "title", where),
        setting=text_field(raw, "setting", where),
        book_kind=kind,
    )


def _books(raw: dict) -> tuple[BookConfig, ...]:
    books_raw = raw.get("books")
    if not isinstance(books_raw, list) or not books_raw:
        raise ConfigError("books must be a non-empty list")
    books = tuple(_book(b, i) for i, b in enumerate(books_raw))
    files: set[str] = set()
    keys: set[str] = set()
    for book in books:
        if book.file in files:
            raise ConfigError(f"books: {book.file} is listed twice")
        if book.key and book.key in keys:
            raise ConfigError(f"books: key {book.key} is used twice")
        files.add(book.file)
        keys.add(book.key)
    return books


def parse_config(raw: Any) -> CosmereConfig:
    if not isinstance(raw, dict):
        raise ConfigError("config: expected a mapping at the top level")
    check_keys(raw, _TOP, "config")
    headings_raw = raw.get("headings")
    if not isinstance(headings_raw, list) or not headings_raw:
        raise ConfigError("headings must be a non-empty list")
    headings = sorted(
        (_heading(h, i) for i, h in enumerate(headings_raw)),
        key=lambda h: (-h.min_size, h.level),
    )
    lists = {key: _strings(raw, key) for key in _LISTS}
    return CosmereConfig(
        source_dir=Path(text_field(raw, "source_dir", "config")),
        out_dir=Path(text_field(raw, "out_dir", "config")),
        seed=seed(raw),
        val_fraction=fraction(raw, "val_fraction"),
        quiz_fraction=fraction(raw, "quiz_fraction"),
        headings=tuple(headings),
        cut_levels=_int(raw, "cut_levels", 1, MAX_LEVEL - 1),
        max_tokens=_int(raw, "max_tokens", 1, 1_000_000),
        skip_titles=tuple(t.lower() for t in lists["skip_titles"]),
        watermark_fonts=lists["watermark_fonts"],
        logo_texts=lists["logo_texts"],
        handwritten_fonts=lists["handwritten_fonts"],
        books=_books(raw),
    )


def load_config(path: Path | str) -> CosmereConfig:
    return parse_config(load_yaml(path))
