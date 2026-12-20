"""Tool conversations as training input (instruction-tuning spec; tool-calls design D7)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pyarrow.parquet as pq
from tokenizers import Tokenizer

from dndllm.tokenizer.train import EOT
from dndllm.toolchat.render import Part, render
from dndllm.training.config import TrainConfig, TrainingError
from dndllm.training.pairs import Conversation, Packed, pack

COLUMNS = ["id", "doc_id", "set", "tools", "messages", "kind", "asked", "name", "facts"]


def part_ids(tok: Tokenizer, parts: Sequence[Part]) -> list[list[int]]:
    """Each part's tokens. Parts are tokenized on their own, so a prompt's tokens are the same
    when the model is asked as when it was trained."""
    return [e.ids for e in tok.encode_batch([p.text for p in parts], add_special_tokens=False)]


def tokenized(tok: Tokenizer, parts: Sequence[Part]) -> Conversation:
    """The conversation's tokens and which of them count, closed by the end-of-text marker."""
    ids = [*part_ids(tok, parts), [tok.token_to_id(EOT)]]
    counts = [*(p.counts for p in parts), False]
    return Conversation(
        np.concatenate([np.array(i, dtype=np.int32) for i in ids]),
        np.repeat(np.array(counts, dtype=bool), [len(i) for i in ids]),
    )


@dataclass
class ToolChats:
    """What a run with tool conversations trains on and scores."""

    train: Packed
    held: Packed
    held_rows: list[dict]  # tools and messages decoded; asked again at every validation
    train_count: int


def load_rows(cfg: TrainConfig) -> dict[str, list[dict]]:
    """The conversations of each set, tools and messages decoded."""
    path = cfg.toolchat
    try:
        rows = pq.read_table(path, columns=COLUMNS).to_pylist()
    except (OSError, ValueError) as exc:
        raise TrainingError(f"toolchat {path} cannot be read ({exc})") from exc
    for row in rows:
        row["tools"], row["messages"] = json.loads(row["tools"]), json.loads(row["messages"])
    out = {name: [r for r in rows if r["set"] == name] for name in ("train", "val")}
    for name, what in (("train", "training"), ("val", "held-out")):
        if not out[name]:
            raise TrainingError(f"toolchat {path} has no {what} conversations")
    return out


def check_holdout(rows: dict[str, list[dict]], held_docs: set[str]) -> None:
    """The pairs and the tool conversations must hold out the same documents, or one would train
    on what the other scores (design B6)."""
    trained = {r["doc_id"] for r in rows["train"]} & held_docs
    # "": a question about no document of the pairs (rules, crafting, lists, made-up names)
    scored = {r["doc_id"] for r in rows["val"]} - held_docs - {""}
    if trained or scored:
        raise TrainingError(
            f"toolchat and pairs hold out different documents ({len(trained | scored):,} differ): "
            "seed and pairs_holdout must be those of configs/toolchat/questions.yaml"
        )


def open_toolchat(cfg: TrainConfig, tok: Tokenizer, held_docs: set[str] | None) -> ToolChats:
    """`held_docs`: the documents the run's pairs hold out; None without pairs."""
    rows = load_rows(cfg)
    if held_docs is not None:
        check_holdout(rows, held_docs)
    repeat = cfg.toolchat_repeat
    if unknown := sorted(set(repeat) - {r["kind"] for r in rows["train"]}):
        raise TrainingError(
            f"toolchat_repeat: {cfg.toolchat} has no {', '.join(unknown)} to train on"
        )
    read = {
        "train": [r for r in rows["train"] for _ in range(repeat.get(r["kind"], 1))],
        "val": rows["val"],
    }
    packed = {}
    for name, some in read.items():
        convs = [tokenized(tok, render(r["tools"], r["messages"])) for r in some]
        packed[name] = pack(convs, cfg.model.context, tok.token_to_id(EOT), cfg.seed)
        if not len(packed[name].windows):
            raise TrainingError(
                f"toolchat {cfg.toolchat}: no {name} conversation fits {cfg.model.context:,} tokens"
            )
    return ToolChats(packed["train"], packed["val"], rows["val"], len(rows["train"]))
