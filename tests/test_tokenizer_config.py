"""Tokenizer config: valid config loads, every invalid field is named in the error."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from dndllm.config_util import ConfigError
from dndllm.tokenizer.config import load_config, parse_config

REPO_CONFIG = Path(__file__).resolve().parent.parent / "configs" / "tokenizer.yaml"

VALID = {
    "vocab_size": 512,
    "sample_chars": 10_000,
    "seed": 7,
    "domain_weight": 0.1,
    "general_shares": {"fineweb_edu": 0.7, "cosmopedia": 0.2, "gutenberg": 0.1},
    "corpus_dir": "data/corpus",
    "domain_dirs": {"dnd": "data/dnd", "cosmere": "data/cosmere"},
    "tokenizer_dir": "data/tokenizer",
    "tokens_dir": "data/tokens",
    "report_weights": [0.0, 0.1, 0.25],
    "report_terms": ["Roshar", "1d8+5"],
}


def _with(**changes) -> dict:
    raw = copy.deepcopy(VALID)
    raw.update(changes)
    return raw


def test_repo_config_loads() -> None:
    cfg = load_config(REPO_CONFIG)
    assert cfg.vocab_size == 32768
    assert cfg.domain_weight == pytest.approx(0.1)
    assert set(cfg.general_shares) == {"fineweb_edu", "cosmopedia", "gutenberg"}
    assert set(cfg.domain_dirs) == {"dnd", "dnd_5etools", "cosmere"}
    assert cfg.sources == (
        "fineweb_edu", "cosmopedia", "gutenberg", "dnd", "dnd_5etools", "cosmere"
    )  # fmt: skip


def test_valid_config() -> None:
    cfg = parse_config(VALID)
    assert cfg.vocab_size == 512
    assert cfg.tokenizer_dir == Path("data/tokenizer")
    assert cfg.report_weights == (0.0, 0.1, 0.25)


def test_zero_domain_weight_allowed() -> None:
    assert parse_config(_with(domain_weight=0)).domain_weight == 0.0


@pytest.mark.parametrize(
    ("raw", "field"),
    [
        (_with(colour="red"), "colour"),
        (_with(vocab_size=70_000), "vocab_size"),
        (_with(vocab_size=100), "vocab_size"),  # smaller than the 256 byte alphabet + markers
        (_with(sample_chars=0), "sample_chars"),
        (_with(domain_weight=0.6), "domain_weight"),
        (_with(domain_weight=-0.1), "domain_weight"),
        (_with(general_shares={"fineweb_edu": 0.7, "cosmopedia": 0.2}), "general_shares"),
        (_with(general_shares={"fineweb_edu": 0.7, "wiki": 0.3}), "wiki"),
        (_with(domain_dirs={"dnd": "data/dnd", "pathfinder": "x"}), "pathfinder"),
        (_with(report_weights=[0.1, 0.9]), "report_weights"),
        (_with(report_terms="Roshar"), "report_terms"),
        (_with(tokens_dir=""), "tokens_dir"),
    ],
)
def test_invalid_field_is_named(raw: dict, field: str) -> None:
    with pytest.raises(ConfigError, match=field):
        parse_config(raw)
