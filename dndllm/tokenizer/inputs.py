"""Where each source's text lives on disk, and which split each input file belongs to.

General sources: `<corpus_dir>/<source>/{train,val}-NNNNN.parquet`.
Domain sources: `<dir>/documents.parquet` (train and quiz documents, both trained on) and
`<dir>/validation.parquet` (validation only).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pyarrow.parquet as pq

from dndllm.documents import DOCUMENTS, TRAIN, VAL, VALIDATION
from dndllm.tokenizer.config import DOMAIN_BUILD, TokenizerConfig

SPLITS = (TRAIN, VAL)
DOMAIN_FILES = ((TRAIN, f"{TRAIN}-00000", DOCUMENTS), (VAL, f"{VAL}-00000", VALIDATION))


class InputError(RuntimeError):
    """A source's text is missing on disk; the message names the command that builds it."""


@dataclass(frozen=True)
class InputFile:
    source: str
    split: str  # "train" | "val"
    out_name: str  # token file stem, e.g. "train-00003"
    path: Path


def input_files(cfg: TokenizerConfig, source: str) -> list[InputFile]:
    """Every input file of `source`, train files first, in name order. Fails if none to train on."""
    if source in cfg.domain_dirs:
        files = [
            InputFile(source, split, out, cfg.domain_dirs[source] / name)
            for split, out, name in DOMAIN_FILES
            if (cfg.domain_dirs[source] / name).is_file()
        ]
    else:
        folder = cfg.corpus_dir / source
        files = [
            InputFile(source, split, path.stem, path)
            for split in SPLITS
            for path in sorted(folder.glob(f"{split}-*.parquet"))
        ]
    if not any(f.split == TRAIN for f in files):
        command = DOMAIN_BUILD.get(source, "dndllm corpus build")
        raise InputError(f"no training text for {source}: build it first with `{command}`")
    return files


def train_files(cfg: TokenizerConfig, source: str) -> list[Path]:
    return [f.path for f in input_files(cfg, source) if f.split == TRAIN]


def check_text(text: object, path: Path, row: int) -> str:
    """A document's text; a missing one means a broken input file, so stop and name the row."""
    if not isinstance(text, str):
        raise InputError(f"{path}: row {row} has no text ({text!r}); rebuild that input")
    return text


def read_texts(path: Path) -> list[str]:
    texts = pq.read_table(path, columns=["text"])["text"].to_pylist()
    return [check_text(t, path, i) for i, t in enumerate(texts)]
