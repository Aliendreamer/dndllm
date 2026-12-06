"""Full text for recipes, crochet patterns and card decks (spec: full text …; design D5a)."""

from __future__ import annotations

import pytest

from dndllm.fivetools.blocks import Refs, amount_text, fill_amounts
from dndllm.fivetools.render import Renderer, render_tags
from tests.fivetools_fixtures import REF_DATA


@pytest.mark.parametrize(
    ("value", "flags", "text"),
    [
        (1, "v", "1"),
        (0.5, "v", "½"),
        (0.125, "v", "⅛"),
        (1.33, "v", "1⅓"),
        (0.67, "v", "⅔"),
        (0.3, "v", "⅓"),
        (2.75, "", "2¾"),
        (14.5, "v", "14½"),
        (0.4, "v", "0.4"),
        (3, "xt", "Three"),
        (1, "x", "one"),
        (4, "cxt", "Four"),
        (1.5, "xt", "1½"),
    ],
)
def test_amount_text(value: float, flags: str, text: str) -> None:
    assert amount_text(value, flags) == text


def test_fill_amounts_and_units() -> None:
    entry = {"amount1": 1, "amount2": 2}
    text = fill_amounts("{=amount1/v} to {=amount2/v} {@unit {=amount2}|egg|eggs}", entry)
    assert render_tags(text, set()) == "1 to 2 eggs"
    assert render_tags(fill_amounts("{@unit {=amount1/c}|egg|eggs}", entry), set()) == "egg"


def _expand(pointer: dict) -> tuple[list[str], set[str]]:
    r = Renderer(Refs(REF_DATA))
    return r.lines(pointer), r.warnings


def test_recipe_pointer_becomes_the_recipe() -> None:
    lines, warnings = _expand(
        {"type": "statblock", "tag": "recipe", "name": "Test Rolls", "source": "TB"}
    )
    assert lines == [
        "Recipe: Test Rolls",
        "Makes about 40 rolls. Serves 4–6 (as a snack).",
        "Ingredients",
        "- 1 to 2 sheets puff pastry",
        "- ½ cup cream",
        "- One 12-ounce bottle ale",
        "- Salt to taste",
        "Glaze",
        "- 1 egg",
        "Equipment",
        "- 2 baking sheets",
        "Instructions",
        "1. Preheat the oven.",
        "2. To make the glaze: Beat the egg.",
        "Cook's notes",
        "Use any pastry.",
    ]
    assert not warnings


def test_crochet_pointer_becomes_the_pattern() -> None:
    lines, warnings = _expand(
        {"type": "statblock", "tag": "crochet", "name": "Tiny Cube", "source": "TB"}
    )
    assert lines == [
        "Crochet pattern: Tiny Cube",
        "Designer: Ann Example",
        "Skill level: beginner. Type: amigurumi.",
        "Size: height 4 in. / 10 cm, width 4 in. / 10 cm",
        "Size varies with tension.",
        "Yarn",
        "Worsted weight yarn",
        "Hook: 4 mm",
        "Gauge",
        "16 sc = 4 in.",
        "Notions",
        "- Stuffing",
        "Stitches",
        "- Back Loop Only (blo): Work through back loop only",
        "Notes",
        "Work in rounds.",
        "Instructions",
        "Body",
        "- Round 1: ch2, 6sc (6)",
        "Finishing",
        "Weave in ends.",
    ]
    assert not warnings


def test_deck_pointer_lists_its_cards() -> None:
    lines, warnings = _expand(
        {"type": "statblock", "tag": "deck", "name": "Test Deck", "source": "TB"}
    )
    assert lines == [
        "Deck: Test Deck",
        "Draw one card per day.",
        "Ace",
        "You gain a boon.",
        "Flaw",
        "You never stick to a plan.",
        "Blank",
    ]
    assert not warnings


def test_unknown_pointer_keeps_one_line() -> None:
    lines, warnings = _expand(
        {"type": "statblock", "tag": "recipe", "name": "Ghost Soup", "source": "TB"}
    )
    assert lines == ["Recipe: Ghost Soup"]
    assert warnings == {"ref:recipe"}


def test_without_refs_pointers_stay_one_line() -> None:
    r = Renderer()
    assert r.lines({"type": "statblock", "tag": "recipe", "name": "Test Rolls"}) == [
        "Recipe: Test Rolls"
    ]
    assert not r.warnings


def test_pointer_without_source_matches_a_unique_name() -> None:
    lines, warnings = _expand({"type": "statblock", "tag": "crochet", "name": "tiny cube"})
    assert lines[0] == "Crochet pattern: Tiny Cube" and len(lines) > 1
    assert not warnings


def test_pointer_without_source_and_two_matches_keeps_one_line() -> None:
    data = {**REF_DATA, "recipes.json": {"recipe": [
        {"name": "Stew", "source": "A", "ingredients": []},
        {"name": "Stew", "source": "B", "ingredients": []},
    ]}}  # fmt: skip
    r = Renderer(Refs(data))
    assert r.lines({"type": "statblock", "tag": "recipe", "name": "Stew"}) == ["Recipe: Stew"]
    assert r.warnings == {"ref:recipe"}
