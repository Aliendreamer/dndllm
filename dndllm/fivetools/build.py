"""5etools books and adventures → documents, hold-out sets and output files.

Reads `source_dir` only; never writes there. Outputs go to `<out_dir>/` (committed encrypted).
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from dndllm.documents import PATH_SEP, BuildError, HoldoutSettings, chapter, write_documents
from dndllm.fivetools.blocks import CARDS_FILE, REF_FILES, Refs
from dndllm.fivetools.config import FivetoolsConfig, SourceConfig
from dndllm.fivetools.copies import PROVENANCE
from dndllm.fivetools.entries import (
    Entry,
    check_entry_sources,
    entry_sources,
    read_canonical,
    read_entries,
    read_item_types,
    select_entries,
)
from dndllm.fivetools.files import FIELDS, SECTION, read_json, source_edition
from dndllm.fivetools.sections import Section, split_sections
from dndllm.fivetools.statblocks import entry_text, item_type
from dndllm.io import write_atomic
from dndllm.qa.templates import ARMOR_TYPES, NO_RARITY
from dndllm.text import est_tokens, text_sha1

SOURCE = "dnd_5etools"
SYSTEM = "D&D 5e"
MULTIVERSE = "Multiverse"  # the header names no setting for it
EDITION = "both"  # supplements, settings and adventures work with either rules version
INDEXES = {"book": "books.json", "adventure": "adventures.json"}


@dataclass(frozen=True)
class SourceInfo:
    id: str
    kind: str  # "book" | "adventure"
    name: str
    published: str  # YYYY-MM-DD


def data_file(source_dir: Path, info: SourceInfo) -> Path:
    return source_dir / info.kind / f"{info.kind}-{info.id.lower()}.json"


def read_index(source_dir: Path) -> dict[str, SourceInfo]:
    """Every book and adventure the 5etools indexes list, by id."""
    if not source_dir.is_dir():
        raise BuildError(f"5etools folder not found: {source_dir}")
    index = {}
    for kind, name in INDEXES.items():
        for entry in read_json(source_dir / name)[kind]:
            index[entry["id"]] = SourceInfo(
                entry["id"], kind, entry["name"], entry.get("published", "")
            )
    return index


def read_refs(source_dir: Path) -> Refs:
    """The recipes, crochet patterns and decks that books point to (all three files required)."""
    names = {name for name, _ in REF_FILES.values()} | {CARDS_FILE}
    return Refs({name: read_json(source_dir / name) for name in sorted(names)})


def mapped_sources(
    cfg: FivetoolsConfig, index: dict[str, SourceInfo]
) -> list[tuple[SourceConfig, SourceInfo]]:
    """The sources to read, in config order; every index entry must be listed."""
    listed = {s.id for s in cfg.sources}
    if unlisted := [i for i in index if i not in listed]:
        raise BuildError(
            f"5etools source(s) not in the config: {', '.join(unlisted)}; "
            "map them (setting, book_kind) or mark them skip"
        )
    if unknown := [s.id for s in cfg.sources if s.id not in index]:
        raise BuildError(
            f"source(s) in the config but not in the 5etools indexes: {', '.join(unknown)}"
        )
    mapped = [(s, index[s.id]) for s in cfg.sources if not s.skip]
    if missing := [s.id for s, info in mapped if not data_file(cfg.source_dir, info).is_file()]:
        raise BuildError(f"source(s) with no data file in {cfg.source_dir}: {', '.join(missing)}")
    return mapped


def header(setting: str, title: str, path: tuple[str, ...]) -> str:
    system = SYSTEM if setting == MULTIVERSE else f"{SYSTEM} ({setting})"
    return f"{system} · {title} · {PATH_SEP.join(path)}"


def document_id(source_id: str, path: tuple[str, ...], used: set[str]) -> str:
    """`<source id>/<heading path>`, with ` #2`, ` #3`, … for a repeated path in the source."""
    base = f"{source_id}/{PATH_SEP.join(path)}"
    doc_id, n = base, 1
    while doc_id in used:
        n += 1
        doc_id = f"{base} #{n}"
    used.add(doc_id)
    return doc_id


def _document(source: SourceConfig, info: SourceInfo, section: Section, doc_id: str) -> dict:
    title = source.title or info.name
    text = f"{header(source.setting, title, section.path)}\n\n{section.body}"
    return {
        "id": doc_id,
        "source": SOURCE,
        "text": text,
        "est_tokens": est_tokens(text),
        "sha1": text_sha1(text).hex(),
        "system": SYSTEM,
        "edition": EDITION,
        "source_edition": source_edition(info.published),
        "setting": source.setting,
        "book_kind": source.book_kind,
        "book": info.id,
        "book_title": title,
        "type": SECTION,
        "name": PATH_SEP.join(section.path),
        "page": section.page,
        "checks_failed": sorted(section.warnings),
    }


ENTRY_KINDS = {  # kind -> (heading in the document path, book kind)
    "monster": ("Bestiary", "bestiary"),
    "spell": ("Spells", "spells"),
    "item": ("Items", "items"),
}


def entry_type(kind: str, data: dict) -> str:
    """The document type, named like the canonical entity types (design D4)."""
    if kind == "monster":
        return "Monster"
    if kind == "spell":
        return "Spell"
    if data.get("weaponCategory"):
        return "Weapon"
    if item_type(data) in ARMOR_TYPES:
        return "Armor"
    return "Item" if str(data.get("rarity", "")).lower() in NO_RARITY else "MagicItem"


def _entry_document(
    entry: Entry, path: tuple[str, str], body: str, warnings: set[str], doc_id: str
) -> dict:
    source, data = entry.source, entry.data
    text = f"{header(source.setting, source.title, path)}\n\n{body}"
    page = data.get("page")
    return {
        "id": doc_id,
        "source": SOURCE,
        "text": text,
        "est_tokens": est_tokens(text),
        "sha1": text_sha1(text).hex(),
        "system": SYSTEM,
        "edition": EDITION,
        "source_edition": source.edition,
        "setting": source.setting,
        "book_kind": ENTRY_KINDS[entry.kind][1],
        "book": source.id,
        "book_title": source.title,
        "type": entry_type(entry.kind, data),
        "name": data["name"],
        "page": page if isinstance(page, int) else None,
        "checks_failed": sorted(warnings),
    }


def entry_fields(data: dict) -> dict:
    """The entry's structured fields, as the canonical entities keep them: no provenance."""
    return {
        k: v
        for k, v in data.items()
        if k not in PROVENANCE and k not in ("name", "source") and not k.startswith("_")
    }


