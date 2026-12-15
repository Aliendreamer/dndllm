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


def make_run(
    root: Path, *, context: int = CONTEXT, train_tokens: int = 0, val_tokens: int = 100, **changes
) -> Path:
    """Everything a tiny run needs, under `root`; returns the train config's path.
    `train_tokens`: for every source, instead of `TRAIN_TOKENS`."""
    tiny_tokenizer(root / "tokenizer")
    rng = np.random.default_rng(0)
    for source, count in TRAIN_TOKENS.items():
        # only 20 different ids, so that the loss falls quickly
        files = [
            write_tokens(root / "tokens", source, split, rng.integers(0, 20, n))
            for split, n in (("train", train_tokens or count), ("val", val_tokens))
        ]
        fp = fingerprint(root / "tokenizer" / "tokenizer.json")
        write_json(
            root / "tokens" / source / "index.json", {"tokenizer_fingerprint": fp, "files": files}
        )
    (root / "model.yaml").write_text(yaml.safe_dump({**MODEL, "context": context}))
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


def pair_row(doc_id: str, question: str, answer: str, **changes) -> dict:
    """One training pair as the Q&A build writes it."""
    row = dict(
        id=f"{doc_id}.{question[:8]}",
        question=question,
        answer=answer,
        quote="",
        origin="template",
        style="stat",
        field="ac",
        set="train",
        doc_id=doc_id,
        system="D&D 5e",
        edition="2024",
        setting="Multiverse",
        book="XMM",
        book_title="Monster Manual",
        book_kind="bestiary",
        doc_type="Monster",
    )
    return {**row, **changes}


def default_pairs(count: int = 60) -> list[dict]:
    """Short pairs over `count` documents, two per document, three editions."""
    editions = ("2024", "2014", "both")
    return [
        pair_row(f"doc{i}", f"the {what} {i}?", f"the {what} {i % 7}.", edition=editions[i % 3])
        for i in range(count)
        for what in ("gold", "gate")
    ]


def write_pairs(path: Path, rows: list[dict] | None = None) -> Path:
    import pyarrow as pa
    import pyarrow.parquet as pq

    from dndllm.qa.build import PAIR_SCHEMA

    path.parent.mkdir(parents=True, exist_ok=True)
    rows = default_pairs() if rows is None else rows
    pq.write_table(pa.Table.from_pylist(rows, schema=PAIR_SCHEMA), path)
    return path


PAIRS_CONTEXT = 64  # a whole tiny conversation fits in a window


def make_pairs_run(root: Path, rows: list[dict] | None = None, **changes) -> Path:
    """A tiny run with a pairs file and a longer context; returns the train config's path."""
    pairs = write_pairs(root / "pairs.parquet", rows)
    settings = dict(
        pairs=str(pairs),
        pairs_share=0.5,
        pairs_holdout=0.1,
        total_tokens=12 * 4 * PAIRS_CONTEXT,  # 12 steps
    )
    return make_run(root, context=PAIRS_CONTEXT, **{**settings, **changes})
