"""Corpus config: `configs/corpus.yaml` loaded into frozen dataclasses and validated.

Validation runs before anything touches the network, and every error names the bad field.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import yaml

from dndllm.corpus.sources import SOURCE_KINDS

SHARE_TOLERANCE = 1e-6
REVISION = re.compile(r"[0-9a-f]{40}")  # pinned commit, never a branch like "main"


class ConfigError(ValueError):
    """The corpus config is invalid; the message names the field."""


@dataclass(frozen=True)
class StreamConfig:
    path: str  # folder of parquet files inside the dataset repo
    weight: float


@dataclass(frozen=True)
class SourceConfig:
    name: str
    repo: str
    revision: str
    share: float
    streams: dict[str, StreamConfig]
    death_year_cutoff: int | None = None  # gutenberg only
    locc_prefixes: tuple[str, ...] = ()  # gutenberg only


@dataclass(frozen=True)
class CorpusConfig:
    out_dir: Path
    target_tokens: int
    val_tokens: int
    shard_tokens: int
    seed: int
    min_chars: int
    sources: dict[str, SourceConfig]

    def source_target(self, name: str) -> int:
        """Training-token target of one source: its share of the total."""
        return round(self.target_tokens * self.sources[name].share)


def _check_keys(raw: dict, allowed: set[str], where: str) -> None:
    unknown = set(raw) - allowed
    if unknown:
        raise ConfigError(f"{where}: unknown field(s) {', '.join(sorted(unknown))}")


def _require(raw: dict, key: str, where: str) -> Any:
    if raw.get(key) in (None, ""):
        raise ConfigError(f"{where}.{key} is required")
    return raw[key]


def _mapping(value: Any, where: str) -> dict:
    if not isinstance(value, dict):
        raise ConfigError(f"{where} must be a mapping, got {value!r}")
    return value


def _positive(value: Any, where: str) -> Any:
    if not isinstance(value, int | float) or isinstance(value, bool) or value <= 0:
        raise ConfigError(f"{where} must be a positive number, got {value!r}")
    return value


def _positive_int(value: Any, where: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ConfigError(f"{where} must be a positive whole number, got {value!r}")
    return value


def _source(name: str, raw: Any) -> SourceConfig:
    if name not in SOURCE_KINDS:
        raise ConfigError(f"sources.{name}: unknown source (known: {', '.join(SOURCE_KINDS)})")
    where = f"sources.{name}"
    raw = _mapping(raw, where)
    _check_keys(raw, {f.name for f in fields(SourceConfig)} - {"name"}, where)
    streams = {}
    for stream, s in _mapping(_require(raw, "streams", where), f"{where}.streams").items():
        at = f"{where}.streams.{stream}"
        s = _mapping(s, at)
        _check_keys(s, {"path", "weight"}, at)
        streams[stream] = StreamConfig(
            path=str(_require(s, "path", at)), weight=_positive(s.get("weight"), f"{at}.weight")
        )
    revision = str(_require(raw, "revision", where))
    if not REVISION.fullmatch(revision):
        raise ConfigError(
            f"{where}.revision must be a full 40-character commit SHA, got {revision!r}"
        )
    if name == "gutenberg":
        cutoff = _positive_int(
            _require(raw, "death_year_cutoff", where), f"{where}.death_year_cutoff"
        )
        prefixes = _require(raw, "locc_prefixes", where)
        if not isinstance(prefixes, list) or not all(isinstance(p, str) and p for p in prefixes):
            raise ConfigError(f"{where}.locc_prefixes must be a list of codes, got {prefixes!r}")
        prefixes = tuple(prefixes)
    else:
        cutoff, prefixes = None, ()
    return SourceConfig(
        name=name,
        repo=str(_require(raw, "repo", where)),
        revision=revision,
        share=_positive(_require(raw, "share", where), f"{where}.share"),
        streams=streams,
        death_year_cutoff=cutoff,
        locc_prefixes=prefixes,
    )


def load_config(path: Path | str) -> CorpusConfig:
    try:
        raw = yaml.safe_load(Path(path).read_text()) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: not valid YAML ({exc})") from exc
    return parse_config(raw)


def parse_config(raw: dict) -> CorpusConfig:
    if not isinstance(raw, dict):
        raise ConfigError("config: expected a mapping at the top level")
    _check_keys(raw, {f.name for f in fields(CorpusConfig)}, "config")
    sources_raw = _mapping(_require(raw, "sources", "config"), "sources")
    sources = {name: _source(name, s) for name, s in sources_raw.items()}
    total = sum(s.share for s in sources.values())
    if abs(total - 1) > SHARE_TOLERANCE:
        raise ConfigError(f"sources.*.share must add up to 1, got {total:.6f}")
    sizes = {
        key: _positive_int(_require(raw, key, "config"), key)
        for key in ("target_tokens", "val_tokens", "shard_tokens", "min_chars")
    }
    seed = raw.get("seed", 0)
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ConfigError(f"seed must be a whole number, got {seed!r}")
    return CorpusConfig(
        out_dir=Path(str(_require(raw, "out_dir", "config"))),
        seed=seed,
        sources=sources,
        **sizes,
    )
