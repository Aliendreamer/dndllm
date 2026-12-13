"""A small synthetic canonical folder in the real schema, for offline D&D document tests.

All text is invented: the real books are copyrighted and never used by tests.
"""

from __future__ import annotations

import json
from pathlib import Path

# --- invented page texts, in both layouts the real data has ---

SPELL_2024 = (
    "Frost Burst\n"
    "Level 2 Evocation (Druid, Wizard)\n"
    "Casting Time: Action\n"
    "Range: 60 feet\n"
    "Components: V, S, M (a chip of blue glass)\n"
    "Duration: Instantaneous\n"
    "A spray of frost bursts from a point you choose\n"
    "within range. Each creature in a 10-foot Sphere\n"
    "makes a Constitution saving throw, taking 3d6\n"
    "Cold damage on a failed save or half as much dam-\n"
    "age on a successful one.\n"
    "Using a Higher-Level Spell Slot. The damage in-\n"
    "creases by 1d6 for each spell slot level above 2."
)

SPELL_2014 = (
    "Frost Burst\n"
    "2nd-level evocation\n"
    "Casting Time: 1 action\n"
    "Range: 60 feet\n"
    "Components: V, S, M (a chip of blue glass)\n"
    "Duration: Instantaneous\n"
    "A spray of frost bursts from a point you choose within range. Each creature in a 10-foot-"
    "radius sphere must make a Constitution saving throw, taking 3d6 cold damage on a failed save."
)

MONSTER = (
    "Cave Goat\n"
    "Medium Beast, Unaligned\n"
    "AC 12 Initiative +2 (12)\n"
    "HP 13 (2d8 + 4)\n"
    "Speed 40 ft., Climb 30 ft.\n"
    "MOD SAVE MOD SAVE MOD SAVE\n"
    "Str 14 +2 +2 Dex 14 +2 +2 Con 14 +2 +2\n"
    "Int 2 -4 -4 Wis 11 +0 +0 Cha 5 -3 -3\n"
    "Skills Perception +2\n"
    "Senses Darkvision 30 ft., Passive Perception 12\n"
    "Languages None\n"
    "CR 1/4 (XP 50; PB +2)\n"
    "Actions\n"
    "Headbutt. Melee Attack Roll: +4, reach 5 ft. Hit: 5\n"
    "(1d6 + 2) Bludgeoning damage, and the target can't\n"
    "take Reactions until the start of its next turn."
)

RULE = (
    "Resting by a Campfire\n"
    "A campfire lets a party rest in the cold without exhaustion. Lighting one takes 10 minutes.\n"
    "Smoke. A campfire can be seen from a mile away at night, which can draw unwanted attention."
)

LORE_WITH_BULLETS = (
    "The Lantern Guild\n"
    "Members of the guild keep three promises\n"
    "that they repeat at every meeting of the guild:\n"
    "• Keep the lamps lit.\n"
    "• Share the road.\n"
    "• Never sell a map twice."
)

SETTING_LORE = (
    "The Glass Coast\n"
    "Along the Glass Coast, the sand was fused into green glass during an old war, and "
    "nothing grows "
    "there except salt grass."
)


def entity(
    eid: str,
    etype: str,
    name: str,
    book: str,
    edition: str,
    text: str,
    *,
    page: int = 1,
    disposition: str | None = "Accepted",
    failed: tuple[str, ...] = (),
) -> dict:
    e = {
        "id": eid,
        "type": etype,
        "name": name,
        "sourceBook": book,
        "edition": edition,
        "page": page,
        "canonicalText": text,
        "fields": {},
        "needsReview": False,
        "checks": [{"name": c, "passed": False, "reason": "fixture"} for c in failed]
        + [{"name": "text-present", "passed": True, "reason": ""}],
    }
    if disposition is not None:
        e["disposition"] = disposition
    return e


