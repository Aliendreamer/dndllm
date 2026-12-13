"""Facts blocks from structured canonical fields (dnd-structured-facts). Values are shaped like
the real canonical files; the words are invented or the rule terms themselves."""

from __future__ import annotations

import pytest

from dndllm.dnd.facts import facts_for, item_type_names, place_tables, table_body
from dndllm.documents import BuildError

ITEM_TYPES = {"M": "Melee Weapon", "MA": "Medium Armor", "S": "Shield"}


def _facts(etype: str, fields: dict, owned: list[dict] | None = None) -> tuple[list[str], set]:
    unrendered: set[str] = set()
    lines = facts_for({"type": etype, "fields": fields}, owned or [], ITEM_TYPES, unrendered)
    return lines, unrendered


def _table(tid: str, name: str, columns: list[str], rows: list[list[str]]) -> dict:
    cells = [{"cells": [{"value": v, "provenance": {}} for v in row]} for row in rows]
    return {"id": tid, "name": name, "columns": columns, "rows": cells}


SKILLS = ["acrobatics", "sleight of hand", "stealth"]
ROGUE = {
    "hd": {"number": 1, "faces": 8},
    "proficiency": ["dex", "int"],
    "startingProficiencies": {
        "armor": ["light"],
        "weapons": ["simple", "rapiers"],
        "tools": ["{@item thieves' tools|PHB}"],
        "skills": [{"choose": {"from": SKILLS, "count": 4}}],
    },
    "multiclassing": {
        "requirements": {"dex": 13},
        "proficienciesGained": {"armor": ["light"], "tools": ["{@item thieves' tools|PHB}"]},
    },
}


def test_class_lines():
    lines, unrendered = _facts("Class", ROGUE)
    assert "Hit Die: d8" in lines
    assert "Saving Throws: Dexterity, Intelligence" in lines
    assert "Armor: light" in lines
    assert "Tools: thieves' tools" in lines  # markup becomes text
    assert "Skills: choose 4 from Acrobatics, Sleight of Hand, Stealth" in lines
    assert "Multiclassing: requires Dexterity 13; armor: light; tools: thieves' tools" in lines
    assert not unrendered


def test_missing_values_stay_missing():
    lines, _ = _facts("Class", {"hd": {"number": 1, "faces": 10}})
    assert lines == ["Hit Die: d10"]


def test_unknown_shape_is_left_out_and_reported():
    lines, unrendered = _facts("Class", {"hd": "eight", "proficiency": ["str", "con"]})
    assert lines == ["Saving Throws: Strength, Constitution"]
    assert unrendered == {"field:hd"}


def test_feat_lines():
    lines, unrendered = _facts(
        "Feat",
        {
            "category": "G",
            "prerequisite": [{"level": 4, "ability": [{"dex": 13}]}],
            "ability": [{"choose": {"from": ["str", "dex"], "amount": 1}}],
            "repeatable": True,
        },
    )
    assert lines == [
        "Category: General",
        "Prerequisite: level 4, Dexterity 13",
        "Ability Score Increase: +1 to one of Strength or Dexterity",
        "Repeatable: yes",
    ]
    assert not unrendered


def test_race_lines():
    lines, unrendered = _facts(
        "Race",
        {
            "size": ["S", "M"],
            "speed": {"walk": 25, "fly": 50},
            "darkvision": 60,
            "ability": [{"cha": 2, "choose": {"from": ["str", "dex"], "count": 2}}],
            "resist": ["poison"],
            "languageProficiencies": [{"common": True, "anyStandard": 1}],
        },
    )
    assert lines == [
        "Size: Small or Medium",
        "Speed: 25 ft., fly 50 ft.",
        "Darkvision: 60 ft.",
        "Ability Score Increase: +2 Charisma, +1 to 2 different of Strength or Dexterity",
        "Damage Resistances: poison",
        "Languages: Common, 1 standard language of your choice",
    ]
    assert not unrendered


def test_background_ability_choice_and_feat():
    weighted = {"from": ["int", "wis", "cha"], "weights": [2, 1]}
    lines, unrendered = _facts(
        "Background",
        {
            "ability": [{"choose": {"weighted": weighted}}],
            "skillProficiencies": [{"insight": True, "religion": True}],
            "feats": [{"magic initiate; cleric|xphb": True}],
        },
    )
    assert lines == [
        "Ability Scores: +2, +1 among Intelligence, Wisdom or Charisma",
        "Skill Proficiencies: Insight, Religion",
        "Feat: Magic Initiate (Cleric)",
    ]
    assert not unrendered


def test_book_table_owned_by_class_replaces_its_table_groups():
    rogue = _table(
        "phb14.table.rogue",
        "Rogue",
        ["Level", "Proficiency Bonus", "Features", "Sneak Attack"],
        [["5", "+3", "Uncanny Dodge", "3d6"]],
    )
    groups = [{"colLabels": ["Sneak Attack"], "rows": [["3d6"]]}]
    lines, _ = _facts("Class", {"classTableGroups": groups}, owned=[rogue])
    assert lines == [
        "Rogue",
        "Level | Proficiency Bonus | Features | Sneak Attack",
        "5 | +3 | Uncanny Dodge | 3d6",
    ]


def test_class_table_groups_and_progression_without_a_book_table():
    dice = {"type": "dice", "toRoll": [{"number": 1, "faces": 6}]}
    lines, _ = _facts(
        "Class",
        {
            "classTableGroups": [{"colLabels": ["Sneak Attack"], "rows": [[dice], [dice]]}],
            "cantripProgression": [3, 4],
        },
    )
    assert lines == ["Sneak Attack", "1d6", "1d6", "Level | Cantrips Known", "1 | 3", "2 | 4"]


