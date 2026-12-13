"""A training config file (`configs/train/*.yaml`) loaded into a frozen dataclass."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

from dndllm.config_util import (
    SHARE_TOLERANCE,
    ConfigError,
    check_keys,
    load_yaml,
    text_field,
    whole,
)
from dndllm.mlflow_util import mlflow_settings
from dndllm.model.config import ModelConfig
from dndllm.model.config import load_config as load_model_config


class TrainingError(RuntimeError):
    """Training cannot start or go on; the message says why."""


@dataclass(frozen=True)
class TrainConfig:
    model: ModelConfig
    run_dir: Path
    tokens_dir: Path
    tokenizer_dir: Path
    seed: int
    total_tokens: int
    batch_size: int  # windows on the GPU at once
    accumulate: int  # batches per step
    lr: float
    warmup_steps: int
    general: dict[str, float]  # source → its share of the general text
    game: tuple[str, ...]
    game_share: float
    checkpoint_minutes: int
    milestone_steps: int
    eval_steps: int
    eval_windows: int
    sample_prompts: tuple[str, ...] = ()  # continued by the model at every validation
    sample_tokens: int = 60
    mlflow_tracking_uri: str | None = None  # the local MLflow server; None: nothing is sent
    mlflow_experiment: str | None = None
    init_from: Path | None = None  # a checkpoint whose model weights a new run starts from

    @property
    def step_windows(self) -> int:
        return self.batch_size * self.accumulate

    @property
    def step_tokens(self) -> int:
        return self.step_windows * self.model.context

    @property
    def total_steps(self) -> int:
        return self.total_tokens // self.step_tokens

    @property
    def sources(self) -> tuple[str, ...]:
        return (*self.general, *self.game)

    def result_fields(self) -> dict[str, Any]:
        """What decides the trained weights: not where files are, how often to save, or
        what to show."""
        values = asdict(self)
        for name in FOLDERS + INTERVALS + SHOWN + ("init_from",):  # its file's hash is used
            del values[name]
        return {**values, "general": list(self.general.items()), "game": list(self.game)}


FOLDERS = ("run_dir", "tokens_dir", "tokenizer_dir")
INTERVALS = ("checkpoint_minutes", "milestone_steps", "eval_steps", "eval_windows")
SHOWN = ("sample_prompts", "sample_tokens", "mlflow_tracking_uri", "mlflow_experiment")


def _number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _model(raw: dict) -> ModelConfig:
    path = text_field(raw, "model", "config")
    try:
        return load_model_config(path)
    except FileNotFoundError as exc:
        raise ConfigError(f"model: no file {path}") from exc


def _general(value: Any) -> dict[str, float]:
    if (
        not isinstance(value, dict)
        or not all(_number(share) and share > 0 for share in value.values())
        or abs(sum(value.values()) - 1) > SHARE_TOLERANCE
    ):
        raise ConfigError(f"general must map sources to shares that add up to 1, got {value!r}")
    return {str(source): float(share) for source, share in value.items()}


def _game(value: Any, general: dict[str, float]) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"game must be a list of sources, got {value!r}")
    if len(set(value)) < len(value) or set(value) & set(general):
        raise ConfigError("game names a source twice, or one that general has too")
    return tuple(value)


def _prompts(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ConfigError(f"sample_prompts must be a list of texts, got {value!r}")
    return tuple(value)


def parse_config(raw: Any) -> TrainConfig:
    if not isinstance(raw, dict):
        raise ConfigError("config: expected a mapping at the top level")
    check_keys(raw, {f.name for f in fields(TrainConfig)}, "config")
    lr, game_share = raw.get("lr"), raw.get("game_share")
    if not _number(lr) or lr <= 0:
        raise ConfigError(f"lr must be a number over 0 (write 0.0006, not 6e-4), got {lr!r}")
    if not _number(game_share) or not 0 <= game_share <= 1:
        raise ConfigError(f"game_share must be a number from 0 to 1, got {game_share!r}")
    general = _general(raw.get("general"))
    counts = ("total_tokens", "batch_size", "accumulate", *INTERVALS)
    mlflow_uri, mlflow_experiment = mlflow_settings(raw, "mlflow_experiment")
    cfg = TrainConfig(
        model=_model(raw),
        **{name: Path(text_field(raw, name, "config")) for name in FOLDERS},
        seed=whole(raw, "seed", 0),
        lr=float(lr),
        warmup_steps=whole(raw, "warmup_steps", 0),
        general=general,
        game=_game(raw.get("game"), general),
        game_share=float(game_share),
        **{name: whole(raw, name, 1) for name in counts},
        sample_prompts=_prompts(raw.get("sample_prompts", [])),
        sample_tokens=whole({"sample_tokens": 60, **raw}, "sample_tokens", 1),
        mlflow_tracking_uri=mlflow_uri,
        mlflow_experiment=mlflow_experiment,
        init_from=Path(text_field(raw, "init_from", "config")) if "init_from" in raw else None,
    )
    if cfg.total_steps < 1:
        raise ConfigError(f"total_tokens must be at least one step's {cfg.step_tokens:,} tokens")
    if cfg.warmup_steps >= cfg.total_steps:
        raise ConfigError(f"warmup_steps must be fewer than the run's {cfg.total_steps:,} steps")
    return cfg


def load_config(path: Path | str) -> TrainConfig:
    return parse_config(load_yaml(path))
