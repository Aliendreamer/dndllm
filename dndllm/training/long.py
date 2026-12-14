"""Checks that a long-context run uses its length (long-context design D4, D5).

At every validation of a run whose context is over `SHORT` tokens:
- the general English score per quarter of the window: later positions should do as well;
- every source scored again in windows of `SHORT` tokens: nothing lost at the old length;
- find the number: a five-digit number planted at a depth of a passage of long English, asked for
  at its end.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import torch
from tokenizers import Tokenizer

from dndllm.model.qwen3 import greedy
from dndllm.tokenizer.config import SPECIAL_TOKENS
from dndllm.tokens.build import open_tokens
from dndllm.training.config import TrainConfig, TrainingError
from dndllm.training.data import val_windows
from dndllm.training.samples import answer_precision

if TYPE_CHECKING:
    from dndllm.training.loop import Trainer

SHORT = 2048  # the length the model had before; runs this long or shorter get no checks
LENGTHS = (2000, 4000, 8000)  # passage lengths, in tokens, that fit are tested
DEPTHS = (0.1, 0.5, 0.9)  # where in the passage the number is
PER_CELL = 2  # passages per length and depth
ANSWER_TOKENS = 8
BOOKS = "gutenberg"  # the long English the passages are cut from
NEEDLE = " The secret number is {}. Remember it. "
REQUEST = "\n\nWhat is the secret number? The secret number is"


def wanted(cfg: TrainConfig) -> bool:
    return cfg.model.context > SHORT


@dataclass(frozen=True)
class Passage:
    length: int
    depth: float
    number: int
    ids: list[int]  # passage with the needle inside and the request at the end


class LongChecks:
    """The held-out windows and passages of one run's checks, built once."""

    def __init__(self, cfg: TrainConfig, tok: Tokenizer) -> None:
        if BOOKS not in cfg.general:
            raise TrainingError(
                f"a context over {SHORT:,} tokens needs {BOOKS} among the general sources: "
                "the find-the-number test is cut from it"
            )
        self.cfg, self.tok = cfg, tok
        self.short_val = val_windows(cfg, SHORT)
        self.passages = self._passages()

    def _passages(self) -> list[Passage]:
        tok, context = self.tok, self.cfg.model.context
        books = np.concatenate(
            open_tokens(self.cfg.tokens_dir, BOOKS, "val", self.cfg.tokenizer_dir)
        )
        eot = tok.token_to_id(SPECIAL_TOKENS[0])
        rng = np.random.default_rng(self.cfg.seed)
        request = tok.encode(REQUEST, add_special_tokens=False).ids
        out = []
        for length in LENGTHS:
            for depth in DEPTHS:
                for _ in range(PER_CELL):
                    number = int(rng.integers(10_000, 100_000))
                    needle = tok.encode(NEEDLE.format(number), add_special_tokens=False).ids
                    hay = length - len(needle) - len(request)
                    if length + ANSWER_TOKENS > context or hay < 1:
                        continue
                    text = _cut(books, hay, eot, rng, str(number), tok)
                    at = round(hay * depth)
                    ids = text[:at] + needle + text[at:] + request
                    out.append(Passage(length, depth, number, ids))
        return out

    @torch.no_grad()
    def run(self, trainer: Trainer, by_position: dict[str, torch.Tensor]) -> dict[str, float]:
        """Every check's numbers, by their log and MLflow names. `by_position`: the general
        sources' held-out losses per position, from the validation (none for a pairs run)."""
        cfg, scores = self.cfg, {}
        if by_position:
            quarters = cfg.english(by_position).chunk(4)
            scores |= {f"english_q{i}": float(q.mean()) for i, q in enumerate(quarters, 1)}
        short = {source: trainer.score(w) for source, w in self.short_val.items()}
        scores |= {f"{source}_2k": loss for source, loss in short.items()}
        scores["english_2k"] = cfg.english(short)
        eot = self.tok.token_to_id(SPECIAL_TOKENS[0])
        results = []
        for p in self.passages:
            with answer_precision(trainer.device):
                ids = greedy(trainer.model, p.ids, ANSWER_TOKENS, eot)
            said = self.tok.decode(ids).strip()
            results.append((p, re.match(rf"{p.number}(?!\d)", said) is not None))
        if results:
            scores["passkey"] = sum(ok for _, ok in results) / len(results)
            for cell in dict.fromkeys((p.length, p.depth) for p, _ in results):
                oks = [ok for p, ok in results if (p.length, p.depth) == cell]
                scores[f"passkey_{cell[0]}_{round(cell[1] * 100)}"] = sum(oks) / len(oks)
        return scores


def _cut(
    books: np.ndarray, size: int, eot: int, rng: np.random.Generator, number: str, tok: Tokenizer
) -> list[int]:
    """`size` tokens of one book (no document end inside) that do not hold `number`."""
    for _ in range(1000):
        start = int(rng.integers(0, max(1, len(books) - size)))
        piece = books[start : start + size]
        if len(piece) == size and eot not in piece and number not in tok.decode(piece.tolist()):
            return [int(i) for i in piece]
    raise TrainingError(f"{BOOKS}: no stretch of {size:,} held-out tokens without a document end")


def shown(scores: dict[str, float], windows: dict[str, int], cfg: TrainConfig) -> list[str]:
    """The screen lines of the checks."""
    lines = []
    if "english_q1" in scores:
        q = " | ".join(f"{scores[f'english_q{i}']:.3f}" for i in range(1, 5))
        lines.append(f"  long context: English by quarter {q}")
    short = " | ".join(f"{s} {scores[f'{s}_2k']:.3f}" for s in cfg.game)
    lines.append(f"  at {SHORT:,} tokens: English {scores['english_2k']:.3f} | {short}")
    few = ", ".join(f"{s} {n}" for s, n in windows.items() if n < cfg.eval_windows)
    if few:
        lines.append(f"  (long scores from few windows: {few})")
    if "passkey" in scores:
        cells = " | ".join(
            f"{k.removeprefix('passkey_').replace('_', ' tokens at ')}% {v:.0%}"
            for k, v in scores.items()
            if k.startswith("passkey_")
        )
        lines.append(f"  find the number: {scores['passkey']:.0%} ({cells})")
    return lines
