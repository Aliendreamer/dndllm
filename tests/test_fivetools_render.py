"""5etools markup → plain text (spec: plain-text rendering; design D4, D5)."""

from __future__ import annotations

import pytest

from dndllm.fivetools.render import Renderer, render_tags


def _tags(text: str) -> tuple[str, set[str]]:
    warnings: set[str] = set()
    return render_tags(text, warnings), warnings


def test_spec_example() -> None:
    text, warnings = _tags(
        "The {@creature goblin|MM|goblins} attack with {@dice 2d6} damage; {@dc 13}"
    )
    assert text == "The goblins attack with 2d6 damage; DC 13"
    assert not warnings


@pytest.mark.parametrize(
    ("tagged", "plain"),
    [
        ("{@spell fireball}", "fireball"),
        ("{@spell fireball|PHB}", "fireball"),
        ("{@item +1 longsword|DMG|a magic sword}", "a magic sword"),
        ("{@damage 1d8 + 3}", "1d8 + 3"),
        ("{@dice 1d20+5|+5}", "+5"),
        ("{@hit 5}", "+5"),
        ("a successful {@dc 20} Wisdom check", "a successful DC 20 Wisdom check"),
        ("{@hit -1}", "-1"),
        ("{@d20 3}", "+3"),
        ("{@chance 50}", "50 percent"),
        ("{@chance 25|one in four}", "one in four"),
        ("{@b bold} and {@i italic}", "bold and italic"),
        ("{@note A note.}", "A note."),
        ("{@area the gate|012|x}", "the gate"),
        ("{@link the site|https://example.com}", "the site"),
        ("{@5etoolsImg a map|maps/x.webp}", "a map"),
        ("{@book chapter 2|DMG|2}", "chapter 2"),
        ("{@atk mw}", "Melee Weapon Attack:"),
        ("{@atk mw,rw}", "Melee or Ranged Weapon Attack:"),
        ("{@atkr m}", "Melee Attack Roll:"),
        ("{@h}7 damage", "Hit: 7 damage"),
        ("{@recharge 5}", "(Recharge 5–6)"),
        ("{@recharge}", "(Recharge 6)"),
        ("{@actSave dex}", "Dexterity Saving Throw:"),
        ("{@scaledice 2d6|3-9|1d6}", "1d6"),
        ("{@comicH1 BOOM}", "BOOM"),
        ("{@skillCheck athletics 4}", "Athletics +4"),
        ("{@skillCheck sleight_of_hand -1}", "Sleight of Hand -1"),
        ("{@savingThrow con 3}", "Constitution +3"),
        ("{@ability str 18|+4}", "Strength 18 (+4)"),
        ("{@crochet Red Dragon}", "Red Dragon"),
        ("{@subclass Armorer|Artificer|EFA|EFA}", "Armorer"),
        ("{@creatureFluff Rusted|FRAiF|Other Rusted}", "Other Rusted"),
    ],
)
def test_known_tags(tagged: str, plain: str) -> None:
    text, warnings = _tags(tagged)
    assert text == plain
    assert not warnings


def test_nested_tags() -> None:
    assert _tags("{@b cast {@spell fireball|PHB|Fireball}}")[0] == "cast Fireball"


def test_unknown_tag_gives_first_field_and_warning() -> None:
    text, warnings = _tags("See {@gizmo the gadget|SRC|ignored}.")
    assert text == "See the gadget."
    assert warnings == {"tag:gizmo"}


def _render(entry) -> tuple[list[str], set[str]]:
    r = Renderer()
    return r.lines(entry), r.warnings


def test_list_items() -> None:
    lines, _ = _render(
        {"type": "list", "items": ["Bread", {"type": "item", "name": "Ale", "entry": "1 cp"}]}
    )
    assert lines == ["- Bread", "- Ale. 1 cp"]


def test_nested_list_is_indented() -> None:
    lines, _ = _render({"type": "list", "items": ["Top", {"type": "list", "items": ["Inner"]}]})
    assert lines == ["- Top", "  - Inner"]


