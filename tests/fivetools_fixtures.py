"""A tiny offline 5etools tree: two books (one skipped) and two adventures, plus its config.

Layout mirrors `sources/5etools`: `books.json`, `adventures.json`, `book/book-<id>.json`,
`adventure/adventure-<id>.json` (ids lowercased in file names), and the entry files:
`bestiary/`, `spells/`, `items.json`, `items-base.json`. A tiny canonical folder and D&D config
sit beside it (`canonical/`, `dnd.yaml`).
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


def monster(name: str, source: str, **fields) -> dict:
    """A small 5etools monster: AC 12, 13 (3d8) hit points, challenge 1/4."""
    return {
        "name": name,
        "source": source,
        "page": 7,
        "size": ["M"],
        "type": "humanoid",
        "alignment": ["N", "G"],
        "ac": [12],
        "hp": {"average": 13, "formula": "3d8"},
        "speed": {"walk": 20, "fly": 50},
        "str": 10,
        "dex": 14,
        "con": 10,
        "int": 11,
        "wis": 12,
        "cha": 11,
        "skill": {"perception": "+5"},
        "passive": 15,
        "languages": ["Auran"],
        "cr": "1/4",
        "trait": [{"name": "Keen Sight", "entries": ["The brute sees in dim light."]}],
        "action": [
            {
                "name": "Club",
                "entries": [
                    "{@atk mw} {@hit 4} to hit, reach 5 ft., one target. {@h}5 ({@damage 1d6 + 2}) "
                    "bludgeoning damage."
                ],
            }
        ],
        **fields,
    }


def _copy(name: str, source: str, base: str, base_source: str, **copy) -> dict:
    return {"name": name, "source": source, "_copy": {"name": base, "source": base_source, **copy}}


BESTIARY = {
    "bestiary-tb.json": [monster("Test Beast", "TB")],
    "bestiary-xb.json": [monster("Base Brute", "XB")],  # a skipped source: only a copy base
    "bestiary-cos.json": [
        _copy(
            "Strahd Brute",
            "CoS",
            "Base Brute",
            "XB",
            _mod={
                "*": {"mode": "replaceTxt", "replace": "brute", "with": "strahd brute"},
                "action": {
                    "mode": "appendArr",
                    "items": {"name": "Bite", "entries": ["The strahd brute bites."]},
                },
            },
        ),
        _copy("Templated Brute", "CoS", "Base Brute", "XB", _templates=[{"name": "Zombie"}]),
        _copy("Lost Brute", "CoS", "Nobody", "XB"),
        _copy("Odd Brute", "CoS", "Base Brute", "XB", _mod={"trait": {"mode": "explodeArr"}}),
        monster("Goblin", "CoS"),  # canonical has a 2014 Goblin
        monster("Test Beast", "CoS"),  # TB, earlier in the config, has it in the same edition
    ],
    "bestiary-new.json": [monster("Goblin", "NEW")],  # 2024: the canonical Goblin is 2014
    "bestiary-tbx.json": [monster("Alias Beast", "TBX")],
    "bestiary-mcx.json": [monster("Collection Beast", "MCX")],
    "bestiary-hb.json": [monster("Homebrew Beast", "HB")],
}

TEST_BOLT = {
    "name": "Test Bolt",
    "source": "TB",
    "page": 9,
    "level": 3,
    "school": "V",
    "time": [{"number": 1, "unit": "action"}],
    "range": {"type": "point", "distance": {"type": "feet", "amount": 150}},
    "components": {"v": True, "s": True, "m": "a bit of fleece"},
    "duration": [
        {"type": "timed", "duration": {"type": "minute", "amount": 1}, "concentration": True}
    ],
    "entries": ["A bolt of test energy deals {@damage 8d6} lightning damage."],
    "entriesHigherLevel": [
        {
            "type": "entries",
            "name": "At Higher Levels",
            "entries": ["The damage increases by {@dice 1d6} for each slot level above 3rd."],
        }
    ],
}

SPELLS = {
    "spells-tb.json": [TEST_BOLT],
    "spells-xb.json": [{**TEST_BOLT, "name": "Covered Bolt", "source": "XB"}],
}

ITEMS = [
    {
        "name": "Test Sword",
        "source": "TB",
        "type": "M",
        "rarity": "none",
        "weaponCategory": "martial",
        "dmg1": "1d8",
        "dmgType": "S",
        "property": ["V"],
        "weight": 3,
        "value": 1500,
    },
    {"name": "Test Plate", "source": "TB", "type": "HA", "rarity": "none", "ac": 18, "weight": 65},
    {
        "name": "Test Amulet",
        "source": "TB",
        "type": "W",
        "rarity": "rare",
        "reqAttune": True,
        "wondrous": True,
        "entries": ["While wearing this amulet, you can't be tested."],
    },
    {"name": "Test Kit", "source": "TB", "type": "AT", "rarity": "none", "value": 2500},
]

ITEMS_BASE = {
    "baseitem": [{"name": "Plain Dagger", "source": "XB", "type": "M", "rarity": "none"}],
    "itemType": [
        {"name": "Melee Weapon", "abbreviation": "M", "source": "PHB"},
        {"name": "Heavy Armor", "abbreviation": "HA", "source": "PHB"},
        {"name": "Artisan's Tools", "abbreviation": "AT", "source": "PHB"},
    ],
    "itemProperty": [
        {"abbreviation": "V", "source": "PHB", "entries": [{"name": "Versatile", "entries": []}]}
    ],
}

# the canonical entities compared with: a 2014 Goblin only (fields are not needed for the check)
CANONICAL = [
    {"id": "mm14.monster.goblin", "type": "Monster", "name": "Goblin", "edition": "Edition2014"},
    {"id": "phb14.spell.fireball", "type": "Spell", "name": "Fireball", "edition": "Edition2014"},
]


def _write_entries(src: Path, root: Path) -> None:
    (src / "bestiary").mkdir()
    (src / "spells").mkdir()
    index = {}
    for name, monsters in BESTIARY.items():
        (src / "bestiary" / name).write_text(json.dumps({"monster": monsters}))
        index[monsters[0]["source"]] = name
    (src / "bestiary" / "index.json").write_text(json.dumps(index))
    for name, spells in SPELLS.items():
        (src / "spells" / name).write_text(json.dumps({"spell": spells}))
    spell_index = {spells[0]["source"]: name for name, spells in SPELLS.items()}
    (src / "spells" / "index.json").write_text(json.dumps(spell_index))
    classes = {"TB": {"Test Bolt": {"class": [{"name": "Wizard", "source": "PHB"}]}}}
    (src / "spells" / "sources.json").write_text(json.dumps(classes))
    (src / "items.json").write_text(json.dumps({"item": ITEMS}))
    (src / "items-base.json").write_text(json.dumps(ITEMS_BASE))
    canonical = root / "canonical"
    canonical.mkdir()
    (canonical / "mm14.json").write_text(json.dumps({"entities": CANONICAL}))
    (root / "dnd.yaml").write_text(
        f"source_dir: {canonical}\nout_dir: {root / 'dnd_out'}\nseed: 1\nval_fraction: 0.02\n"
        "quiz_fraction: 0.05\nbooks:\n"
        "  - {file: mm14.json, title: Monster Manual, setting: Multiverse, book_kind: core}\n"
    )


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
    _write_entries(src, root)
    return src


def make_raw(root: Path, **changes) -> dict:
    raw = {
        "source_dir": str(root / "5etools"),
        "out_dir": str(root / "out"),
        "seed": 1234,
        "val_fraction": 0.02,
        "quiz_fraction": 0.05,
        "max_tokens": 120,
        "dnd_config": str(root / "dnd.yaml"),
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
        "entry_sources": [
            {"id": "TBX", "alias": "TB"},
            {
                "id": "MCX",
                "setting": "Multiverse",
                "title": "Monster Collection",
                "edition": "2014",
            },
            {"id": "HB", "skip": "homebrew-like extras"},
        ],
    }
    raw.update(changes)
    return raw


def make_config(root: Path, **changes) -> FivetoolsConfig:
    return parse_config(make_raw(root, **changes))