def _book(code: str, edition: str, display: str, entities: list[dict]) -> dict:
    return {
        "schemaVersion": 2,
        "book": {"sourceBook": code, "edition": edition, "fileHash": "x", "displayName": display},
        "entities": entities,
        "tables": [],
        "choiceSets": [],
    }


def make_canonical_folder(root: Path) -> Path:
    """The standard fixture folder: 3 books, a skipped file, an empty file and side files."""
    root.mkdir(parents=True, exist_ok=True)
    e24, e14 = "Edition2024", "Edition2014"
    books = {
        "core24.json": _book(
            "XPHB",
            e24,
            "Players Book 2024",
            [
                entity(
                    "core24.spell.frost-burst",
                    "Spell",
                    "Frost Burst",
                    "XPHB",
                    e24,
                    SPELL_2024,
                    page=10,
                ),
                entity(
                    "core24.monster.cave-goat",
                    "Monster",
                    "Cave Goat",
                    "XPHB",
                    e24,
                    MONSTER,
                    page=20,
                ),
                entity(
                    "core24.rule.campfire",
                    "Rule",
                    "Resting by a Campfire",
                    "XPHB",
                    e24,
                    RULE,
                    page=30,
                    failed=("text-complete",),
                ),
                entity(
                    "core24.lore.trimmed",
                    "Lore",
                    "Campfire (trimmed text)",
                    "XPHB",
                    e24,
                    RULE[:60],
                    disposition="Declined",
                ),
                entity("core24.item.blank", "Item", "Blank Item", "XPHB", e24, "   \n "),
                entity(
                    "core24.condition.chilled",
                    "Condition",
                    "Chilled [Condition]",
                    "XPHB",
                    e24,
                    "Chilled [Condition]\nWhile Chilled, your Speed is halved.",
                ),
            ],
        ),
        "core14.json": _book(
            "PHB",
            e14,
            "PlayerHandbook 2014",
            [
                entity(
                    "core14.spell.frost-burst",
                    "Spell",
                    "Frost Burst",
                    "PHB",
                    e14,
                    SPELL_2014,
                    page=11,
                ),
                entity(
                    "core14.lore.guild",
                    "Lore",
                    "The Lantern Guild",
                    "PHB",
                    e14,
                    LORE_WITH_BULLETS,
                    page=5,
                ),
                entity(
                    "core14.rule.campfire-copy", "Rule", "Resting by a Campfire", "PHB", e14, RULE
                ),
                entity(
                    "core14.magicitem.lamp",
                    "MagicItem",
                    "Lamp\tof  Embers",
                    "PHB",
                    e14,
                    "Lamp of Embers\nWondrous item, uncommon\nThis lamp never goes out.",
                ),
            ],
        ),
        "setting14.json": _book(
            "GCG",
            e14,
            "Glass Coast Guide",
            [
                entity(
                    "setting14.lore.glass-coast",
                    "Lore",
                    "The Glass Coast",
                    "GCG",
                    e14,
                    SETTING_LORE,
                ),
            ],
        ),
        "srd.json": _book(
            "System Reference Document",
            e14,
            "System Reference Document",
            [
                entity(
                    "srd.spell.x",
                    "Spell",
                    "X",
                    "System Reference Document",
                    e14,
                    "",
                    disposition=None,
                ),
            ],
        ),
        "slice.json": _book("PHB", e14, "PlayerHandbook 2014", []),
    }
    for name, data in books.items():
        (root / name).write_text(json.dumps(data))
    (root / "core24.report.json").write_text("{}")
    (root / "core24.overrides.json").write_text("{}")
    (root / "core14.json.bak").write_text("not json")
    return root


