"""`configs/dnd.yaml` loaded into frozen dataclasses; every error names the bad field."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dndllm.config_util import ConfigError, check_keys, fraction, load_yaml, seed, text_field

BOOK_KINDS = ("core", "supplement", "setting")
_TOP = {"source_dir", "out_dir", "seed", "val_fraction", "quiz_fraction", "books"}


@dataclass(frozen=True)
class BookConfig:
    file: str
    title: str = ""
    setting: str = ""
    book_kind: str = ""
    skip: str = ""  # reason; a skipped book contributes no documents


@dataclass(frozen=True)
class DndConfig:
    source_dir: Path
    out_dir: Path
    seed: int
    val_fraction: float
    quiz_fraction: float
    books: tuple[BookConfig, ...]


def _book(raw: Any, i: int) -> BookConfig:
    where = f"books[{i}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be a mapping, got {raw!r}")
    file = text_field(raw, "file", where)
    where = f"books[{i}] ({file})"
    if "skip" in raw:
        check_keys(raw, {"file", "skip"}, where)
        return BookConfig(file=file, skip=text_field(raw, "skip", where))
    check_keys(raw, {"file", "title", "setting", "book_kind"}, where)
    kind = text_field(raw, "book_kind", where)
    if kind not in BOOK_KINDS:
        raise ConfigError(f"{where}.book_kind must be one of {', '.join(BOOK_KINDS)}, got {kind!r}")
    return BookConfig(
        file=file,
        title=text_field(raw, "title", where),
        setting=text_field(raw, "setting", where),
        book_kind=kind,
    )


def parse_config(raw: Any) -> DndConfig:
    if not isinstance(raw, dict):
        raise ConfigError("config: expected a mapping at the top level")
    check_keys(raw, _TOP, "config")
    books_raw = raw.get("books")
    if not isinstance(books_raw, list) or not books_raw:
        raise ConfigError("books must be a non-empty list")
    books = tuple(_book(b, i) for i, b in enumerate(books_raw))
    seen: set[str] = set()
    for book in books:
        if book.file in seen:
            raise ConfigError(f"books: {book.file} is listed twice")
        seen.add(book.file)
    val, quiz = fraction(raw, "val_fraction"), fraction(raw, "quiz_fraction")
    return DndConfig(
        source_dir=Path(text_field(raw, "source_dir", "config")),
        out_dir=Path(text_field(raw, "out_dir", "config")),
        seed=seed(raw),
        val_fraction=val,
        quiz_fraction=quiz,
        books=books,
    )


def load_config(path: Path | str) -> DndConfig:
    return parse_config(load_yaml(path))
