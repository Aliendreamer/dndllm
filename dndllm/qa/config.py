"""`configs/qa.yaml` loaded into a frozen dataclass; every error names the bad field."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dndllm.config_util import ConfigError, check_keys, load_yaml, seed, text_field

_TOP = {
    "dnd_config",
    "cosmere_config",
    "out_dir",
    "ollama_url",
    "model",
    "keep_alive",
    "seed",
    "tokens_per_pair",
    "min_pairs",
    "max_pairs",
    "pilot_sample",
}


@dataclass(frozen=True)
class QAConfig:
    dnd_config: Path  # the D&D document build: its out_dir and its canonical entity files
    cosmere_config: Path  # the Cosmere document build: its out_dir
    out_dir: Path
    ollama_url: str  # no trailing slash
    model: str
    keep_alive: str  # how long Ollama keeps the model loaded after a request, e.g. "10m"
    seed: int
    tokens_per_pair: int  # one model pair per this many document tokens
    min_pairs: int
    max_pairs: int
    pilot_sample: int  # documents in a pilot run


def _whole(raw: dict, key: str, low: int) -> int:
    value = raw.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or value < low:
        raise ConfigError(f"{key} must be a whole number of at least {low}, got {value!r}")
    return value


def parse_config(raw: Any) -> QAConfig:
    if not isinstance(raw, dict):
        raise ConfigError("config: expected a mapping at the top level")
    check_keys(raw, _TOP, "config")
    url = text_field(raw, "ollama_url", "config").rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise ConfigError(f"config.ollama_url must start with http:// or https://, got {url!r}")
    low, high = _whole(raw, "min_pairs", 1), _whole(raw, "max_pairs", 1)
    if high < low:
        raise ConfigError(f"max_pairs ({high}) must not be below min_pairs ({low})")
    return QAConfig(
        dnd_config=Path(text_field(raw, "dnd_config", "config")),
        cosmere_config=Path(text_field(raw, "cosmere_config", "config")),
        out_dir=Path(text_field(raw, "out_dir", "config")),
        ollama_url=url,
        model=text_field(raw, "model", "config"),
        keep_alive=text_field(raw, "keep_alive", "config"),
        seed=seed(raw),
        tokens_per_pair=_whole(raw, "tokens_per_pair", 1),
        min_pairs=low,
        max_pairs=high,
        pilot_sample=_whole(raw, "pilot_sample", 1),
    )


def load_config(path: Path | str) -> QAConfig:
    return parse_config(load_yaml(path))
