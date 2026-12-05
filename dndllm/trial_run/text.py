"""The bundled public-domain text and a character-level vocabulary for the trial run."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from importlib import resources

import torch

_SOURCE_PREFIX = "# Source:"


def load_text() -> str:
    raw = resources.files("dndllm.trial_run").joinpath("data/tiny.txt").read_text(encoding="utf-8")
    lines = raw.splitlines(keepends=True)
    while lines and lines[0].startswith(_SOURCE_PREFIX):
        lines.pop(0)
    return "".join(lines)


@dataclass(frozen=True)
class CharVocab:
    chars: tuple[str, ...]

    @classmethod
    def from_text(cls, text: str) -> CharVocab:
        return cls(tuple(sorted(set(text))))

    @property
    def size(self) -> int:
        return len(self.chars)

    @cached_property
    def _index(self) -> dict[str, int]:
        return {c: i for i, c in enumerate(self.chars)}

    def encode(self, text: str) -> torch.Tensor:
        return torch.tensor([self._index[c] for c in text], dtype=torch.long)

    def decode(self, ids: torch.Tensor) -> str:
        return "".join(self.chars[i] for i in ids.tolist())
