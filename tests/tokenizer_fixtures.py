"""Offline test data for the tokenizer and token files: a tiny data tree with all five sources.

Layout mirrors the real one: `corpus/<source>/{train,val}-NNNNN.parquet` and
`<dnd|cosmere>/{documents,validation}.parquet`. Every validation text contains VAL_MARK so tests
can check it never leaks into training.
"""

from __future__ import annotations

import random
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from dndllm.tokenizer.config import TokenizerConfig, parse_config

VAL_MARK = "Valmarkzz"
GENERAL_WORDS = (
    "the",
    "river",
    "forest",
    "of",
    "light",
    "and",
    "city",
    "school",
    "water",
    "history",
    "children",
    "learn",
    "science",
    "energy",
    "garden",
    "story",
    "old",
    "house",
    "night",
)
DOMAIN_WORDS = (
    "Roshar",
    "spren",
    "Tiamat",
    "beholder",
    "Strahd",
    "paladin",
    "1d8",
    "DC",
    "15",
    "+5",
    "Stormlight",
    "dragon",
    "spell",
    "level",
    "Armor",
    "Class",
    "ft.",
    "Kaladin",
)
DOC_CHARS = 100


def _text(rng: random.Random, words: tuple[str, ...], mark: str = "") -> str:
    parts = [mark] if mark else []
    while len(" ".join(parts)) < DOC_CHARS:
        parts.append(rng.choice(words))
    return " ".join(parts)[:DOC_CHARS]


def _write(path: Path, texts: list[str], **extra: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ids = [f"{path.stem}-{i}" for i in range(len(texts))]
    pq.write_table(pa.table({"id": ids, "text": texts, **extra}), path)


def write_general_shard(root: Path, source: str, name: str, n: int, seed: int) -> Path:
    rng = random.Random(seed)
    mark = VAL_MARK if name.startswith("val") else ""
    path = root / "corpus" / source / f"{name}.parquet"
    _write(path, [_text(rng, GENERAL_WORDS, mark) for _ in range(n)])
    return path


def make_data_tree(root: Path, general_docs: int = 150) -> Path:
    """Write the fixture tree under `root` and return it."""
    for i, source in enumerate(("fineweb_edu", "cosmopedia", "gutenberg")):
        for s in range(2):
            write_general_shard(root, source, f"train-{s:05d}", general_docs, seed=10 * i + s)
        write_general_shard(root, source, "val-00000", 10, seed=100 + i)
    for i, (source, n) in enumerate((("dnd", 30), ("cosmere", 15))):
        rng = random.Random(200 + i)
        texts = [_text(rng, DOMAIN_WORDS) for _ in range(n)]
        holdout = ["quiz" if k % 5 == 0 else "train" for k in range(n)]
        _write(root / source / "documents.parquet", texts, holdout=holdout)
        _write(root / source / "validation.parquet", [_text(rng, DOMAIN_WORDS, VAL_MARK)] * 3)
    return root


def make_raw(root: Path, **changes) -> dict:
    """The fixture config as plain YAML-ready data."""
    raw = {
        "vocab_size": 300,
        "sample_chars": 20_000,
        "seed": 7,
        "domain_weight": 0.1,
        "general_shares": {"fineweb_edu": 0.7, "cosmopedia": 0.2, "gutenberg": 0.1},
        "corpus_dir": str(root / "corpus"),
        "domain_dirs": {"dnd": str(root / "dnd"), "cosmere": str(root / "cosmere")},
        "tokenizer_dir": str(root / "tokenizer"),
        "tokens_dir": str(root / "tokens"),
        "report_weights": [0.0, 0.1],
        "report_terms": ["Roshar", "1d8+5"],
    }
    raw.update(changes)
    return raw


def make_config(root: Path, **changes) -> TokenizerConfig:
    return parse_config(make_raw(root, **changes))


@pytest.fixture(name="cfg")
def cfg_fixture(tmp_path: Path) -> TokenizerConfig:
    """A config over a fresh fixture data tree (no tokenizer trained yet)."""
    return make_config(make_data_tree(tmp_path))
