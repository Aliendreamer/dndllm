"""`configs/5etools.yaml` loaded into frozen dataclasses; every error names the bad field (D2)."""

from __future__ import annotations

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
    whole,
)

BOOK_KINDS = ("core", "supplement", "setting", "adventure", "extra")
_TOP = {"source_dir", "out_dir", "seed", "val_fraction", "quiz_fraction", "max_tokens", "sources"}


@dataclass(frozen=True)
class SourceConfig:
    id: str  # the 5etools book or adventure id, e.g. "CoS"
    setting: str = ""  # Forgotten Realms, Ravenloft, … or Multiverse (open list)
    book_kind: str = ""
    title: str = ""  # header title; empty means the 5etools name
    skip: str = ""  # reason; a skipped source contributes no documents


@dataclass(frozen=True)
class FivetoolsConfig:
    source_dir: Path  # holds books.json, adventures.json, book/, adventure/
    out_dir: Path
    seed: int
    val_fraction: float
    quiz_fraction: float
    max_tokens: int  # a longer section is cut again at its titled entries
    sources: tuple[SourceConfig, ...]  # every 5etools book and adventure, in build order


def _source(raw: Any, i: int) -> SourceConfig:
    where = f"sources[{i}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be a mapping, got {raw!r}")
    source_id = text_field(raw, "id", where)
    where = f"sources[{i}] ({source_id})"
    if "skip" in raw:
        check_keys(raw, {"id", "skip"}, where)
        return SourceConfig(id=source_id, skip=text_field(raw, "skip", where))
    check_keys(raw, {"id", "setting", "book_kind", "title"}, where)
    kind = text_field(raw, "book_kind", where)
    if kind not in BOOK_KINDS:
        raise ConfigError(f"{where}.book_kind must be one of {', '.join(BOOK_KINDS)}, got {kind!r}")
    title = raw.get("title", "")
    if not isinstance(title, str):
        raise ConfigError(f"{where}.title must be text, got {title!r}")
    return SourceConfig(
        id=source_id,
        setting=text_field(raw, "setting", where),
        book_kind=kind,
        title=title.strip(),
    )


def _sources(raw: dict) -> tuple[SourceConfig, ...]:
    sources_raw = raw.get("sources")
    if not isinstance(sources_raw, list) or not sources_raw:
        raise ConfigError("sources must be a non-empty list")
    sources = tuple(_source(s, i) for i, s in enumerate(sources_raw))
    seen: set[str] = set()
    for source in sources:
        if source.id in seen:
            raise ConfigError(f"sources: {source.id} is listed twice")
        seen.add(source.id)
    return sources


def parse_config(raw: Any) -> FivetoolsConfig:
    if not isinstance(raw, dict):
        raise ConfigError("config: expected a mapping at the top level")
    check_keys(raw, _TOP, "config")
    return FivetoolsConfig(
        source_dir=Path(text_field(raw, "source_dir", "config")),
        out_dir=Path(text_field(raw, "out_dir", "config")),
        seed=seed(raw),
        val_fraction=fraction(raw, "val_fraction"),
        quiz_fraction=fraction(raw, "quiz_fraction"),
        max_tokens=whole(raw, "max_tokens", 1, 1_000_000),
        sources=_sources(raw),
    )


def load_config(path: Path | str) -> FivetoolsConfig:
    return parse_config(load_yaml(path))
