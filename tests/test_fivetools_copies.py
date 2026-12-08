"""Copied 5etools entries resolved from their base (spec: Copied entries are resolved)."""

from __future__ import annotations

import pytest

from dndllm.fivetools.copies import MISSING_BASE, TEMPLATE_COPY, UNKNOWN_CHANGE, resolve
from tests.fivetools_fixtures import monster

BASE = monster("Base Brute", "XB")
LOOKUP = {("base brute", "xb"): BASE}


def _resolve(mod: dict | None = None, **copy) -> dict:
    entry = {"name": "Copy Brute", "source": "CoS", "_copy": {"name": "Base Brute", "source": "XB"}}
    if mod is not None:
        entry["_copy"]["_mod"] = mod
    entry["_copy"].update(copy)
    resolved, reason = resolve(entry, LOOKUP)
    assert reason == "", reason
    return resolved


def test_the_copy_keeps_its_own_fields_over_the_base() -> None:
    resolved = _resolve()
    assert (resolved["name"], resolved["source"], resolved["ac"]) == ("Copy Brute", "CoS", [12])
    assert "_copy" not in resolved and "page" not in resolved


def test_replace_text_everywhere() -> None:
    mod = {"*": {"mode": "replaceTxt", "replace": "The brute", "with": "the copy", "flags": "i"}}
    assert _resolve(mod)["trait"][0]["entries"] == ["the copy sees in dim light."]


def test_replace_text_leaves_item_names_for_later_changes() -> None:
    mod = {
        "*": {"mode": "replaceTxt", "replace": "Club", "with": "Knife"},
        "action": {"mode": "removeArr", "names": "Club"},
    }
    assert "action" not in _resolve(mod)


def test_replace_an_array_item_by_name() -> None:
    bite = {"name": "Bite", "entries": ["It bites."]}
    resolved = _resolve({"action": {"mode": "replaceArr", "replace": "Club", "items": bite}})
    assert resolved["action"] == [bite]


@pytest.mark.parametrize(
    ("mode", "names"),
    [
        ({"mode": "appendArr", "items": {"name": "Bite"}}, ["Club", "Bite"]),
        ({"mode": "prependArr", "items": [{"name": "Bite"}]}, ["Bite", "Club"]),
        ({"mode": "insertArr", "index": 0, "items": {"name": "Bite"}}, ["Bite", "Club"]),
        ({"mode": "removeArr", "names": "Club"}, []),
    ],
)
def test_array_changes(mode: dict, names: list[str]) -> None:
    assert [a["name"] for a in _resolve({"action": mode}).get("action", [])] == names


def test_several_changes_to_one_field_apply_in_order() -> None:
    mod = {
        "action": [
            {"mode": "appendArr", "items": {"name": "Bite"}},
            {"mode": "removeArr", "names": ["Club"]},
        ]
    }
    assert [a["name"] for a in _resolve(mod)["action"]] == ["Bite"]


def test_append_strings_only_when_missing() -> None:
    mod = {"languages": {"mode": "appendIfNotExistsArr", "items": ["Auran", "Elvish"]}}
    assert _resolve(mod)["languages"] == ["Auran", "Elvish"]


def test_set_and_remove_properties() -> None:
    resolved = _resolve(
        {"_": {"mode": "setProp", "prop": "hp.average", "value": 20}, "trait": "remove"}
    )
    assert resolved["hp"] == {"average": 20, "formula": "3d8"}
    assert "trait" not in resolved


def test_add_skills_computes_the_bonus() -> None:
    # challenge 1/4: proficiency bonus +2; Wisdom 12 (+1), Dexterity 14 (+2)
    resolved = _resolve({"_": {"mode": "addSkills", "skills": {"insight": 1, "stealth": 2}}})
    assert resolved["skill"] == {"perception": "+5", "insight": "+3", "stealth": "+6"}


CASTER = monster(
    "Caster",
    "XB",
    spellcasting=[
        {
            "name": "Spellcasting",
            "headerEntries": ["The caster casts spells."],
            "will": ["{@spell light}"],
            "daily": {"1e": ["{@spell fly}"]},
            "spells": {"1": {"slots": 2, "spells": ["{@spell shield}", "{@spell sleep}"]}},
        }
    ],
)


