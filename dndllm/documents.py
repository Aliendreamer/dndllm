"""Training documents shared by every system: building one, the hold-out sets, the files.

Hold-out sets (validation and quiz) are stratified, seeded and append-only:
- Per book, the set sizes are `round(n × fraction)` over the documents not assigned yet, split
  over the strata (D&D: entity type; Cosmere: chapter) by largest remainder.
- Within a stratum, documents are ranked by sha256(seed:id): a fixed order, independent of the
  order they were read in.
- Every document is recorded (train too). Recorded assignments never change; new documents are
  assigned by the same rule, and `holdout.json` refuses a changed seed or fraction.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass
from operator import itemgetter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from dndllm.io import write_atomic, write_json
from dndllm.text import est_tokens, text_sha1

TRAIN, VAL, QUIZ = "train", "val", "quiz"
DOCUMENTS, VALIDATION, HOLDOUT = "documents.parquet", "validation.parquet", "holdout.json"
SCHEMA = pa.schema(
    [
        ("id", pa.string()),
        ("source", pa.string()),
        ("text", pa.string()),
        ("est_tokens", pa.int64()),
        ("sha1", pa.string()),
        ("system", pa.string()),
        ("edition", pa.string()),
        ("source_edition", pa.string()),
        ("setting", pa.string()),
        ("book_kind", pa.string()),
        ("book", pa.string()),
        ("book_title", pa.string()),
        ("type", pa.string()),
        ("name", pa.string()),
        ("page", pa.int64()),
        ("checks_failed", pa.list_(pa.string())),
        ("holdout", pa.string()),
    ]
)

Stratum = Callable[[dict], str]
by_type: Stratum = itemgetter("type")


class BuildError(RuntimeError):
    """The documents cannot be built as configured; the message says why."""


def header_line(system: str, title: str, name: str, qualifier: str = "") -> str:
    """A document's first line; `qualifier` is the edition or setting, when it has one."""
    if qualifier:
        system = f"{system} ({qualifier})"
    return f"{system} · {title} · {name}"


def unique_id(base: str, used: set[str], sep: str) -> str:
    """`base`, or `base` + `sep` + 2, 3, … when it is taken; adds the id to `used`."""
    doc_id, n = base, 1
    while doc_id in used:
        n += 1
        doc_id = f"{base}{sep}{n}"
    used.add(doc_id)
    return doc_id


def make_document(header: str, body: str, **fields: object) -> dict:
    """One `SCHEMA` row, all but `holdout`: that is set when the documents are written.

    `fields` are the columns not computed from the text; a missing or unknown one is an error
    here, because the parquet writer would silently store null or drop it.
    """
    text = f"{header}\n\n{body}"
    doc = {
        **fields,
        "text": text,
        "est_tokens": est_tokens(text),
        "sha1": text_sha1(text).hex(),
    }
    if wrong := set(doc) ^ (set(SCHEMA.names) - {"holdout"}):
        raise TypeError(f"document fields missing or unknown: {', '.join(sorted(wrong))}")
    return doc


@dataclass(frozen=True)
class HoldoutSettings:
    """What the hold-out sets are drawn with; stored in holdout.json and never changed."""

    seed: int
    val_fraction: float
    quiz_fraction: float


def largest_remainder(total: int, counts: dict[str, int]) -> dict[str, int]:
    """Split `total` over the keys in proportion to `counts`; ties go to the larger, then by key."""
    n = sum(counts.values())
    if not n or not total:
        return dict.fromkeys(counts, 0)
    quotas = {k: total * c / n for k, c in counts.items()}
    share = {k: math.floor(q) for k, q in quotas.items()}
    left = total - sum(share.values())
    for k in sorted(counts, key=lambda k: (-(quotas[k] - share[k]), -counts[k], k))[:left]:
        share[k] += 1
    return share


def rank(seed: int, key: str) -> str:
    """A seeded, stable sort key: the same seed always orders the same keys the same way."""
    return hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()


PATH_SEP = " › "  # between the headings of a section document's name


def chapter(doc: dict) -> str:
    """A section document's top heading (its chapter)."""
    return doc["name"].split(PATH_SEP)[0]


def _pick(docs: list[dict], size: int, seed: int, stratum: Stratum) -> list[str]:
    """`size` ids from `docs`, spread over the strata, lowest seeded rank first within each."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for d in docs:
        groups[stratum(d)].append(d)
    split = largest_remainder(size, {k: len(ds) for k, ds in groups.items()})
    picked = []
    for key, ds in groups.items():
        ranked = sorted(ds, key=lambda d: rank(seed, d["id"]))
        picked += [d["id"] for d in ranked[: split[key]]]
    return picked


def assign(
    docs: list[dict],
    existing: dict[str, str],
    seed: int,
    val_fraction: float,
    quiz_fraction: float,
    stratum: Stratum = by_type,
) -> tuple[dict[str, str], list[str]]:
    """(all assignments: old ones unchanged plus new ones, ids assigned before but now missing)."""
    assignments = dict(existing)
    by_book: dict[str, list[dict]] = defaultdict(list)
    for d in docs:
        if d["id"] not in existing:
            by_book[d["book"]].append(d)
    for new in by_book.values():
        for doc_id in _pick(new, round(len(new) * val_fraction), seed, stratum):
            assignments[doc_id] = VAL
        eligible = [d for d in new if d["id"] not in assignments and not d["checks_failed"]]
        size = min(round(len(new) * quiz_fraction), len(eligible))
        for doc_id in _pick(eligible, size, seed, stratum):
            assignments[doc_id] = QUIZ
        for d in new:  # every document is recorded, so a rebuild never re-draws it
            assignments.setdefault(d["id"], TRAIN)
    present = {d["id"] for d in docs}
    missing = sorted(i for i in existing if i not in present)
    return dict(sorted(assignments.items())), missing


def _existing_assignments(out_dir: Path, settings: HoldoutSettings) -> dict[str, str]:
    path = out_dir / HOLDOUT
    if not path.exists():
        return {}
    want = asdict(settings)
    try:
        saved = json.loads(path.read_text())
        found = {k: saved[k] for k in want}
        assignments = dict(saved["assignments"])
    except (ValueError, KeyError, TypeError) as exc:
        raise BuildError(f"{path} is damaged ({exc}); restore it or delete {out_dir}") from exc
    if found != want:
        raise BuildError(
            f"{path} was made with {found}, the config has {want}; hold-out sets never change. "
            f"Restore the config, or delete {out_dir} to draw new sets on purpose."
        )
    return assignments


def write_table(path: Path, rows: list[dict]) -> None:
    table = pa.Table.from_pylist(rows, schema=SCHEMA)
    write_atomic(path, lambda p: pq.write_table(table, p, compression="zstd"))


def write_documents(
    out_dir: Path, docs: list[dict], settings: HoldoutSettings, stratum: Stratum = by_type
) -> list[str]:
    """Extend the hold-out sets, set each document's `holdout`, write the three files atomically.

    Returns the ids assigned before that are no longer among `docs`.
    """
    assignments, missing = assign(
        docs,
        _existing_assignments(out_dir, settings),
        settings.seed,
        settings.val_fraction,
        settings.quiz_fraction,
        stratum,
    )
    for d in docs:
        d["holdout"] = assignments[d["id"]]
    out_dir.mkdir(parents=True, exist_ok=True)
    write_table(out_dir / DOCUMENTS, [d for d in docs if d["holdout"] != VAL])
    write_table(out_dir / VALIDATION, [d for d in docs if d["holdout"] == VAL])
    write_json(out_dir / HOLDOUT, {**asdict(settings), "assignments": assignments})
    return missing
