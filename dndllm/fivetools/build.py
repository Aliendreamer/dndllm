"""5etools books and adventures → documents, hold-out sets and output files.

Reads `source_dir` only; never writes there. Outputs go to `<out_dir>/` (committed encrypted).
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from dndllm.documents import PATH_SEP, BuildError, HoldoutSettings, chapter, write_documents
from dndllm.fivetools.blocks import CARDS_FILE, REF_FILES, Refs
from dndllm.fivetools.config import FivetoolsConfig, SourceConfig
from dndllm.fivetools.sections import Section, split_sections
from dndllm.text import est_tokens, text_sha1

SOURCE = "dnd_5etools"
SYSTEM = "D&D 5e"
MULTIVERSE = "Multiverse"  # the header names no setting for it
EDITION = "both"  # supplements, settings and adventures work with either rules version
EDITION_2024_FROM = "2024-09-17"  # the 2024 Player's Handbook release (design D7)
INDEXES = {"book": "books.json", "adventure": "adventures.json"}
UNLOCK = "if this checkout is encrypted, unlock it with `git-crypt unlock <key file>`"


@dataclass(frozen=True)
class SourceInfo:
    id: str
    kind: str  # "book" | "adventure"
    name: str
    published: str  # YYYY-MM-DD


def source_edition(published: str) -> str:
    return "2024" if published >= EDITION_2024_FROM else "2014"


def data_file(source_dir: Path, info: SourceInfo) -> Path:
    return source_dir / info.kind / f"{info.kind}-{info.id.lower()}.json"


def _read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise BuildError(f"{path} not found") from exc
    except (UnicodeDecodeError, ValueError) as exc:
        raise BuildError(f"{path} is not readable JSON; {UNLOCK}") from exc


def read_index(source_dir: Path) -> dict[str, SourceInfo]:
    """Every book and adventure the 5etools indexes list, by id."""
    if not source_dir.is_dir():
        raise BuildError(f"5etools folder not found: {source_dir}")
    index = {}
    for kind, name in INDEXES.items():
        for entry in _read_json(source_dir / name)[kind]:
            index[entry["id"]] = SourceInfo(
                entry["id"], kind, entry["name"], entry.get("published", "")
            )
    return index


def read_refs(source_dir: Path) -> Refs:
    """The recipes, crochet patterns and decks that books point to (all three files required)."""
    names = {name for name, _ in REF_FILES.values()} | {CARDS_FILE}
    return Refs({name: _read_json(source_dir / name) for name in sorted(names)})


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
        "type": "Section",
        "name": PATH_SEP.join(section.path),
        "page": section.page,
        "checks_failed": sorted(section.warnings),
    }


@dataclass
class BuildResult:
    docs: list[dict]  # every kept document, with its `holdout` set
    sources: dict[str, Counter]  # source id -> its counts for the report
    warnings: Counter  # warning -> number of documents with it
    skipped: list[tuple[str, str, str]]  # (id, 5etools name, reason)
    missing: list[str]  # assigned before, no longer among the documents


def build_documents(cfg: FivetoolsConfig) -> BuildResult:
    """Read every mapped source, cut sections, drop duplicates, write documents and hold-outs."""
    index = read_index(cfg.source_dir)
    mapped = mapped_sources(cfg, index)
    refs = read_refs(cfg.source_dir)
    docs: list[dict] = []
    counts: dict[str, Counter] = {}
    warnings: Counter = Counter()
    seen: set[bytes] = set()
    for source, info in mapped:
        data = _read_json(data_file(cfg.source_dir, info))
        sections, stats = split_sections(data.get("data", []), cfg.max_tokens, refs)
        used: set[str] = set()
        for section in sections:
            digest = text_sha1(section.body)
            if digest in seen:
                stats["duplicates"] += 1
                continue
            seen.add(digest)
            docs.append(_document(source, info, section, document_id(info.id, section.path, used)))
            warnings.update(section.warnings)
        counts[info.id] = stats
    settings = HoldoutSettings(cfg.seed, cfg.val_fraction, cfg.quiz_fraction)
    missing = write_documents(cfg.out_dir, docs, settings, stratum=chapter)
    for d in docs:
        counts[d["book"]][d["holdout"]] += 1
    skipped = [(s.id, index[s.id].name, s.skip) for s in cfg.sources if s.skip]
    return BuildResult(docs, counts, warnings, skipped, missing)
