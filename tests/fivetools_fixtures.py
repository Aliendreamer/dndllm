"""A tiny offline 5etools tree: two books (one skipped) and two adventures, plus its config.

Layout mirrors `sources/5etools`: `books.json`, `adventures.json`, `book/book-<id>.json`,
`adventure/adventure-<id>.json` (ids lowercased in file names).
"""

from __future__ import annotations

import json
from pathlib import Path

from dndllm.fivetools.config import FivetoolsConfig, parse_config

SHARED = "This passage is reprinted word for word in another source."


def _entries(name: str, *entries) -> dict:
    return {"type": "entries", "name": name, "entries": list(entries)}


def _test_book() -> list[dict]:
    return [
        {
            "type": "section",
            "name": "Chapter 1: Layouts",
            "page": "5",
            "entries": [
                _entries(
                    "Tables and Lists",
                    {
                        "type": "table",
                        "caption": "Trinkets",
                        "colLabels": ["{@dice d6}", "Trinket"],
                        "rows": [
                            [{"type": "cell", "roll": {"exact": 1}}, "A {@item rope|PHB}"],
                            [{"type": "cell", "roll": {"min": 2, "max": 5}}, "A tin whistle"],
                            [{"type": "cell", "roll": {"exact": 6}}, "A bone die"],
                        ],
                    },
                    {
                        "type": "list",
                        "items": ["Bread", {"type": "item", "name": "Ale", "entry": "1 cp"}],
                    },
                ),
                _entries(
                    "Boxes",
                    {"type": "inset", "name": "Sidebar Title", "entries": ["Sidebar text."]},
                    {"type": "insetReadaloud", "entries": ["You hear a scream."]},
                    {"type": "quote", "entries": ["Fear the night."], "by": "Strahd"},
                    {"type": "statblock", "tag": "creature", "name": "Goblin", "source": "MM"},
                    {"type": "image", "href": {"type": "internal", "path": "x.webp"}},
                    {"type": "gallery", "images": []},
                    {"type": "hr"},
                ),
                _entries("Reprint", SHARED),
                _entries("Strange", {"type": "mysteryBox", "entries": ["Odd but readable."]}),
                _entries(
                    "Kitchen",
                    "A hearty snack.",
                    {"type": "statblock", "tag": "recipe", "name": "test rolls", "source": "TB"},
                ),
            ],
        },
        {
            "type": "section",
            "name": "Chapter 2: Long",
            "page": 20,
            "entries": [
                _entries(
                    "Big",
                    _entries(
                        "Huge",
                        "Short opening.",
                        _entries("Part One", "word " * 200),
                        _entries("Part Two", "other " * 200),
                    ),
                    _entries("Small", "Fits easily.", _entries("Kept Inside", "Stays here.")),
                ),
            ],
        },
    ]


def _strahd() -> list[dict]:
    return [
        {
            "type": "section",
            "name": "Chapter 3: The Village of Barovia",
            "page": "41",
            "entries": [
                "Before the first section.",
                _entries("Approaching the Village", "The road climbs."),
                _entries(
                    "Areas of the Village",
                    "The {@creature goblin|MM|goblins} attack with {@dice 2d6} damage; {@dc 13}",
                    _entries("E1. Deeper One", "First room."),
                    _entries("E2. Deeper Two", "Second room."),
                ),
            ],
        }
    ]


def _new_adventure() -> list[dict]:
    chapters = []
    for c in range(1, 4):
        sections = [
            _entries(f"Area {c}.{s}", f"Room {c}.{s} holds item {s * 7 + c}.") for s in range(1, 41)
        ]
        chapters.append({"type": "section", "name": f"Chapter {c}", "entries": sections})
    chapters[0]["entries"].append(_entries("Reprint Again", SHARED))
    return chapters


INDEX = {
    "books.json": {
        "book": [
            {
                "id": "TB",
                "source": "TB",
                "name": "Test Book",
                "group": "supplement",
                "published": "2020-01-01",
            },
            {
                "id": "XB",
                "source": "XB",
                "name": "Covered Book",
                "group": "core",
                "published": "2014-08-19",
            },
        ]
    },
    "adventures.json": {
        "adventure": [
            {"id": "CoS", "source": "CoS", "name": "Curse of Strahd", "published": "2016-03-15"},
            {"id": "NEW", "source": "NEW", "name": "New Adventure", "published": "2025-01-01"},
        ]
    },
}


def _ingredient(entry: str, **amounts) -> dict:
    return {"type": "ingredient", "entry": entry, **amounts}


