"""What the pairs are made from: the training and quiz documents of the D&D, Cosmere and 5etools
builds, the D&D entity fields and the 5etools entry fields (spec: Sources and settings, Hold-out
sets are respected).

Validation documents are never read: they are held out from training and get no pairs.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pyarrow.parquet as pq

from dndllm.cosmere.config import load_config as load_cosmere_config
from dndllm.dnd.config import load_config as load_dnd_config
from dndllm.documents import DOCUMENTS, VAL, BuildError
from dndllm.fivetools.config import load_config as load_fivetools_config
from dndllm.fivetools.files import FIELDS, UNLOCK
from dndllm.qa.config import QAConfig


@dataclass
class Sources:
    docs: list[dict]  # training and quiz documents: D&D, Cosmere, 5etools, in build order
    fields: dict[str, dict]  # D&D or 5etools entry document id -> its structured fields
    stats: Counter = field(default_factory=Counter)


def _documents(out_dir: Path, command: str) -> list[dict]:
    path = out_dir / DOCUMENTS
    rows = pq.read_table(path).to_pylist() if path.exists() else []
    if not rows:
        raise BuildError(f"no documents in {out_dir}; run `dndllm {command}` first")
    return [d for d in rows if d["holdout"] != VAL]


def _entity_fields(source_dir: Path, files: list[str], wanted: set[str]) -> dict[str, dict]:
    fields: dict[str, dict] = {}
    for name in files:
        try:
            entities = json.loads((source_dir / name).read_text(encoding="utf-8"))["entities"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise BuildError(f"{name}: not a readable book file ({exc})") from exc
        for entity in entities:
            if entity.get("id") in wanted:
                fields[entity["id"]] = entity.get("fields") or {}
    return fields


def _fivetools_fields(out_dir: Path, wanted: set[str]) -> dict[str, dict]:
    """The 5etools entry documents' fields; none when the build wrote no fields file."""
    path = out_dir / FIELDS
    if not path.exists():
        return {}
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        return {r["id"]: r["fields"] for r in rows if r["id"] in wanted}
    except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
        raise BuildError(f"{path} is not a readable fields file; {UNLOCK}") from exc


def load_sources(cfg: QAConfig) -> Sources:
    dnd, cosmere = load_dnd_config(cfg.dnd_config), load_cosmere_config(cfg.cosmere_config)
    dnd_docs = _documents(dnd.out_dir, "dnd build")
    docs = dnd_docs + _documents(cosmere.out_dir, "cosmere build")
    five_out = load_fivetools_config(cfg.fivetools_config).out_dir
    five_docs = _documents(five_out, "5etools build")
    docs += five_docs
    files = [b.file for b in dnd.books if not b.skip]
    fields = _entity_fields(dnd.source_dir, files, {d["id"] for d in dnd_docs})
    fields |= _fivetools_fields(five_out, {d["id"] for d in five_docs})
    stats = Counter({"documents without an entity": sum(d["id"] not in fields for d in dnd_docs)})
    return Sources(docs=docs, fields=fields, stats=stats)
