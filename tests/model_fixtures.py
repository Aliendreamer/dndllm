"""A tiny tokenizer and model config for the model tests."""

from __future__ import annotations

from pathlib import Path

from tokenizers import Tokenizer, pre_tokenizers, trainers

from dndllm.model.config import ModelConfig
from dndllm.tokenizer.config import SPECIAL_TOKENS
from dndllm.tokenizer.train import new_tokenizer

VOCAB = 300


def tiny_config(**changes) -> ModelConfig:
    sizes = dict(vocab_size=VOCAB, context=32, layers=2, width=32, heads=4, ff_width=48)
    return ModelConfig(**{**sizes, **changes})


def tiny_tokenizer(folder: Path | None = None) -> Tokenizer:
    """256 bytes + 3 special tokens + merges; saved as `folder`/tokenizer.json when given."""
    tok = new_tokenizer()
    trainer = trainers.BpeTrainer(
        vocab_size=VOCAB,
        special_tokens=list(SPECIAL_TOKENS),
        initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
        show_progress=False,
    )
    words = [
        "the",
        "goblin",
        "guards",
        "the",
        "gate",
        "and",
        "the",
        "dragon",
        "hoards",
        "gold",
        "in",
        "the",
        "ruined",
        "tower",
    ]
    tok.train_from_iterator([f"{a} {b}" for a in words for b in words], trainer=trainer)
    assert tok.get_vocab_size() == VOCAB
    if folder is not None:
        folder.mkdir(parents=True, exist_ok=True)
        tok.save(str(folder / "tokenizer.json"))
    return tok
