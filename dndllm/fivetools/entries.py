"""5etools monsters, spells and items: their sources, copies and which are kept (5etools-stat-blocks
design D2, D3)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from dndllm.dnd.config import load_config as load_dnd_config
from dndllm.documents import BuildError
from dndllm.fivetools.config import FivetoolsConfig
from dndllm.fivetools.copies import REASONS, resolve
from dndllm.fivetools.files import read_json, source_edition

KINDS = ("monster", "spell", "item")
KEPT = "kept"
SKIPPED_SOURCE, IN_CANONICAL, DUPLICATE_ENTRY = "skipped source", "in canonical", "duplicate entry"
# report order of the entry counts
ENTRY_COUNTS = (KEPT, SKIPPED_SOURCE, IN_CANONICAL, DUPLICATE_ENTRY, *REASONS)
# canonical entity type -> the entry kind it covers
CANONICAL_KINDS = {
    "Monster": "monster",
    "Spell": "spell",
    "MagicItem": "item",
    "Item": "item",
    "Weapon": "item",
    "Armor": "item",
}

Entries = dict[str, list[dict]]  # kind -> its entries, in file order


@dataclass(frozen=True)
class EntrySource:
    """The mapping an entry gets from its source (an alias gets its target's)."""

    id: str  # the listed source: an alias's target
    setting: str
    title: str
    edition: str  # "2014" or "2024"
    skip: str  # reason; empty when the source is mapped
    order: int  # position in the config: an earlier source keeps a repeated entry


def entry_sources(cfg: FivetoolsConfig, index: dict) -> dict[str, EntrySource]:
    """Every source id an entry may name, with its mapping, in config order."""
    sources: dict[str, EntrySource] = {}
    for order, s in enumerate(cfg.sources):
        info = index.get(s.id)
        title = s.title or (info.name if info else s.id)
        edition = source_edition(info.published) if info else "2014"
        sources[s.id] = EntrySource(s.id, s.setting, title, edition, s.skip, order)
    for order, e in enumerate(cfg.entry_sources, len(cfg.sources)):
        if e.alias:
            sources[e.id] = sources[e.alias]
        else:
            sources[e.id] = EntrySource(e.id, e.setting, e.title, e.edition, e.skip, order)
    return sources


def read_entries(source_dir: Path) -> Entries:
    """All monsters, spells and items of the 5etools data, skipped sources included (copies may
    name a base there)."""
    entries: Entries = {kind: [] for kind in KINDS}
    for kind, folder, key in (("monster", "bestiary", "monster"), ("spell", "spells", "spell")):
        index = read_json(source_dir / folder / "index.json")
        for name in sorted(set(index.values())):
            entries[kind] += read_json(source_dir / folder / name).get(key, [])
    classes = read_json(source_dir / "spells" / "sources.json")
    for spell in entries["spell"]:
        found = classes.get(spell.get("source"), {}).get(spell.get("name"), {}).get("class", [])
        if names := list(dict.fromkeys(c["name"] for c in found)):
            spell["classes"] = names
    entries["item"] = read_json(source_dir / "items.json").get("item", [])
    entries["item"] += read_json(source_dir / "items-base.json").get("baseitem", [])
    return entries


def check_entry_sources(entries: Entries, sources: dict[str, EntrySource]) -> None:
    """Every source an entry names must be listed in the config (as a source or entry source)."""
    unlisted = Counter(e.get("source") for kind in KINDS for e in entries[kind])
    for source in sources:
        unlisted.pop(source, None)
    if unlisted:
        names = ", ".join(f"{s} ({n} entries)" for s, n in sorted(unlisted.items(), key=str))
        raise BuildError(
            f"5etools entry source(s) not in the config: {names}; add them to entry_sources "
            "(alias, setting with title and edition, or skip)"
        )


def read_canonical(dnd_config: Path) -> set[tuple[str, str, str]]:
    """(kind, lowercased name, edition) of every canonical entity the D&D build uses."""
    cfg = load_dnd_config(dnd_config)
    found = set()
    for book in cfg.books:
        if book.skip:
            continue
        for entity in read_json(cfg.source_dir / book.file).get("entities") or []:
            kind = CANONICAL_KINDS.get(entity.get("type"))
            if kind:
                edition = str(entity.get("edition", "")).removeprefix("Edition")
                found.add((kind, entity["name"].lower(), edition))
    return found


@dataclass(frozen=True)
class Entry:
    kind: str  # monster, spell or item
    data: dict  # the resolved 5etools entry
    source: EntrySource


def select_entries(
    entries: Entries, sources: dict[str, EntrySource], canonical: set[tuple[str, str, str]]
) -> tuple[list[Entry], dict[str, Counter]]:
    """The entries to build documents from, by kind and then in config order, and the counts of
    kept and skipped entries per kind (design D2)."""
    kept: list[Entry] = []
    counts: dict[str, Counter] = {kind: Counter() for kind in KINDS}
    for kind in KINDS:
        lookup = {(e["name"].lower(), e["source"].lower()): e for e in entries[kind]}
        seen: set[tuple[str, str]] = set()
        for entry in sorted(entries[kind], key=lambda e: sources[e["source"]].order):
            source = sources[entry["source"]]
            key = (entry["name"].lower(), source.edition)
            resolved, why = None, ""
            if source.skip:
                why = SKIPPED_SOURCE
            elif (kind, *key) in canonical:
                why = IN_CANONICAL
            elif key in seen:
                why = DUPLICATE_ENTRY
            else:
                resolved, why = resolve(entry, lookup)
            counts[kind][why or KEPT] += 1
            if resolved is not None:
                seen.add(key)
                kept.append(Entry(kind, resolved, source))
    return kept, counts


def read_item_types(source_dir: Path) -> dict[str, str]:
    """Item type code ("HA") -> its name ("Heavy Armor"); the first source's name wins."""
    types: dict[str, str] = {}
    for t in read_json(source_dir / "items-base.json").get("itemType", []):
        if t.get("abbreviation") and t.get("name"):
            types.setdefault(t["abbreviation"], t["name"])
    return types