def _spells(mod: dict) -> dict:
    entry = {"name": "Copy", "source": "CoS", "_copy": {"name": "Caster", "source": "XB"}}
    entry["_copy"]["_mod"] = {"_": mod}
    resolved, reason = resolve(entry, {("caster", "xb"): CASTER})
    assert reason == ""
    return resolved["spellcasting"][0]


def test_add_spells() -> None:
    cast = _spells(
        {
            "mode": "addSpells",
            "spells": {"2": {"spells": ["{@spell web}"]}},
            "will": ["{@spell mage hand}"],
        }
    )
    assert cast["spells"]["2"]["spells"] == ["{@spell web}"]
    assert cast["will"] == ["{@spell light}", "{@spell mage hand}"]


def test_replace_spells() -> None:
    mod = {
        "mode": "replaceSpells",
        "spells": {"1": [{"replace": "{@spell sleep}", "with": "{@spell charm person}"}]},
    }
    assert _spells(mod)["spells"]["1"]["spells"] == ["{@spell shield}", "{@spell charm person}"]


def test_remove_spells() -> None:
    cast = _spells(
        {
            "mode": "removeSpells",
            "daily": {"1e": ["{@spell fly}"]},
            "spells": {"1": ["{@spell shield}"]},
        }
    )
    assert cast["daily"] == {"1e": []} and cast["spells"]["1"]["spells"] == ["{@spell sleep}"]


def test_a_copy_of_a_copy() -> None:
    middle = {
        "name": "Middle",
        "source": "XB",
        "_copy": {"name": "Base Brute", "source": "XB", "_mod": {"trait": "remove"}},
    }
    lookup = {**LOOKUP, ("middle", "xb"): middle}
    entry = {"name": "Top", "source": "CoS", "_copy": {"name": "Middle", "source": "XB"}}
    resolved, reason = resolve(entry, lookup)
    assert reason == "" and "trait" not in resolved and resolved["name"] == "Top"


@pytest.mark.parametrize(
    ("copy", "reason"),
    [
        ({"name": "Base Brute", "source": "XB", "_templates": [{"name": "Zombie"}]}, TEMPLATE_COPY),
        ({"name": "Nobody", "source": "XB"}, MISSING_BASE),
        (
            {"name": "Base Brute", "source": "XB", "_mod": {"trait": {"mode": "explodeArr"}}},
            UNKNOWN_CHANGE,
        ),
    ],
)
def test_copies_that_cannot_be_resolved(copy: dict, reason: str) -> None:
    resolved, why = resolve({"name": "X", "source": "CoS", "_copy": copy}, LOOKUP)
    assert resolved is None and why == reason


def test_an_entry_without_a_copy_is_itself() -> None:
    assert resolve(BASE, LOOKUP) == (BASE, "")


def test_replace_text_reads_javascript_group_references() -> None:
    mod = {"*": {"mode": "replaceTxt", "replace": "(T)he brute", "with": "$1he copy ($$)"}}
    assert _resolve(mod)["trait"][0]["entries"] == ["The copy ($) sees in dim light."]


@pytest.mark.parametrize(
    "mod",
    [
        {"*": {"mode": "replaceTxt", "replace": "(?<x>brute)", "with": "copy"}},  # JS-only regex
        {"*": {"mode": "addSkills", "skills": {"perception": 1}}},  # base cr is not a number
        {"spellcasting.0.ability": {"mode": "setProp", "value": "wis"}},  # path through a list
    ],
)
def test_a_change_that_cannot_apply_is_an_unknown_change(mod) -> None:
    entry = {"name": "Copy Brute", "source": "CoS", "_copy": {"name": "Base Brute", "source": "XB"}}
    entry["_copy"]["_mod"] = mod
    lookup = {("base brute", "xb"): {**BASE, "cr": "Unknown", "spellcasting": [{"ability": "int"}]}}
    assert resolve(entry, lookup) == (None, UNKNOWN_CHANGE)