def config_dict(source: Path, out: Path, books: list[dict] | None = None) -> dict:
    """The fixture config in YAML shape (core books first: they win duplicate bodies)."""
    return {
        "source_dir": str(source),
        "out_dir": str(out),
        "seed": 11,
        "val_fraction": 0.02,
        "quiz_fraction": 0.05,
        "books": books
        if books is not None
        else [
            {
                "file": "core24.json",
                "title": "Player's Handbook",
                "setting": "Multiverse",
                "book_kind": "core",
            },
            {
                "file": "core14.json",
                "title": "Player's Handbook",
                "setting": "Multiverse",
                "book_kind": "core",
            },
            {
                "file": "setting14.json",
                "title": "Glass Coast Guide",
                "setting": "Glass Coast",
                "book_kind": "setting",
            },
            {"file": "srd.json", "skip": "no page text; duplicates the core books"},
            {"file": "slice.json", "skip": "empty"},
        ],
    }


def make_large_folder(
    root: Path, n_books: int = 3, per_book: int = 600, failed_every: int = 7
) -> tuple[Path, list[dict]]:
    """Bigger synthetic books for hold-out statistics; returns the folder and its book config."""
    root.mkdir(parents=True, exist_ok=True)
    types = ("Lore", "Monster", "Spell", "Rule", "MagicItem")
    books = []
    for b in range(n_books):
        edition = "Edition2024" if b % 2 else "Edition2014"
        code = f"BK{b}"
        ents = []
        for i in range(per_book):
            etype = types[i % len(types)] if i % 10 else "Lore"
            text = f"Entry {b}-{i}\nThis invented entry number {i} of book {b} is about {etype}."
            ents.append(
                entity(
                    f"bk{b}.{etype.lower()}.e{i}",
                    etype,
                    f"Entry {i}",
                    code,
                    edition,
                    text,
                    failed=("text-complete",) if i % failed_every == 0 else (),
                )
            )
        (root / f"bk{b}.json").write_text(json.dumps(_book(code, edition, code, ents)))
        books.append(
            {
                "file": f"bk{b}.json",
                "title": f"Book {b}",
                "setting": "Multiverse",
                "book_kind": "supplement",
            }
        )
    return root, books


# --- structured fields and book tables (dnd-structured-facts) ---

ROGUE_TEXT = "Rogue\nRogues rely on skill and stealth.\nLevel Proficiency Sneak 5th +3 3P6"


def book_table(tid: str, name: str, columns: list[str], rows: list[list[str]]) -> dict:
    cells = [{"cells": [{"value": v, "provenance": {}} for v in row]} for row in rows]
    return {"id": tid, "name": name, "columns": columns, "rows": cells}


def add_facts_book(canonical):
    """Extra entities and tables on the 2024 fixture book."""
    path = canonical / "core24.json"
    data = json.loads(path.read_text())
    rogue = entity("core24.class.rogue", "Class", "Rogue", "XPHB", "Edition2024", ROGUE_TEXT)
    rogue["fields"] = {
        "hd": {"number": 1, "faces": 8},
        "proficiency": ["dex", "int"],
        "classTableGroups": [{"colLabels": ["Sneak Attack"], "rows": [["3d6"]]}],
    }
    twin = entity("core24.class.twin", "Class", "Twin", "XPHB", "Edition2024", ROGUE_TEXT)
    twin["fields"] = {"hd": {"number": 1, "faces": 12}}  # same page text, other facts
    axe = entity("core24.weapon.battleaxe", "Weapon", "Battleaxe", "XPHB", "Edition2024", "Axe")
    axe["fields"] = {"type": "M", "dmg1": "1d8", "dmgType": "S", "value": 1000}
    data["entities"] += [rogue, twin, axe]
    data["tables"] = [
        book_table("core24.table.rogue", "Rogue", ["Level", "Sneak Attack"], [["5", "3d6"]]),
        book_table("core24.table.trinkets", "Trinkets", ["d100", "Trinket"], [["1", "a bell"]]),
        book_table(
            "core24.table.item-types", "Item Types", ["code", "name"], [["M", "Melee Weapon"]]
        ),
    ]
    path.write_text(json.dumps(data))
