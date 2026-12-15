"""Validation helpers shared by the YAML configs; every error names the bad field."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

SHARE_TOLERANCE = 1e-6  # how far a set of shares may stray from adding up to exactly 1


class ConfigError(ValueError):
    """A config is invalid; the message names the field."""


def check_keys(raw: dict, allowed: set[str], where: str) -> None:
    unknown = set(raw) - allowed
    if unknown:
        raise ConfigError(f"{where}: unknown field(s) {', '.join(sorted(unknown))}")


def seed(raw: dict) -> int:
    value = raw.get("seed", 0)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ConfigError(f"seed must be a whole number, got {value!r}")
    return value


def whole(raw: dict, key: str, low: int, high: int | None = None) -> int:
    """A whole number from `low` (to `high`, if given), not a bool."""
    value = raw.get(key)
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or value < low
        or (high is not None and value > high)
    ):
        bound = f"from {low} to {high}" if high is not None else f"of at least {low}"
        raise ConfigError(f"{key} must be a whole number {bound}, got {value!r}")
    return value


def text_field(raw: dict, key: str, where: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where}.{key} is required (non-empty text)")
    return value.strip()


def fraction(raw: dict, key: str) -> float:
    value = raw.get(key)
    if not isinstance(value, int | float) or isinstance(value, bool) or not 0 < value < 0.5:
        raise ConfigError(f"{key} must be a number between 0 and 0.5, got {value!r}")
    return float(value)


def share(raw: dict, key: str, *, zero: bool = False) -> float:
    """A share of a whole, at most 1; 0 only when `zero` says so."""
    value = raw.get(key)
    number = isinstance(value, int | float) and not isinstance(value, bool)
    if not number or not 0 <= value <= 1 or (value == 0 and not zero):
        bounds = "from 0 to 1" if zero else "over 0, at most 1"
        raise ConfigError(f"{key} must be a number {bounds}, got {value!r}")
    return float(value)


def load_yaml(path: Path | str) -> Any:
    try:
        return yaml.safe_load(Path(path).read_text())
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: not valid YAML ({exc})") from exc
