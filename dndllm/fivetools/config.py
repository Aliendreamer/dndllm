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
EDITIONS = ("2014", "2024")
_TOP = {
    "source_dir",
    "out_dir",
    "seed",
    "val_fraction",
    "quiz_fraction",
    "max_tokens",
    "dnd_config",
    "sources",
    "entry_sources",
}


@dataclass(frozen=True)
class SourceConfig:
    id: str  # the 5etools book or adventure id, e.g. "CoS"
    setting: str = ""  # Forgotten Realms, Ravenloft, … or Multiverse (open list)
    book_kind: str = ""
    title: str = ""  # header title; empty means the 5etools name
    skip: str = ""  # reason; a skipped source contributes no documents


@dataclass(frozen=True)
class EntrySourceConfig:
    """A source named by bestiary, spell or item entries that is not a book or adventure id."""

    id: str  # e.g. "PSX", "MFF"
    alias: str = ""  # a listed source whose mapping it takes, e.g. "PS-X"
    setting: str = ""  # a source of its own: setting, title and edition
    title: str = ""
    edition: str = ""  # "2014" or "2024"
    skip: str = ""  # reason


@dataclass(frozen=True)
class FivetoolsConfig:
    source_dir: Path  # holds books.json, adventures.json, book/, adventure/
    out_dir: Path
    seed: int
    val_fraction: float
    quiz_fraction: float
    max_tokens: int  # a longer section is cut again at its titled entries
    dnd_config: Path  # the D&D build config, whose canonical entities entries are compared with
    sources: tuple[SourceConfig, ...]  # every 5etools book and adventure, in build order
    entry_sources: tuple[EntrySourceConfig, ...] = ()  # other sources that entries name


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


def _entry_source(raw: Any, i: int, listed: set[str]) -> EntrySourceConfig:
    where = f"entry_sources[{i}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be a mapping, got {raw!r}")
    source_id = text_field(raw, "id", where)
    where = f"entry_sources[{i}] ({source_id})"
    if source_id in listed:
        raise ConfigError(f"{where}: {source_id} is already listed")
    if "skip" in raw:
        check_keys(raw, {"id", "skip"}, where)
        return EntrySourceConfig(id=source_id, skip=text_field(raw, "skip", where))
    if "alias" in raw:
        check_keys(raw, {"id", "alias"}, where)
        alias = text_field(raw, "alias", where)
        if alias not in listed:
            raise ConfigError(f"{where}.alias must name a listed source, got {alias!r}")
        return EntrySourceConfig(id=source_id, alias=alias)
    if not raw.keys() - {"id"}:
        raise ConfigError(f"{where} needs an alias, a setting with title and edition, or a skip")
    check_keys(raw, {"id", "setting", "title", "edition"}, where)
    edition = text_field(raw, "edition", where)
    if edition not in EDITIONS:
        raise ConfigError(f"{where}.edition must be one of {', '.join(EDITIONS)}, got {edition!r}")
    return EntrySourceConfig(
        id=source_id,
        setting=text_field(raw, "setting", where),
        title=text_field(raw, "title", where),
        edition=edition,
    )


def _entry_sources(raw: dict, sources: tuple[SourceConfig, ...]) -> tuple[EntrySourceConfig, ...]:
    entries_raw = raw.get("entry_sources", [])
    if not isinstance(entries_raw, list):
        raise ConfigError("entry_sources must be a list")
    listed = {s.id for s in sources}
    entries = []
    for i, entry in enumerate(entries_raw):
        entries.append(_entry_source(entry, i, listed))
        listed.add(entries[-1].id)
    return tuple(entries)


def parse_config(raw: Any) -> FivetoolsConfig:
    if not isinstance(raw, dict):
        raise ConfigError("config: expected a mapping at the top level")
    check_keys(raw, _TOP, "config")
    sources = _sources(raw)
    return FivetoolsConfig(
        source_dir=Path(text_field(raw, "source_dir", "config")),
        out_dir=Path(text_field(raw, "out_dir", "config")),
        seed=seed(raw),
        val_fraction=fraction(raw, "val_fraction"),
        quiz_fraction=fraction(raw, "quiz_fraction"),
        max_tokens=whole(raw, "max_tokens", 1, 1_000_000),
        dnd_config=Path(text_field(raw, "dnd_config", "config")),
        sources=sources,
        entry_sources=_entry_sources(raw, sources),
    )


def load_config(path: Path | str) -> FivetoolsConfig:
    return parse_config(load_yaml(path))
