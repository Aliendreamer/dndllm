"""A tiny training run on disk: tokenizer, token files, model config and train config."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import yaml

from dndllm.io import write_json
from dndllm.tokenizer.train import fingerprint
from tests.model_fixtures import VOCAB, tiny_tokenizer

CONTEXT = 16
TRAIN_TOKENS = {
    "fineweb_edu": 2000,
    "cosmopedia": 900,
    "gutenberg": 700,
    "dnd": 400,
    "dnd_5etools": 800,
    "cosmere": 200,
}
MODEL = dict(vocab_size=VOCAB, context=CONTEXT, layers=1, width=16, heads=2, ff_width=24)


def write_tokens(folder: Path, source: str, split: str, ids: np.ndarray) -> dict:
    (folder / source).mkdir(parents=True, exist_ok=True)
    name = f"{split}-00000"
    ids.astype("<u2").tofile(folder / source / f"{name}.bin")
    return {"name": name, "split": split, "docs": 1, "tokens": len(ids), "input": {"sha1": name}}


def make_run(root: Path, **changes) -> Path:
    """Everything a tiny run needs, under `root`; returns the train config's path."""
    tiny_tokenizer(root / "tokenizer")
    rng = np.random.default_rng(0)
    for source, count in TRAIN_TOKENS.items():
        # only 20 different ids, so that the loss falls quickly
        files = [
            write_tokens(root / "tokens", source, split, rng.integers(0, 20, n))
            for split, n in (("train", count), ("val", 100))
        ]
        fp = fingerprint(root / "tokenizer" / "tokenizer.json")
        write_json(
            root / "tokens" / source / "index.json", {"tokenizer_fingerprint": fp, "files": files}
        )
    (root / "model.yaml").write_text(yaml.safe_dump(MODEL))
    raw = raw_config(root)
    raw.update(changes)
    path = root / "train.yaml"
    path.write_text(yaml.safe_dump(raw, sort_keys=False))
    return path


def raw_config(root: Path) -> dict:
    return dict(
        model=str(root / "model.yaml"),
        run_dir=str(root / "run"),
        tokens_dir=str(root / "tokens"),
        tokenizer_dir=str(root / "tokenizer"),
        seed=7,
        total_tokens=12 * 4 * CONTEXT,  # 12 steps
        batch_size=2,
        accumulate=2,
        lr=0.01,
        warmup_steps=2,
        general=dict(fineweb_edu=0.7, cosmopedia=0.2, gutenberg=0.1),
        game=["dnd", "dnd_5etools", "cosmere"],
        game_share=0.02,
        checkpoint_minutes=15,
        milestone_steps=100,
        eval_steps=5,
        eval_windows=4,
    )
