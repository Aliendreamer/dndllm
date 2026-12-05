"""Cosmere RPG PDFs → documents and output files (design D1: extract once, then section).

Reads the source folder only; never writes there. Outputs go to `<out_dir>/` (git-ignored).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from dndllm.cosmere.config import BookConfig, CosmereConfig
from dndllm.cosmere.extract import BookExtract, ExtractRules, Signature, Slot, extract_book
from dndllm.cosmere.pdf import read_pages
from dndllm.cosmere.sections import Section, SectionRules, split_sections
from dndllm.documents import BuildError, HoldoutSettings, write_documents
from dndllm.io import write_json
from dndllm.text import est_tokens, text_sha1

SYSTEM = "Cosmere"
SOURCE = "cosmere"
NO_SETTING = "none"  # general Cosmere material: the header names no setting
PATH_SEP = " › "
MIN_VOTES, MIN_AGREEMENT = 3, 0.9  # a shape signature is learned from labelled icons (D4)
_SLUG = re.compile(r"[^a-z0-9]+")

EXTRACTOR_VERSION = 3  # bump when stage 1 changes what it writes: every cache is read again


def source_pdfs(source_dir: Path) -> list[str]:
    """Every PDF under the folder, as paths relative to it (with forward slashes)."""
    if not source_dir.is_dir():
        raise BuildError(f"source folder not found: {source_dir}")
    return sorted(p.relative_to(source_dir).as_posix() for p in source_dir.rglob("*.pdf"))


def mapped_books(cfg: CosmereConfig) -> list[BookConfig]:
    """The books to read, in config order; every PDF in the folder must be listed."""
    present = set(source_pdfs(cfg.source_dir))
    listed = {b.file for b in cfg.books}
    if unmapped := sorted(present - listed):
        raise BuildError(
            f"PDF(s) not in the config: {', '.join(unmapped)}; "
            "map them (key, title, setting, book_kind) or mark them skip"
        )
    if missing := sorted(b.file for b in cfg.books if not b.skip and b.file not in present):
        raise BuildError(f"PDF(s) in the config but not in {cfg.source_dir}: {', '.join(missing)}")
    return [b for b in cfg.books if not b.skip]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def extract_rules(cfg: CosmereConfig) -> ExtractRules:
    return ExtractRules(watermark_fonts=cfg.watermark_fonts)


def extract_cached(cfg: CosmereConfig, book: BookConfig) -> BookExtract:
    """Stage 1 for one book, from `<out_dir>/extract/<key>.json` when the PDF and rules match."""
    pdf = cfg.source_dir / book.file
    rules = extract_rules(cfg)
    stamp = {"version": EXTRACTOR_VERSION, "sha256": _sha256(pdf), "rules": asdict(rules)}
    stamp = json.loads(json.dumps(stamp))  # tuples as lists, the way the cache stores them
    path = cfg.out_dir / "extract" / f"{book.key}.json"
    if path.exists():
        try:
            saved = json.loads(path.read_text())
            if saved.get("stamp") == stamp:
                return BookExtract.from_json(saved["extract"])
        except Exception:  # noqa: BLE001 - any damaged cache is simply rebuilt
            pass
    try:
        extract = extract_book(read_pages(pdf), rules)
    except Exception as exc:  # noqa: BLE001 - name the book whatever the PDF library raises
        raise BuildError(f"{book.file}: cannot read the PDF ({exc})") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, {"stamp": stamp, "extract": extract.to_json()})
    return extract


def learn_catalog(books: list[BookExtract]) -> dict[Signature, str]:
    """Shape signature → token, from labelled icons: at least 3 votes, at least 90% agreeing."""
    votes: dict[Signature, Counter] = defaultdict(Counter)
    for book in books:
        for line in book.lines:
            for part in line.parts:
                if isinstance(part, Slot) and part.token and part.sig is not None:
                    votes[part.sig][part.token] += 1
    catalog = {}
    for sig, counts in votes.items():
        token, n = counts.most_common(1)[0]
        total = sum(counts.values())
        if total >= MIN_VOTES and n / total >= MIN_AGREEMENT:
            catalog[sig] = token
    return dict(sorted(catalog.items(), key=lambda kv: (kv[1], kv[0])))


def header(setting: str, title: str, path: tuple[str, ...]) -> str:
    system = SYSTEM if setting == NO_SETTING else f"{SYSTEM} ({setting})"
    return f"{system} · {title} · {PATH_SEP.join(path)}"


def document_id(key: str, path: tuple[str, ...], used: set[str]) -> str:
    """`<book key>.<slug of each path part>`, with -2, -3, … for a repeat within the book."""
    slug = ".".join(_SLUG.sub("-", p.lower()).strip("-") or "x" for p in path)
    base = f"{key}.{slug}"
    doc_id, n = base, 1
    while doc_id in used:
        n += 1
        doc_id = f"{base}-{n}"
    used.add(doc_id)
    return doc_id


def _document(book: BookConfig, section: Section, doc_id: str, body: str) -> dict:
    text = f"{header(book.setting, book.title, section.path)}\n\n{body}"
    return {
        "id": doc_id,
        "source": SOURCE,
        "text": text,
        "est_tokens": est_tokens(text),
        "sha1": text_sha1(text).hex(),
        "system": SYSTEM,
        "edition": "",
        "source_edition": "",
        "setting": book.setting,
        "book_kind": book.book_kind,
        "book": book.key,
        "book_title": book.title,
        "type": "Section",
        "name": PATH_SEP.join(section.path),
        "page": section.page,
        "checks_failed": sorted(section.warnings),
    }


def _icon_counts(extract: BookExtract, catalog: dict[Signature, str]) -> Counter:
    counts: Counter = Counter()
    for line in extract.lines:
        for part in line.parts:
            if isinstance(part, Slot) and not part.token and part.sig in catalog:
                counts["icons by shape"] += 1
    return counts


@dataclass
class BuildResult:
    docs: list[dict]  # every kept document, with its `holdout` set
    books: dict[str, Counter]  # book key -> its counts for the report
    catalog: dict[Signature, str]  # the learned shape catalog
    missing: list[str]  # assigned before, no longer in the books


def _chapter(doc: dict) -> str:
    return doc["name"].split(PATH_SEP)[0]


def build_documents(cfg: CosmereConfig) -> BuildResult:
    """Extract (cached), learn the icon catalog, cut sections, write documents and hold-outs."""
    books = mapped_books(cfg)
    extracts = {b.key: extract_cached(cfg, b) for b in books}
    catalog = learn_catalog(list(extracts.values()))
    rules = SectionRules.from_config(cfg)
    docs: list[dict] = []
    counts: dict[str, Counter] = {}
    seen: set[bytes] = set()
    for book in books:
        extract = extracts[book.key]
        sections, stats = split_sections(extract, rules, catalog)
        stats.update(extract.stats)
        stats.update(_icon_counts(extract, catalog))
        stats["pages"] = extract.pages
        used: set[str] = set()
        for section in sections:
            body = section.text(catalog)
            digest = text_sha1(body)
            if digest in seen:
                stats["duplicates"] += 1
                continue
            seen.add(digest)
            docs.append(_document(book, section, document_id(book.key, section.path, used), body))
        counts[book.key] = stats
    settings = HoldoutSettings(cfg.seed, cfg.val_fraction, cfg.quiz_fraction)
    missing = write_documents(cfg.out_dir, docs, settings, stratum=_chapter)
    for d in docs:
        counts[d["book"]][d["holdout"]] += 1
    return BuildResult(docs=docs, books=counts, catalog=catalog, missing=missing)
