"""Canonical D&D entities → documents (header + cleaned page text + metadata) and output files.

Reads the source folder only; never writes there. Outputs go to `<out_dir>/` (git-ignored).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from dndllm.dnd.clean import clean_page
from dndllm.dnd.config import BookConfig, DndConfig
from dndllm.dnd.facts import facts_for, item_type_names, place_tables, table_body
from dndllm.documents import (
    BuildError,
    HoldoutSettings,
    header_line,
    make_document,
    write_documents,
)
from dndllm.text import text_sha1

SYSTEM = "D&D 5e"
SOURCE = "dnd"
BOTH = "both"  # supplements and setting books work with either edition's core rules
_TYPE_LABELS = {"DiseasePoison": "Disease/Poison", "VehicleMount": "Vehicle/Mount"}
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")


@dataclass
class CollectReport:
    drops: Counter = field(default_factory=Counter)  # reason -> count
    skipped: dict[str, str] = field(default_factory=dict)  # file -> reason
    facts: Counter = field(default_factory=Counter)  # entity type -> documents with facts
    tables: Counter = field(default_factory=Counter)  # "owned" / "standalone" -> count
    unrendered: Counter = field(default_factory=Counter)  # field:/table:/tag:/entry: -> docs


def book_files(source_dir: Path) -> list[str]:
    """Book files in the folder (`<name>.json`); side files like `x.report.json` are skipped."""
    if not source_dir.is_dir():
        raise BuildError(f"source folder not found: {source_dir}")
    return sorted(p.name for p in source_dir.glob("*.json") if p.name.count(".") == 1)


def type_label(etype: str) -> str:
    return _TYPE_LABELS.get(etype) or _CAMEL.sub(" ", etype)


def clean_name(name: str, label: str) -> str:
    name = " ".join(name.split())
    tag = f"[{label}]"
    return name[: -len(tag)].rstrip() if name.lower().endswith(tag.lower()) else name


def _document(book: BookConfig, entity: dict, body: str) -> dict:
    """An entity's document; also used for standalone tables (shaped like an entity)."""
    label = type_label(entity["type"])
    name = clean_name(entity["name"], label)
    source_edition = entity["edition"].removeprefix("Edition")
    # only the core books are edition-specific; the header names the edition just for them
    edition = source_edition if book.book_kind == "core" else BOTH
    qualifier = edition if edition != BOTH else ""
    return make_document(
        header=header_line(SYSTEM, book.title, f"{label}: {name}", qualifier),
        body=body,
        id=entity["id"],
        source=SOURCE,
        system=SYSTEM,
        edition=edition,
        source_edition=source_edition,
        setting=book.setting,
        book_kind=book.book_kind,
        book=entity["sourceBook"],
        book_title=book.title,
        type=entity["type"],
        name=name,
        page=int(entity.get("page") or 0),
        checks_failed=[c["name"] for c in entity.get("checks") or [] if not c.get("passed")],
    )


def _table_entity(book_info: dict, table: dict) -> dict:
    """A standalone book table in the shape `_document` reads (design D5)."""
    return {
        "id": table["id"],
        "type": "Table",
        "name": table["name"],
        "edition": book_info["edition"],
        "sourceBook": book_info["sourceBook"],
    }


def collect_documents(cfg: DndConfig) -> tuple[list[dict], CollectReport]:
    """One document per reviewed entity with text, in config book order; drops counted."""
    present = set(book_files(cfg.source_dir))
    listed = {b.file for b in cfg.books}
    if unmapped := sorted(present - listed):
        raise BuildError(
            f"book file(s) not in the config: {', '.join(unmapped)}; "
            "map them (title, setting, book_kind) or mark them skip"
        )
    if missing := sorted(b.file for b in cfg.books if not b.skip and b.file not in present):
        raise BuildError(
            f"book file(s) in the config but not in {cfg.source_dir}: {', '.join(missing)}"
        )
    report = CollectReport()
    docs, seen, ids = [], set(), set()
    item_types: dict[str, str] = {}  # earlier books name item types a later book lacks

    def keep(book_file: str, doc: dict) -> None:
        if doc["id"] in ids:
            raise BuildError(f"{book_file}: entity id {doc['id']} is used twice")
        ids.add(doc["id"])
        docs.append(doc)

    for book in cfg.books:
        if book.skip:
            report.skipped[book.file] = book.skip
            continue
        try:
            data = json.loads((cfg.source_dir / book.file).read_text(encoding="utf-8"))
            entities = data.get("entities") or []
            tables = data.get("tables") or []
        except (OSError, ValueError, AttributeError) as exc:
            raise BuildError(f"{book.file}: not a readable book file ({exc})") from exc
        item_types = {**item_types, **item_type_names(tables)}
        placement = place_tables(book.file, tables, entities)
        kept_owners = set()
        for entity in entities:
            if entity.get("disposition") == "Declined":
                report.drops["declined"] += 1
                continue
            body = clean_page(entity.get("canonicalText") or "")
            if not body:
                report.drops["empty"] += 1
                continue
            digest = text_sha1(body)  # duplicates on the page text alone
            if digest in seen:
                report.drops["duplicate"] += 1
                continue
            seen.add(digest)
            unrendered: set[str] = set()
            owned = placement.owned.get(entity.get("id", ""), [])
            facts = facts_for(entity, owned, item_types, unrendered)
            report.unrendered.update(unrendered)
            if facts:
                body += "\n\nFacts:\n" + "\n".join(facts)
            try:
                doc = _document(book, entity, body)
            except KeyError as exc:
                raise BuildError(
                    f"{book.file}: entity {entity.get('id', '?')} has no {exc} field"
                ) from exc
            if facts:
                report.facts[doc["type"]] += 1
            keep(book.file, doc)
            if owned:
                kept_owners.add(doc["id"])
                report.tables["owned"] += len(owned)
        # a table whose owner has no document (duplicate, empty) stands alone instead
        lost = [t for oid, ts in placement.owned.items() if oid not in kept_owners for t in ts]
        for table in placement.standalone + lost:
            unrendered = set()
            body = table_body(table, unrendered)
            report.unrendered.update(unrendered)
            if not body or text_sha1(body) in seen:
                continue
            seen.add(text_sha1(body))
            keep(book.file, _document(book, _table_entity(data["book"], table), body))
            report.tables["standalone"] += 1
    return docs, report


@dataclass
class BuildResult:
    docs: list[dict]  # every kept document, with its `holdout` set
    report: CollectReport
    missing: list[str]  # assigned before, no longer in the books


def build_documents(cfg: DndConfig) -> BuildResult:
    """Collect the documents, extend the hold-out sets, write the outputs (all atomically)."""
    docs, report = collect_documents(cfg)
    settings = HoldoutSettings(cfg.seed, cfg.val_fraction, cfg.quiz_fraction)
    missing = write_documents(cfg.out_dir, docs, settings)
    return BuildResult(docs=docs, report=report, missing=missing)
