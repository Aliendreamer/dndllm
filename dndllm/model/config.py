"""A model config file (`configs/model/*.yaml`) loaded into a frozen dataclass."""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from dndllm.config_util import ConfigError, check_keys, load_yaml, whole

ROPE_THETA = 10_000.0  # default base of the rotary position frequencies; enough for a 2k context
NORM_EPS = 1e-6


@dataclass(frozen=True)
class ModelConfig:
    vocab_size: int
    context: int  # the most tokens the model sees at once
    layers: int
    width: int
    heads: int
    ff_width: int
    rope_theta: float = ROPE_THETA  # larger for longer contexts (long-context design D1)

    @property
    def head_width(self) -> int:
        return self.width // self.heads


def parse_config(raw: Any) -> ModelConfig:
    if not isinstance(raw, dict):
        raise ConfigError("config: expected a mapping at the top level")
    check_keys(raw, {f.name for f in fields(ModelConfig)}, "config")
    cfg = ModelConfig(
        **{f.name: whole(raw, f.name, 1) for f in fields(ModelConfig) if f.type == "int"},
        rope_theta=_rope_theta(raw.get("rope_theta", ROPE_THETA)),
    )
    if cfg.width % (2 * cfg.heads):
        raise ConfigError(
            f"width must be a multiple of twice the heads (2 × {cfg.heads}), got {cfg.width}"
        )
    return cfg


def _rope_theta(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or value <= 1:
        raise ConfigError(f"rope_theta must be a number above 1, got {value!r}")
    return float(value)


def load_config(path: Path | str) -> ModelConfig:
    return parse_config(load_yaml(path))