# The pointed-to data files (spec: full text for recipes, crochet patterns and card decks).
REF_DATA = {
    "recipes.json": {
        "recipe": [
            {
                "name": "Test Rolls",
                "source": "TB",
                "makes": "about 40 rolls",
                "serves": {"min": 4, "max": 6, "note": "as a snack"},
                "ingredients": [
                    _ingredient(
                        "{=amount1/v} to {=amount2/v} {@unit {=amount2}|sheet|sheets} puff pastry",
                        amount1=1,
                        amount2=2,
                    ),
                    _ingredient("{=amount1/v} cup cream", amount1=0.5),
                    _ingredient("{=amount1/xt} 12-ounce bottle ale", amount1=1),
                    "Salt to taste",
                    {
                        "type": "entries",
                        "name": "Glaze",
                        "entries": [
                            _ingredient("{=amount1/c} {@unit {=amount1/c}|egg|eggs}", amount1=1)
                        ],
                    },
                ],
                "equipment": [_ingredient("{=amount1/v} baking sheets", amount1=2)],
                "instructions": [
                    "Preheat the oven.",
                    {
                        "type": "entries",
                        "name": "To make the glaze:",
                        "entries": ["Beat the egg."],
                    },
                ],
                "noteCook": ["Use any pastry."],
            }
        ]
    },
    "homecrafts.json": {
        "crochetPattern": [
            {
                "name": "Tiny Cube",
                "source": "TB",
                "designers": ["Ann Example"],
                "level": "B",
                "patternType": "amigurumi",
                "size": [
                    {
                        "height": {"mm": 100, "entry": "4 in. / 10 cm"},
                        "width": {"mm": 100, "entry": "4 in. / 10 cm"},
                    }
                ],
                "sizeNote": "Size varies with tension.",
                "yarn": ["Worsted weight yarn"],
                "hooks": [4],
                "gauge": ["16 sc = 4 in."],
                "notions": ["Stuffing"],
                "stitches": [
                    {
                        "type": "list",
                        "items": [
                            {
                                "type": "item",
                                "name": "Back Loop Only (blo):",
                                "entries": ["Work through back loop only"],
                            }
                        ],
                    }
                ],
                "notes": ["Work in rounds."],
                "instructions": [
                    _entries(
                        "Body",
                        {
                            "type": "list",
                            "items": [
                                {"type": "item", "name": "Round 1:", "entries": ["ch2, 6sc (6)"]}
                            ],
                        },
                    )
                ],
                "finishing": ["Weave in ends."],
            }
        ]
    },
    "decks.json": {
        "deck": [
            {
                "name": "Test Deck",
                "source": "TB",
                "cards": ["Ace|Test Deck|TB", {"uid": "Blank|Test Deck", "count": 2}],
                "entries": ["Draw one card per day."],
            }
        ],
        "card": [
            {
                "name": "Ace",
                "source": "TB",
                "set": "Test Deck",
                "face": {"type": "image"},
                "entries": [
                    "You gain a boon.",
                    {
                        "type": "section",
                        "entries": [_entries("Flaw", "You never stick to a plan.")],
                    },
                ],
            },
            {"name": "Blank", "source": "TB", "set": "Test Deck", "face": {"type": "image"}},
        ],
    },
}


def make_tree(root: Path) -> Path:
    """Write the 5etools fixture under `root/5etools`; return that folder."""
    src = root / "5etools"
    (src / "book").mkdir(parents=True)
    (src / "adventure").mkdir()
    for name, data in {**INDEX, **REF_DATA}.items():
        (src / name).write_text(json.dumps(data))
    files = {
        "book/book-tb.json": _test_book(),
        "book/book-xb.json": [_entries("Covered", "Never read.")],
        "adventure/adventure-cos.json": _strahd(),
        "adventure/adventure-new.json": _new_adventure(),
    }
    for rel, data in files.items():
        (src / rel).write_text(json.dumps({"data": data}))
    return src


def make_raw(root: Path, **changes) -> dict:
    raw = {
        "source_dir": str(root / "5etools"),
        "out_dir": str(root / "out"),
        "seed": 1234,
        "val_fraction": 0.02,
        "quiz_fraction": 0.05,
        "max_tokens": 120,
        "sources": [
            {"id": "TB", "setting": "Multiverse", "book_kind": "supplement"},
            {"id": "XB", "skip": "covered by the canonical entities"},
            {"id": "CoS", "setting": "Ravenloft", "book_kind": "adventure"},
            {
                "id": "NEW",
                "setting": "Forgotten Realms",
                "book_kind": "adventure",
                "title": "Brand New",
            },
        ],
    }
    raw.update(changes)
    return raw


def make_config(root: Path, **changes) -> FivetoolsConfig:
    return parse_config(make_raw(root, **changes))
