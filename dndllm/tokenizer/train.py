"""Train and save the tokenizer (design D1-D3, D5).

Byte-level BPE: NFC, then Qwen2's split rule unchanged (every digit its own piece, and llama.cpp
implements the same rule as pre-tokenizer `qwen2`), then bytes. The reserved chat markers get
IDs 0-2. Saving goes through a temp folder and a rename, so a failed run never leaves a partial
tokenizer behind.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import time
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import tokenizers
from tokenizers import Regex, Tokenizer, decoders, models, normalizers, pre_tokenizers, trainers

from dndllm.io import write_json
from dndllm.tokenizer.config import SPECIAL_TOKENS, TokenizerConfig
from dndllm.tokenizer.sample import iter_sample
from dndllm.tokens.index import fingerprints_in_use

# Qwen2 / Qwen3 pre-tokenizer regex, copied verbatim from their tokenizer.json.
QWEN2_SPLIT = (
    r"(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\n\p{L}\p{N}]?\p{L}+|\p{N}"
    r"| ?[^\s\p{L}\p{N}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+"
)
TOKENIZER_FILE = "tokenizer.json"
META_FILE = "meta.json"
EOT = SPECIAL_TOKENS[0]


class TokenizerInUseError(RuntimeError):
    """Retraining would replace a tokenizer that existing token files were made with."""


def new_tokenizer() -> Tokenizer:
    tok = Tokenizer(models.BPE())
    tok.normalizer = normalizers.NFC()
    tok.pre_tokenizer = pre_tokenizers.Sequence(
        [
            pre_tokenizers.Split(Regex(QWEN2_SPLIT), behavior="isolated", invert=False),
            pre_tokenizers.ByteLevel(add_prefix_space=False, use_regex=False),
        ]
    )
    tok.decoder = decoders.ByteLevel()
    return tok


def fingerprint(tokenizer_file: Path) -> str:
    return hashlib.sha256(tokenizer_file.read_bytes()).hexdigest()


def load_tokenizer(folder: Path) -> Tokenizer:
    return Tokenizer.from_file(str(folder / TOKENIZER_FILE))


def plain_text_markers(tok: Tokenizer) -> Tokenizer:
    """Treat marker strings found in document text as ordinary text, never as special tokens.

    Documents may quote `<|endoftext|>` or the chat markers literally (web pages about LLMs);
    as real special tokens they would cut a document in two. Token files add the end marker by
    ID instead. The flag is not saved in tokenizer.json, so the saved tokenizer keeps real
    markers for chat use.
    """
    tok.encode_special_tokens = True
    return tok


def train_in_memory(
    cfg: TokenizerConfig, weight: float | None = None
) -> tuple[Tokenizer, dict[str, int]]:
    """Train on the sample; return the tokenizer and the characters taken per source."""
    counts: Counter = Counter()

    def texts() -> Iterator[str]:
        for source, text in iter_sample(cfg, weight):
            counts[source] += len(text)
            yield text

    tok = plain_text_markers(new_tokenizer())
    trainer = trainers.BpeTrainer(
        vocab_size=cfg.vocab_size,
        special_tokens=list(SPECIAL_TOKENS),
        initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
        show_progress=False,
    )
    tok.train_from_iterator(texts(), trainer=trainer)
    return tok, dict(counts)


def _hf_config_files(folder: Path) -> None:
    """The files the Hugging Face loader and the GGUF converter read next to tokenizer.json."""
    added = {
        str(i): {
            "content": t,
            "special": True,
            "lstrip": False,
            "rstrip": False,
            "normalized": False,
            "single_word": False,
        }
        for i, t in enumerate(SPECIAL_TOKENS)
    }
    config = {
        "tokenizer_class": "PreTrainedTokenizerFast",
        "bos_token": None,
        "eos_token": EOT,
        "pad_token": EOT,
        "add_bos_token": False,
        "add_eos_token": False,
        "clean_up_tokenization_spaces": False,
        "added_tokens_decoder": added,
    }
    special = {
        "eos_token": EOT,
        "pad_token": EOT,
        "additional_special_tokens": list(SPECIAL_TOKENS[1:]),
    }
    write_json(folder / "tokenizer_config.json", config)
    write_json(folder / "special_tokens_map.json", special)


def _check_not_in_use(cfg: TokenizerConfig) -> None:
    meta = cfg.tokenizer_dir / META_FILE
    if not meta.is_file():
        return
    current = json.loads(meta.read_text())["fingerprint"]
    users = [s for s, fp in fingerprints_in_use(cfg.tokens_dir).items() if fp == current]
    if users:
        raise TokenizerInUseError(
            f"the tokenizer in {cfg.tokenizer_dir} made the token files of {', '.join(users)}; "
            "retraining would orphan them (use --force, then re-tokenize)"
        )


def _old(out: Path) -> Path:
    return out.with_name(out.name + ".old")


def _recover(out: Path) -> None:
    """Undo a crash between the two renames below: put the moved-aside tokenizer back."""
    if not out.exists() and _old(out).exists():
        _old(out).rename(out)


def _replace_folder(tmp: Path, out: Path) -> None:
    old = _old(out)
    if old.exists():
        shutil.rmtree(old)
    if out.exists():
        out.rename(old)
    tmp.rename(out)
    if old.exists():
        shutil.rmtree(old)


def train_tokenizer(cfg: TokenizerConfig, force: bool = False) -> dict:
    """Train on the configured sample and save to `cfg.tokenizer_dir`; return the metadata."""
    _recover(cfg.tokenizer_dir)
    if not force:
        _check_not_in_use(cfg)
    out = cfg.tokenizer_dir
    tmp = out.with_name(out.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    started = time.monotonic()
    try:
        tok, counts = train_in_memory(cfg)
        tmp.mkdir(parents=True)
        tok.save(str(tmp / TOKENIZER_FILE))
        _hf_config_files(tmp)
        meta = {
            "fingerprint": fingerprint(tmp / TOKENIZER_FILE),
            "vocab_size": tok.get_vocab_size(),
            "domain_weight": cfg.domain_weight,
            "seed": cfg.seed,
            "sample_chars": counts,
            "tokenizers_version": tokenizers.__version__,
            "seconds": round(time.monotonic() - started, 1),
        }
        write_json(tmp / META_FILE, meta)
        _replace_folder(tmp, out)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)
    return meta
