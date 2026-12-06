"""Tokenizer config: `configs/tokenizer.yaml` loaded into a frozen dataclass and validated.

Validation runs before any text is read, and every error names the bad field.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from dndllm.config_util import SHARE_TOLERANCE, ConfigError, check_keys, load_yaml, seed, whole
from dndllm.corpus.sources import SOURCE_KINDS
from dndllm.tokens.index import MAX_VOCAB

# Each domain source and the command that builds its documents.
DOMAIN_BUILD = {
    "dnd": "dndllm dnd build",
    "dnd_5etools": "dndllm 5etools build",
    "cosmere": "dndllm cosmere build",
}
SPECIAL_TOKENS = ("<|endoftext|>", "<|im_start|>", "<|im_end|>")
MIN_VOCAB = 256 + len(SPECIAL_TOKENS)  # the byte alphabet plus the reserved markers
MAX_DOMAIN_WEIGHT = 0.5


@dataclass(frozen=True)
class TokenizerConfig:
    vocab_size: int
    sample_chars: int
    seed: int
    domain_weight: float
    general_shares: dict[str, float]
    corpus_dir: Path
    domain_dirs: dict[str, Path]
    tokenizer_dir: Path
    tokens_dir: Path
    report_weights: tuple[float, ...]
    report_terms: tuple[str, ...]

    @property
    def sources(self) -> tuple[str, ...]:
        """Every source with text: the general ones first, then the domain ones."""
        return (*self.general_shares, *self.domain_dirs)


def _weight(value: Any, where: str) -> float:
    if (
        not isinstance(value, int | float)
        or isinstance(value, bool)
        or not 0 <= value <= MAX_DOMAIN_WEIGHT
    ):
        raise ConfigError(f"{where} must be a number from 0 to {MAX_DOMAIN_WEIGHT}, got {value!r}")
    return float(value)


def _path(raw: Any, where: str) -> Path:
    if not isinstance(raw, str) or not raw.strip():
        raise ConfigError(f"{where} is required (a folder path)")
    return Path(raw)


def _mapping(raw: dict, key: str, known: tuple[str, ...] | dict) -> dict:
    value = raw.get(key)
    if not isinstance(value, dict) or not value:
        raise ConfigError(f"{key} must be a non-empty mapping, got {value!r}")
    for name in value:
        if name not in known:
            raise ConfigError(f"{key}.{name}: unknown source (known: {', '.join(known)})")
    return value


def _shares(raw: dict) -> dict[str, float]:
    shares = {}
    for name, share in _mapping(raw, "general_shares", SOURCE_KINDS).items():
        if not isinstance(share, int | float) or isinstance(share, bool) or share <= 0:
            raise ConfigError(f"general_shares.{name} must be a positive number, got {share!r}")
        shares[name] = float(share)
    total = sum(shares.values())
    if abs(total - 1) > SHARE_TOLERANCE:
        raise ConfigError(f"general_shares must add up to 1, got {total:.6f}")
    return shares


def _terms(raw: dict) -> tuple[str, ...]:
    terms = raw.get("report_terms")
    if not isinstance(terms, list) or not all(isinstance(t, str) and t for t in terms):
        raise ConfigError(f"report_terms must be a list of text, got {terms!r}")
    return tuple(terms)


def _report_weights(raw: dict) -> tuple[float, ...]:
    weights = raw.get("report_weights")
    if not isinstance(weights, list) or not weights:
        raise ConfigError(f"report_weights must be a non-empty list, got {weights!r}")
    return tuple(_weight(w, "report_weights") for w in weights)


def load_config(path: Path | str) -> TokenizerConfig:
    return parse_config(load_yaml(path) or {})


def parse_config(raw: dict) -> TokenizerConfig:
    if not isinstance(raw, dict):
        raise ConfigError("config: expected a mapping at the top level")
    check_keys(raw, {f.name for f in fields(TokenizerConfig)}, "config")
    domain = _mapping(raw, "domain_dirs", DOMAIN_BUILD)
    return TokenizerConfig(
        vocab_size=whole(raw, "vocab_size", MIN_VOCAB, MAX_VOCAB),
        sample_chars=whole(raw, "sample_chars", 1),
        seed=seed(raw),
        domain_weight=_weight(raw.get("domain_weight"), "domain_weight"),
        general_shares=_shares(raw),
        corpus_dir=_path(raw.get("corpus_dir"), "corpus_dir"),
        domain_dirs={name: _path(p, f"domain_dirs.{name}") for name, p in domain.items()},
        tokenizer_dir=_path(raw.get("tokenizer_dir"), "tokenizer_dir"),
        tokens_dir=_path(raw.get("tokens_dir"), "tokens_dir"),
        report_weights=_report_weights(raw),
        report_terms=_terms(raw),
    )
