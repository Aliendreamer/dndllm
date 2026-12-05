"""Per-source knowledge in one place: which columns to read, how to make a record, how to clean.

Adding a source means adding one `SourceKind` here (and its block in `configs/corpus.yaml`).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from dndllm.corpus.clean import Drop, gutenberg_keep, gutenberg_text
from dndllm.text import clean_text

if TYPE_CHECKING:
    from dndllm.corpus.config import SourceConfig

# (columns of one batch, index in batch, file path in repo, row index in file) -> record
ToRecord = Callable[[dict, int, str, int], dict]
# (record, source config) -> (cleaned text, reason to drop or None); shared checks come after
Clean = Callable[[dict, "SourceConfig"], tuple[str, Drop | None]]


@dataclass(frozen=True)
class SourceKind:
    columns: tuple[str, ...]
    to_record: ToRecord
    clean: Clean
    batch_rows: int = 1024  # rows read at once; whole books are large, so Gutenberg reads fewer


def _plain_clean(record: dict, _src: SourceConfig) -> tuple[str, Drop | None]:
    return clean_text(record["text"] or ""), None


def _gutenberg_record(cols: dict, i: int, path: str, row: int) -> dict:
    meta = cols["METADATA"][i]
    try:
        doc_id = f"gutenberg:{json.loads(meta)['text_id']}"
    except (TypeError, ValueError, KeyError):
        doc_id = f"{path}#{row}"
    return {"id": doc_id, "text": cols["TEXT"][i], "meta": meta}


def _gutenberg_clean(record: dict, src: SourceConfig) -> tuple[str, Drop | None]:
    drop = gutenberg_keep(record["meta"], src.death_year_cutoff or 0, src.locc_prefixes)
    return ("", drop) if drop else (gutenberg_text(record["text"] or ""), None)


SOURCE_KINDS: dict[str, SourceKind] = {
    "fineweb_edu": SourceKind(
        columns=("text", "id"),
        to_record=lambda cols, i, path, row: {"id": str(cols["id"][i]), "text": cols["text"][i]},
        clean=_plain_clean,
    ),
    "cosmopedia": SourceKind(  # no id column: the file path and row identify the document
        columns=("text",),
        to_record=lambda cols, i, path, row: {"id": f"{path}#{row}", "text": cols["text"][i]},
        clean=_plain_clean,
    ),
    "gutenberg": SourceKind(
        columns=("TEXT", "METADATA"),
        to_record=_gutenberg_record,
        clean=_gutenberg_clean,
        batch_rows=32,
    ),
}
