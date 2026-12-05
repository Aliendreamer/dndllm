"""Validation helpers shared by the YAML configs; every error names the bad field."""

from __future__ import annotations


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