def test_progression_already_in_a_table_is_not_repeated():
    groups = [{"colLabels": ["{@filter Cantrips Known|spells|level=0}"], "rows": [[3], [4]]}]
    lines, _ = _facts("Class", {"classTableGroups": groups, "cantripProgression": [3, 4]})
    assert lines == ["Cantrips Known", "3", "4"]


def test_weapon_facts():
    lines, _ = _facts(
        "Weapon",
        {
            "type": "M",
            "rarity": "none",
            "value": 1000,
            "weight": 4,
            "weaponCategory": "martial",
            "dmg1": "1d8",
            "dmgType": "S",
            "dmg2": "1d10",
            "property": ["V"],
            "mastery": ["Topple|XPHB"],
            "entries": ["Text already in the page."],
        },
    )
    assert lines == [
        "Melee Weapon (martial)",
        "Damage: 1d8 slashing",
        "Versatile damage: 1d10",
        "Properties: versatile",
        "Mastery: Topple",
        "Weight: 4 lb.",
        "Cost: 10 gp",
    ]


def test_armor_and_shield_facts():
    lines, _ = _facts(
        "Armor", {"type": "MA", "rarity": "none", "value": 40000, "weight": 20, "ac": 14}
    )
    assert lines == ["Medium Armor", "Base Armor Class: 14", "Weight: 20 lb.", "Cost: 400 gp"]
    shield, _ = _facts("Armor", {"type": "S|XPHB", "ac": 2})
    assert "Armor Class bonus: +2" in shield


def test_unknown_item_type_is_written_as_its_code():
    lines, _ = _facts("Item", {"type": "ZZ", "weight": 1})
    assert lines == ["ZZ", "Weight: 1 lb."]


def test_advancement_table_on_any_type():
    adv = [
        {"level": 4, "xp": 2700, "proficiencyBonus": 2},
        {"level": 5, "xp": 6500, "proficiencyBonus": 3},
    ]
    lines, _ = _facts("Lore", {"advancement": adv})
    assert lines == ["Level | XP | Proficiency Bonus", "4 | 2,700 | +2", "5 | 6,500 | +3"]


def test_monster_and_spell_get_no_facts():
    assert _facts("Monster", {"hd": {"faces": 8}, "ac": [12]})[0] == []
    assert _facts("Spell", {"level": 3})[0] == []


def _entity(eid: str, etype: str, name: str) -> dict:
    return {"id": eid, "type": etype, "name": name}


def test_place_tables():
    entities = [
        _entity("b.class.rogue", "Class", "Rogue"),
        _entity("b.subclass.life", "Subclass", "Life  Domain"),
    ]
    tables = [
        _table("b.table.rogue", "Rogue", ["Level"], [["1"]]),
        _table("b.table.life", "Life Domain Spells", ["Level", "Spells"], [["1", "bless"]]),
        _table("b.table.trinkets", "Trinkets", ["d100", "Trinket"], [["1", "a bell"]]),
        _table("b.table.types", "Item Types", ["code", "name"], [["M", "Melee Weapon"]]),
    ]
    placed = place_tables("b.json", tables, entities)
    assert {k: [t["id"] for t in v] for k, v in placed.owned.items()} == {
        "b.class.rogue": ["b.table.rogue"],
        "b.subclass.life": ["b.table.life"],
    }
    assert [t["id"] for t in placed.standalone] == ["b.table.trinkets"]
    assert item_type_names(tables) == {"M": "Melee Weapon"}


def test_a_table_matching_two_entities_stops_the_build():
    entities = [_entity("b.class.a", "Class", "Rogue"), _entity("b.class.b", "Class", "rogue")]
    with pytest.raises(BuildError, match=r"b\.table\.rogue matches b\.class\.a, b\.class\.b"):
        place_tables("b.json", [_table("b.table.rogue", "Rogue", ["L"], [["1"]])], entities)


def test_standalone_table_body():
    body = table_body(_table("t", "Trinkets", ["d100", "Trinket"], [["1", "a bell"]]), set())
    assert body == "Trinkets\nd100 | Trinket\n1 | a bell"


def test_spell_slot_group_rows():
    group = {
        "title": "Spell Slots per Spell Level",
        "colLabels": ["{@filter 1st|spells|level=1}", "{@filter 2nd|spells|level=2}"],
        "rowsSpellProgression": [[0, 0], [2, 0]],
    }
    lines, unrendered = _facts("Subclass", {"subclassTableGroups": [group]})
    assert lines == ["Spell Slots per Spell Level", "1st | 2nd", "0 | 0", "2 | 0"]
    assert not unrendered


def test_twenty_row_group_gets_a_level_column():
    group = {"colLabels": ["Rages"], "rows": [[n] for n in range(2, 22)]}
    lines, _ = _facts("Class", {"classTableGroups": [group]})
    assert lines[:3] == ["Level | Rages", "1 | 2", "2 | 3"] and lines[-1] == "20 | 21"


def test_table_group_without_rows_is_reported():
    lines, unrendered = _facts("Class", {"classTableGroups": [{"colLabels": ["X"]}]})
    assert lines == [] and unrendered == {"field:classTableGroups"}


def test_equipment_keeps_exact_coins_and_refuses_unknown_choices():
    lines, unrendered = _facts(
        "Background", {"startingEquipment": [{"_": [{"item": "pouch|phb", "containsValue": 250}]}]}
    )
    assert lines == ["Equipment: pouch containing 25 sp"]
    lines, unrendered = _facts("Class", {"startingEquipment": [{"choose": 2, "from": ["a", "b"]}]})
    assert lines == [] and unrendered == {"field:startingEquipment"}


def test_empty_choices_are_reported_not_raised():
    lines, unrendered = _facts("Class", {"primaryAbility": [{}]})
    assert lines == [] and unrendered == {"field:primaryAbility"}
