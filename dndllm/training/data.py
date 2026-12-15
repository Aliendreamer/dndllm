"""Which text each training step reads (design D1).

The order is computed from the seed instead of stored: the batch of any step can be worked out
from its number alone, so a continued run reads exactly what an uninterrupted one would.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from dndllm.config_util import SHARE_TOLERANCE, ConfigError
from dndllm.tokens.build import open_tokens
from dndllm.tokens.index import read_index
from dndllm.training.config import TrainConfig

BLOCK = 1000  # the mix is exact in every run of this many windows
_SLOTS, _PASS = 0, 1  # keep the random draws for the two purposes apart


class Windows:
    """Token files cut into windows of `context` tokens, each with one more token as the last
    one's answer. A file's last incomplete window is left out."""

    def __init__(self, files: Sequence[np.ndarray], context: int) -> None:
        self._files = files
        self._context = context
        self._ends = np.cumsum([max(0, len(f) - 1) // context for f in files])

    def __len__(self) -> int:
        return int(self._ends[-1]) if len(self._ends) else 0

    def __getitem__(self, i: int) -> np.ndarray:
        n = int(np.searchsorted(self._ends, i, side="right"))
        start = (i - (int(self._ends[n - 1]) if n else 0)) * self._context
        return self._files[n][start : start + self._context + 1]


@dataclass
class Stream:
    name: str
    windows: Sequence[np.ndarray]  # text windows, or packed conversations (instruction tuning)
    per_block: int  # its windows in every block


def block_counts(shares: Sequence[float]) -> list[int]:
    """Whole windows per block for each share; the largest remainders get the leftovers."""
    exact = np.array(shares) * BLOCK
    counts = np.floor(exact + 1e-9).astype(int)
    for i in np.argsort(counts - exact, kind="stable")[: BLOCK - counts.sum()]:
        counts[i] += 1
    return counts.tolist()


class Mix:
    """An endless, repeatable sequence of windows drawn from several streams by share."""

    def __init__(self, streams: list[tuple[str, float, Sequence[np.ndarray]]], seed: int) -> None:
        counts = block_counts([share for _, share, _ in streams])
        self.streams = []
        for (name, _, windows), count in zip(streams, counts, strict=True):
            if not count:
                raise ConfigError(f"{name}: its share is under one window in {BLOCK:,}")
            if not len(windows):
                raise ConfigError(f"{name}: too little text for one training window")
            self.streams.append(Stream(name, windows, count))
        self._seed = seed
        self._block: tuple[int, np.ndarray, np.ndarray] | None = None
        self._passes: dict[int, tuple[int, np.ndarray]] = {}

    def _slots(self, block: int) -> tuple[np.ndarray, np.ndarray]:
        """For each slot of a block: its stream, and how many of that stream come before it."""
        if self._block is None or self._block[0] != block:
            counts = [s.per_block for s in self.streams]
            order = np.repeat(np.arange(len(counts)), counts)
            np.random.default_rng([self._seed, _SLOTS, block]).shuffle(order)
            before = np.empty(BLOCK, dtype=int)
            for n, count in enumerate(counts):
                before[order == n] = np.arange(count)
            self._block = block, order, before
        return self._block[1:]

    def _pass(self, n: int, number: int) -> np.ndarray:
        """The order in which stream `n` reads its windows on its pass `number`."""
        if n not in self._passes or self._passes[n][0] != number:
            rng = np.random.default_rng([self._seed, _PASS, n, number])
            self._passes[n] = number, rng.permutation(len(self.streams[n].windows))
        return self._passes[n][1]

    def _window(self, i: int) -> np.ndarray:
        block, slot = divmod(i, BLOCK)
        order, before = self._slots(block)
        n = int(order[slot])
        stream = self.streams[n]
        number, place = divmod(block * stream.per_block + int(before[slot]), len(stream.windows))
        return stream.windows[int(self._pass(n, number)[place])]

    def windows(self, start: int, count: int) -> np.ndarray:
        """Windows `start` to `start + count` of the sequence, as (count, context + 1) ids. With
        pairs, tokens outside the loss carry the `NOT_COUNTED` bit (training.pairs)."""
        return np.stack([self._window(i) for i in range(start, start + count)])


def open_mix(
    cfg: TrainConfig,
    pairs: Sequence[np.ndarray] | None = None,
    toolchat: Sequence[np.ndarray] | None = None,
) -> Mix:
    """The training mix; `pairs` and `toolchat` (packed conversations) take their shares of the
    windows and the text the rest, split between general and game text as without them."""

    def windows(*sources: str) -> Windows:
        files = [
            f
            for source in sources
            for f in open_tokens(cfg.tokens_dir, source, "train", cfg.tokenizer_dir)
        ]
        return Windows(files, cfg.model.context)

    packed = [
        (name, share, windows_)
        for name, share, windows_ in (
            ("pairs", cfg.pairs_share, pairs),
            ("toolchat", cfg.toolchat_share, toolchat),
        )
        if windows_ is not None
    ]
    text = max(0.0, 1 - sum(share for _, share, _ in packed))
    streams: list[tuple[str, float, Sequence[np.ndarray]]] = [
        (source, text * share * (1 - cfg.game_share), windows(source))
        for source, share in cfg.general.items()
    ]
    streams.append(("game", text * cfg.game_share, windows(*cfg.game)))
    streams += packed
    return Mix([s for s in streams if s[1] > SHARE_TOLERANCE], cfg.seed)


def val_windows(cfg: TrainConfig, context: int | None = None) -> dict[str, np.ndarray]:
    """Per source, up to `eval_windows` windows of `context` tokens (the model's, by default)
    spread evenly over its held-out text."""
    out = {}
    for source in cfg.sources:
        files = open_tokens(cfg.tokens_dir, source, "val", cfg.tokenizer_dir)
        windows = Windows(files, cfg.model.context if context is None else context)
        if not len(windows):
            raise ConfigError(f"{source}: too little held-out text for one window")
        out[source] = spread(windows, cfg.eval_windows)
    return out


def spread(windows: Sequence[np.ndarray], count: int) -> np.ndarray:
    """Up to `count` windows spread evenly over all of them."""
    picks = np.linspace(0, len(windows) - 1, min(len(windows), count))
    return np.stack([windows[int(i)] for i in picks.round()])


def token_files(cfg: TrainConfig) -> dict[str, list]:
    """What identifies each source's training text, to notice a change between two sessions."""
    return {
        source: [
            [rec["name"], rec["tokens"], rec["input"]["sha1"]]
            for rec in read_index(cfg.tokens_dir / source)["files"]
            if rec["split"] == "train"
        ]
        for source in cfg.sources
    }
