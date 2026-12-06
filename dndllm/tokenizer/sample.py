"""The tokenizer's training sample (design D4): seeded, budgeted by characters, domain repeated.

General sources give `(1 - weight) x sample_chars x share` characters each, drawn from their
training shards in a seeded order. D&D and Cosmere documents (train and quiz, never validation)
fill `weight x sample_chars`, cycled in a fresh seeded order per pass as often as needed.
Validation files are never opened. Each source's last document may overshoot its budget.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from pathlib import Path

from dndllm.tokenizer.config import TokenizerConfig
from dndllm.tokenizer.inputs import read_texts, train_files


def _general(paths: list[Path], budget: int, rng: random.Random) -> Iterator[str]:
    rng.shuffle(paths)
    taken = 0
    for path in paths:
        if taken >= budget:
            return
        texts = read_texts(path)
        rng.shuffle(texts)
        for text in texts:
            if taken >= budget:
                return
            taken += len(text)
            yield text


def _domain(docs: list[tuple[str, str]], budget: int, rng: random.Random):
    taken = 0
    while taken < budget and docs:
        order = list(docs)
        rng.shuffle(order)
        for source, text in order:
            if taken >= budget:
                return
            taken += len(text)
            yield source, text


def iter_sample(cfg: TokenizerConfig, weight: float | None = None) -> Iterator[tuple[str, str]]:
    """Yield `(source, text)` pairs of the sample. `weight` overrides the config's domain weight."""
    weight = cfg.domain_weight if weight is None else weight
    # List every input first, so a missing source fails before any text is read.
    general = {name: train_files(cfg, name) for name in cfg.general_shares}
    domain = {name: train_files(cfg, name) for name in cfg.domain_dirs} if weight > 0 else {}
    rng = random.Random(cfg.seed)
    general_budget = cfg.sample_chars * (1 - weight)
    for name, share in cfg.general_shares.items():
        for text in _general(general[name], round(general_budget * share), rng):
            yield name, text
    # Empty texts are dropped: they add nothing and would let the domain loop spin forever.
    docs = [
        (name, text)
        for name, paths in domain.items()
        for p in paths
        for text in read_texts(p)
        if text
    ]
    yield from _domain(docs, round(cfg.sample_chars * weight), rng)
