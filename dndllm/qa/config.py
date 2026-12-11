"""`configs/qa.yaml` loaded into a frozen dataclass; every error names the bad field."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dndllm.config_util import ConfigError, check_keys, load_yaml, seed, text_field, whole

INPUTS = ("dnd", "cosmere", "dnd_5etools")  # each input's document `source`, in load order

_TOP = {
    "dnd_config",
    "cosmere_config",
    "fivetools_config",
    "out_dir",
    "ollama_url",
    "model",
    "keep_alive",
    "seed",
    "tokens_per_pair",
    "min_pairs",
    "max_pairs",
    "pilot_sample",
    "mlflow_tracking_uri",
    "mlflow_experiment_id",
}


@dataclass(frozen=True)
class QAConfig:
    dnd_config: Path  # the D&D document build: its out_dir and its canonical entity files
    cosmere_config: Path  # the Cosmere document build: its out_dir
    fivetools_config: Path  # the 5etools document build: its out_dir
    out_dir: Path
    ollama_url: str  # no trailing slash
    model: str
    keep_alive: str  # how long Ollama keeps the model loaded after a request, e.g. "10m"
    seed: int
    tokens_per_pair: int  # one model pair per this many document tokens
    min_pairs: int
    max_pairs: int
    pilot_sample: int  # documents in a pilot run
    mlflow_tracking_uri: str | None = None  # the local MLflow server; None: no tracing
    mlflow_experiment_id: str | None = None


def _mlflow_settings(raw: dict) -> tuple[str | None, str | None]:
    """The server and the experiment to trace to: both, or neither."""
    keys = ("mlflow_tracking_uri", "mlflow_experiment_id")
    given = sum(k in raw for k in keys)
    if not given:
        return None, None
    if given == 1:
        raise ConfigError(f"set both {keys[0]} and {keys[1]}, or neither")
    uri, experiment = (text_field(raw, k, "config") for k in keys)
    if not uri.startswith(("http://", "https://")):
        raise ConfigError(
            f"config.mlflow_tracking_uri must start with http:// or https://, got {uri!r}"
        )
    return uri, experiment


def parse_config(raw: Any) -> QAConfig:
    if not isinstance(raw, dict):
        raise ConfigError("config: expected a mapping at the top level")
    check_keys(raw, _TOP, "config")
    url = text_field(raw, "ollama_url", "config").rstrip("/")
    if not url.startswith(("http://", "https://")):
        raise ConfigError(f"config.ollama_url must start with http:// or https://, got {url!r}")
    low, high = whole(raw, "min_pairs", 1), whole(raw, "max_pairs", 1)
    if high < low:
        raise ConfigError(f"max_pairs ({high}) must not be below min_pairs ({low})")
    mlflow_uri, mlflow_experiment = _mlflow_settings(raw)
    return QAConfig(
        dnd_config=Path(text_field(raw, "dnd_config", "config")),
        cosmere_config=Path(text_field(raw, "cosmere_config", "config")),
        fivetools_config=Path(text_field(raw, "fivetools_config", "config")),
        out_dir=Path(text_field(raw, "out_dir", "config")),
        ollama_url=url,
        model=text_field(raw, "model", "config"),
        keep_alive=text_field(raw, "keep_alive", "config"),
        seed=seed(raw),
        tokens_per_pair=whole(raw, "tokens_per_pair", 1),
        min_pairs=low,
        max_pairs=high,
        pilot_sample=whole(raw, "pilot_sample", 1),
        mlflow_tracking_uri=mlflow_uri,
        mlflow_experiment_id=mlflow_experiment,
    )


def load_config(path: Path | str) -> QAConfig:
    return parse_config(load_yaml(path))
