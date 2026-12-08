"""5etools monsters, spells and items as plain text (spec: Entry text)."""

from __future__ import annotations

from dndllm.fivetools.statblocks import entry_text
from tests.fivetools_fixtures import ITEMS, ITEMS_BASE, TEST_BOLT, monster

ITEM_TYPES = {t["abbreviation"]: t["name"] for t in ITEMS_BASE["itemType"]}


def _text(kind: str, data: dict) -> str:
    lines, warnings = entry_text(kind, data, ITEM_TYPES)
    assert not warnings, warnings
    return "\n".join(lines)


def test_a_monster_stat_block() -> None:
    text = _text("monster", monster("Test Beast", "TB"))
    assert text.splitlines()[:5] == [
        "Medium humanoid, neutral good",
        "Armor Class 12",
        "Hit Points 13 (3d8)",
        "Speed 20 ft., fly 50 ft.",
        "STR DEX CON INT WIS CHA",
    ]
    assert "10 (+0) 14 (+2) 10 (+0) 11 (+0) 12 (+1) 11 (+0)" in text
    assert "Skills Perception +5" in text
    assert "Senses passive Perception 15" in text and "Languages Auran" in text
    assert "Challenge 1/4" in text
    traits, actions = text.index("Keen Sight."), text.index("Actions\nClub.")
    assert traits < actions
    assert "Club. Melee Weapon Attack: +4 to hit, reach 5 ft., one target." in text


def test_monster_details() -> None:
    data = monster(
        "Detailed",
        "TB",
        type={"type": "fiend", "tags": ["devil"]},
        ac=[{"ac": 19, "from": ["{@item plate armor|phb}"]}],
        hp={"average": 52, "formula": "8d8 + 16"},
        save={"dex": "+4", "wis": "+3"},
        resist=["cold", {"resist": ["bludgeoning", "piercing"], "note": "from nonmagical attacks"}],
        immune=["fire", "poison"],
        conditionImmune=["poisoned"],
        senses=["darkvision 120 ft."],
        cr={"cr": "5", "lair": "6"},
        legendary=[{"name": "Detect", "entries": ["The devil makes a check."]}],
        reaction=[{"name": "Parry", "entries": ["It adds 2 to its AC."]}],
        spellcasting=[{"name": "Innate Spellcasting", "will": ["{@spell detect magic}"]}],
    )
    text = _text("monster", data)
    assert text.startswith("Medium fiend (devil), neutral good\nArmor Class 19 (plate armor)\n")
    assert "Hit Points 52 (8d8 + 16)" in text
    assert "Saving Throws Dex +4, Wis +3" in text
    assert "Damage Resistances cold; bludgeoning, piercing from nonmagical attacks" in text
    assert "Damage Immunities fire, poison" in text
    assert "Condition Immunities poisoned" in text
    assert "Senses darkvision 120 ft., passive Perception 15" in text
    assert "Challenge 5" in text
    assert "Innate Spellcasting\nAt will: detect magic" in text
    assert "Reactions\nParry. It adds 2 to its AC." in text
    assert "Legendary Actions\nDetect. The devil makes a check." in text


def test_a_spell() -> None:
    text = _text("spell", {**TEST_BOLT, "classes": ["Wizard"]})
    assert text.splitlines()[:5] == [
        "3rd-level evocation",
        "Casting Time: 1 action",
        "Range: 150 feet",
        "Components: V, S, M (a bit of fleece)",
        "Duration: Concentration, up to 1 minute",
    ]
    assert "A bolt of test energy deals 8d6 lightning damage." in text
    assert "At Higher Levels\nThe damage increases by 1d6" in text
    assert text.endswith("Classes: Wizard")


def test_cantrips_and_other_spell_forms() -> None:
    cantrip = {
        **TEST_BOLT,
        "level": 0,
        "school": "C",
        "time": [{"number": 1, "unit": "reaction", "condition": "when you are hit"}],
        "range": {"type": "cone", "distance": {"type": "feet", "amount": 15}},
        "components": {"v": True},
        "duration": [{"type": "instant"}],
    }
    text = _text("spell", cantrip)
    assert text.splitlines()[:5] == [
        "Conjuration cantrip",
        "Casting Time: 1 reaction, when you are hit",
        "Range: Self (15-foot cone)",
        "Components: V",
        "Duration: Instantaneous",
    ]


def _item(name: str) -> str:
    return _text("item", next(i for i in ITEMS if i["name"] == name))


def test_items() -> None:
    sword = _item("Test Sword")
    assert sword.splitlines()[0] == "Melee Weapon (martial)"
    assert "Damage: 1d8 slashing" in sword and "Properties: versatile" in sword
    assert "Weight: 3 lb." in sword and "Cost: 15 gp" in sword
    plate = _item("Test Plate")
    assert plate.splitlines()[0] == "Heavy Armor" and "Armor Class: 18" in plate
    amulet = _item("Test Amulet")
    assert amulet.splitlines()[0] == "Wondrous item, rare (requires attunement)"
    assert "you can't be tested" in amulet
    assert _item("Test Kit").splitlines()[:2] == ["Artisan's Tools", "Cost: 25 gp"]


def test_any_alignment_but_one() -> None:
    text = _text("monster", monster("Cultist", "TB", alignment=["L", "NX", "C", "NY", "E"]))
    assert text.startswith("Medium humanoid, any non-good alignment\n")
    text = _text("monster", monster("Rebel", "TB", alignment=["C", "G", "NY", "E"]))
    assert text.startswith("Medium humanoid, any non-lawful alignment\n")


def test_skill_names_as_the_books_write_them() -> None:
    m = {**monster("Thief", "TB"), "skill": {"sleight of hand": "+5", "stealth": "+4"}}
    lines, _ = entry_text("monster", m, {})
    assert "Skills Sleight of Hand +5, Stealth +4" in lines
