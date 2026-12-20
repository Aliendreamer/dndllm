"""A small world for the tool-chat tests: documents, pairs, config, recordings and reports."""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from dndllm.toolchat.build import SCHEMA
from tests.model_fixtures import tiny_tokenizer
from tests.training_fixtures import make_run, pair_row, write_pairs

FIELDS = ("ac", "hp", "cr")


def world(count: int = 200) -> tuple[list[dict], list[dict]]:
    """(documents, pairs): monsters of three books, one of them in no book of the app."""
    books = (("mm24", "2024"), ("mm14", "2014"), ("mpmm", "both"), ("ADV", "both"))
    docs, pairs = [], []
    for i in range(count):
        book, edition = books[i % 4]
        doc_id = f"{book}.monster.m{i}"
        docs.append({"id": doc_id, "name": f"Monster {i}", "type": "Monster", "app": book != "ADV"})
        for field in FIELDS:
            expected = [[str(i + 10)]] + ([["2d8+1"]] if field == "hp" else [])
            pairs.append(
                pair_row(doc_id, f"{field} of Monster {i}?", f"{i + 10}", edition=edition)
                | {"id": f"{doc_id}.t.{field}", "field": field, "expected": expected}
            )
    return docs, pairs


def write_world(root: Path, pairs: list[dict] | None = None, **changes) -> Path:
    """Everything the toolchat config names, under `root`; returns the config's path."""
    docs, default = world()
    for name, app in (("app", True), ("other", False)):
        rows = [{"id": d["id"], "name": d["name"]} for d in docs if d["app"] == app]
        (root / name).mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(rows), root / name / "documents.parquet")
    write_pairs(root / "pairs.parquet", default if pairs is None else pairs)
    tiny_tokenizer(root / "tokenizer")
    raw = dict(
        folder=str(root / "toolchat"),
        pairs=str(root / "pairs.parquet"),
        app_documents=str(root / "app/documents.parquet"),
        other_documents=[str(root / "other/documents.parquet")],
        tokenizer_dir=str(root / "tokenizer"),
        context=8192,
        seed=5,
        batches=4,
        batch_size=10,
        held_out_share=0.1,
        made_up_share=0.05,
        pairs_seed=7,
        pairs_holdout=0.1,
        name_2014_share=0.5,
        edition_wordings=["{question} ({edition} rules)", "{edition}: {question}"],
        expected_tools=["search_dnd", "get_entity"],
        wordings={
            "ac": ["AC of {name}?", "How hard is {name} to hit?"],
            "hp": ["HP of {name}?", "How tough is {name}?"],
            "cr": ["CR of {name}?"],
        },
        made_up={"ac": ["Gloomspire Ravager", "Murk Thing"], "cr": ["Ashmaw"]},
        not_found=["not found", "couldn't find"],
    )
    path = root / "questions.yaml"
    path.write_text(yaml.safe_dump({**raw, **changes}, sort_keys=False))
    return path


TOOLS = [{"type": "function", "function": {"name": "get_entity", "parameters": {}}}]


def history(prompt: str, result: str = "AC 13") -> list[dict]:
    """The messages of the app's last request of a turn."""
    return [
        {"role": "system", "content": "Persona."},
        {"role": "user", "content": prompt},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"function": {"name": "get_entity", "arguments": {"id": "x"}}}],
        },
        {"role": "tool", "content": result},
        {"role": "user", "content": f"Using only the tool results above: {prompt}"},
    ]


def recording(prompt: str, answer: str, messages: list[dict] | None = None, calls=()) -> dict:
    return {
        "time": "2026-12-15T10:00:00+00:00",
        "request": {
            "model": "m",
            "messages": history(prompt) if messages is None else messages,
            "tools": TOOLS,
        },
        "reply": {"content": answer, "tool_calls": list(calls)},
    }


def write_recordings(folder: Path, rows: list[dict]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(row) + "\n" for row in rows)
    (folder / "2026-12-15.jsonl").write_text(text)


def write_report(folder: Path, batch: int, results: list[tuple[str, bool, str]]) -> None:
    """A report of the app's eval tool: (case id, passed, the answer it scored)."""
    folder.mkdir(parents=True, exist_ok=True)
    cases = [
        {
            "id": id,
            "passed": ok,
            "outcomes": ["pass" if ok else "wrong-answer"],
            "runDetails": [{"calledTools": ["get_entity"], "text": text[:600]}],
        }
        for id, ok, text in results
    ]
    (folder / f"batch-{batch:03}.json").write_text(json.dumps({"cases": cases}))


def write_conversations(
    path: Path, count: int = 12, held: int = 3, doc: str = "t", kind=lambda i: "facts"
) -> Path:
    """`count` short conversations, the first `held` of them held out."""
    rows = []
    for i in range(count):
        messages = [
            {"role": "user", "content": f"the gold {i}?"},
            *history(f"the gold {i}?")[2:4],
            {"role": "assistant", "content": f"the gate {i}."},
        ]
        rows.append(
            {
                "id": f"c{i}",
                "doc_id": f"{doc}{i}",
                "set": "val" if i < held else "train",
                "tools": json.dumps(TOOLS),
                "messages": json.dumps(messages),
                "kind": kind(i),
                "asked": "gate",
                "name": "",
                "facts": [[f"gate {i}"]],
                "tokens": 1,
            }
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), path)
    return path


TOOLCHAT_CONTEXT = 700  # a tiny tokenizer needs many tokens for the tools text


def make_toolchat_run(root: Path, *, pairs: bool = False, **changes) -> Path:
    """A tiny run with tool conversations; returns the train config's path."""
    file = write_conversations(root / "conversations.parquet")
    settings = dict(toolchat=str(file), toolchat_share=0.5, total_tokens=4 * 4 * TOOLCHAT_CONTEXT)
    if pairs:
        file = write_pairs(root / "pairs.parquet")
        settings |= dict(pairs=str(file), pairs_share=0.3, pairs_holdout=0.1)
    return make_run(
        root,
        context=TOOLCHAT_CONTEXT,
        train_tokens=3000,
        val_tokens=1500,
        **{**settings, **changes},
    )