def test_table() -> None:
    lines, _ = _render(
        {
            "type": "table",
            "caption": "Trinkets",
            "colLabels": ["{@dice d6}", "Trinket"],
            "rows": [
                [{"type": "cell", "roll": {"exact": 1}}, "A rope"],
                [{"type": "cell", "roll": {"min": 2, "max": 5}}, "A whistle"],
                {"type": "row", "row": ["6", "A die"]},
            ],
        }
    )
    assert lines == ["Trinkets", "d6 | Trinket", "1 | A rope", "2–5 | A whistle", "6 | A die"]


def test_class_table_cells() -> None:
    dice = {"type": "dice", "toRoll": [{"number": 3, "faces": 6}], "rollable": True}
    lines, warnings = _render(
        {
            "type": "table",
            "colLabels": ["Sneak Attack", "Bonus", "Movement"],
            "rows": [
                [dice, {"type": "bonus", "value": 2}, {"type": "bonusSpeed", "value": 10}],
                [dice, {"type": "bonus", "value": 3}, {"type": "bonusSpeed", "value": 0}],
            ],
        }
    )
    assert lines == ["Sneak Attack | Bonus | Movement", "3d6 | +2 | +10 ft.", "3d6 | +3 | —"]
    assert not warnings


def test_boxes_quotes_and_statblocks() -> None:
    lines, _ = _render(
        [
            {"type": "inset", "name": "Sidebar Title", "entries": ["Sidebar text."]},
            {"type": "insetReadaloud", "entries": ["You hear a scream."]},
            {"type": "quote", "entries": ["Fear the night."], "by": "Strahd", "from": "his diary"},
            {"type": "statblock", "tag": "creature", "name": "Goblin", "source": "MM"},
            {"type": "statblock", "tag": "recipe", "name": "Hogs in Bedrolls", "source": "HF"},
            {"type": "statblock", "tag": "variantrule", "name": "Falling", "source": "XPHB"},
        ]
    )
    assert lines == [
        "Sidebar Title",
        "Sidebar text.",
        "You hear a scream.",
        "Fear the night.",
        "— Strahd, his diary",
        "Stat block: Goblin",
        "Recipe: Hogs in Bedrolls",
        "Variant rule: Falling",
    ]


def test_layout_only_entries_are_dropped() -> None:
    lines, warnings = _render(
        [
            {"type": "image", "href": {"type": "internal", "path": "x.webp"}},
            {"type": "gallery", "images": []},
            {"type": "hr"},
        ]
    )
    assert lines == [] and not warnings


def test_flowchart_keeps_its_text() -> None:
    lines, _ = _render(
        {
            "type": "flowchart",
            "blocks": [{"type": "flowBlock", "name": "Chapter 1", "entries": ["They meet."]}],
        }
    )
    assert lines == ["Chapter 1", "They meet."]


def test_unknown_entry_type_keeps_text_and_warns() -> None:
    lines, warnings = _render(
        {"type": "mysteryBox", "name": "Box", "entries": ["Odd but readable."]}
    )
    assert lines == ["Box", "Odd but readable."]
    assert warnings == {"entry:mysteryBox"}


def test_named_entries_become_heading_lines() -> None:
    lines, _ = _render({"type": "entries", "name": "Kept Inside", "entries": ["Stays here."]})
    assert lines == ["Kept Inside", "Stays here."]


def test_spellcasting_daily_each_only_for_e_keys() -> None:
    lines, _ = _render(
        {
            "type": "spellcasting",
            "name": "Innate Spellcasting",
            "will": ["{@spell light}"],
            "daily": {"1": ["{@spell wish}"], "2e": ["{@spell fly}", "{@spell haste}"]},
        }
    )
    assert lines == [
        "Innate Spellcasting",
        "At will: light",
        "1/day: wish",
        "2/day each: fly, haste",
    ]