def write_fields(out_dir: Path, fields: dict[str, dict]) -> None:
    lines = [
        json.dumps({"id": i, "fields": fields[i]}, sort_keys=True, ensure_ascii=False)
        for i in sorted(fields)
    ]
    write_atomic(out_dir / FIELDS, lambda p: p.write_text("".join(f"{line}\n" for line in lines)))


def stratum(doc: dict) -> str:
    """Hold-out strata within a source: chapters for sections, types for entries (D6)."""
    return chapter(doc) if doc["type"] == SECTION else doc["type"]


@dataclass
class BuildResult:
    docs: list[dict]  # every kept document, with its `holdout` set
    sources: dict[str, Counter]  # source id -> its counts for the report
    warnings: Counter  # warning -> number of documents with it
    skipped: list[tuple[str, str, str]]  # (id, 5etools name, reason)
    missing: list[str]  # assigned before, no longer among the documents
    entries: dict[str, Counter] = field(default_factory=dict)  # kind -> kept and skip reasons


def build_documents(cfg: FivetoolsConfig) -> BuildResult:
    """Read every mapped source, cut sections, drop duplicates, write documents and hold-outs."""
    index = read_index(cfg.source_dir)
    mapped = mapped_sources(cfg, index)
    refs = read_refs(cfg.source_dir)
    docs: list[dict] = []
    counts: dict[str, Counter] = defaultdict(Counter)
    warnings: Counter = Counter()
    seen: set[bytes] = set()
    used: dict[str, set[str]] = defaultdict(set)  # source id -> its document ids, both kinds
    for source, info in mapped:
        data = read_json(data_file(cfg.source_dir, info))
        sections, stats = split_sections(data.get("data", []), cfg.max_tokens, refs)
        for section in sections:
            digest = text_sha1(section.body)
            if digest in seen:
                stats["duplicates"] += 1
                continue
            seen.add(digest)
            doc_id = document_id(info.id, section.path, used[info.id])
            docs.append(_document(source, info, section, doc_id))
            warnings.update(section.warnings)
        counts[info.id] = stats
    sources = entry_sources(cfg, index)
    entries = read_entries(cfg.source_dir)
    check_entry_sources(entries, sources)
    kept, entry_counts = select_entries(entries, sources, read_canonical(cfg.dnd_config))
    item_types = read_item_types(cfg.source_dir)
    fields: dict[str, dict] = {}
    for entry in kept:
        lines, entry_warnings = entry_text(entry.kind, entry.data, item_types)
        body = "\n".join(lines)
        stats = counts[entry.source.id]
        digest = text_sha1(f"{entry.data['name']}\n{body}")  # same block, other name: kept
        if digest in seen:
            stats["duplicates"] += 1
            continue
        seen.add(digest)
        path = (ENTRY_KINDS[entry.kind][0], entry.data["name"])
        doc_id = document_id(entry.source.id, path, used[entry.source.id])
        docs.append(_entry_document(entry, path, body, entry_warnings, doc_id))
        warnings.update(entry_warnings)
        fields[doc_id] = entry_fields(entry.data)
    settings = HoldoutSettings(cfg.seed, cfg.val_fraction, cfg.quiz_fraction)
    missing = write_documents(cfg.out_dir, docs, settings, stratum=stratum)
    write_fields(cfg.out_dir, fields)
    for d in docs:
        counts[d["book"]][d["holdout"]] += 1
    skipped = [(s.id, index[s.id].name, s.skip) for s in cfg.sources if s.skip]
    return BuildResult(docs, dict(counts), warnings, skipped, missing, entry_counts)
