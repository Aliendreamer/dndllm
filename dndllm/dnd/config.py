"""`configs/dnd.yaml` loaded into frozen dataclasses; every error names the bad field."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from dndllm.config_util import ConfigError, check_keys, seed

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


def _text(raw: dict, key: str, where: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where}.{key} is required (non-empty text)")
    return value.strip()


def _fraction(raw: dict, key: str) -> float:
    value = raw.get(key)
    if not isinstance(value, int | float) or isinstance(value, bool) or not 0 < value < 0.5:
        raise ConfigError(f"{key} must be a number between 0 and 0.5, got {value!r}")
    return float(value)


def _book(raw: Any, i: int) -> BookConfig:
    where = f"books[{i}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be a mapping, got {raw!r}")
    file = _text(raw, "file", where)
    where = f"books[{i}] ({file})"
    if "skip" in raw:
        check_keys(raw, {"file", "skip"}, where)
        return BookConfig(file=file, skip=_text(raw, "skip", where))
    check_keys(raw, {"file", "title", "setting", "book_kind"}, where)
    kind = _text(raw, "book_kind", where)
    if kind not in BOOK_KINDS:
        raise ConfigError(f"{where}.book_kind must be one of {', '.join(BOOK_KINDS)}, got {kind!r}")
    return BookConfig(
        file=file,
        title=_text(raw, "title", where),
        setting=_text(raw, "setting", where),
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
    val, quiz = _fraction(raw, "val_fraction"), _fraction(raw, "quiz_fraction")
    return DndConfig(
        source_dir=Path(_text(raw, "source_dir", "config")),
        out_dir=Path(_text(raw, "out_dir", "config")),
        seed=seed(raw),
        val_fraction=val,
        quiz_fraction=quiz,
        books=books,
    )


def load_config(path: Path | str) -> DndConfig:
    try:
        raw = yaml.safe_load(Path(path).read_text())
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: not valid YAML ({exc})") from exc
    return parse_config(raw)
