"""The stricter answer score and the fitting tools (change tool-choice, C1 and C4)."""

import pytest

from dndllm.toolchat.score import fits, kind_of, strict


def ok(asked, right, answer, name="Bael"):
    return strict(asked, name, [right], answer)


@pytest.mark.parametrize(
    "asked,right,answer,passes",
    [
        ("str", ["24"], "Bael's Strength is **17**:\n\n> STR 24 DEX 17", False),
        ("str", ["24"], "Bael's Strength is **24**, his Dexterity 17.", True),
        ("str", ["24"], "Bael has\n> STR 24 DEX 17", True),  # only quoted: nothing else is claimed
        ("dex", ["1"], "In the *Monster Manual 2025* (2024 edition) it is **127** (p. 1).", False),
        ("ac", ["13"], "In the [2014] *Monster Manual* (page 259), D&D 5e, the AC is 13.", True),
        ("ac", ["13"], "See page 12: AC 13.", True),
        ("ac", ["18"], "Its attack bonus is +10 to hit. The AC is 18.", False),
        ("hp", ["199"], "It is 19d10 + 95, so 199 on average.", True),
        ("cr", ["1/4"], "Challenge rating 1/4.", True),
        ("cr", ["1/4"], "Challenge rating 4, or 1/4.", False),
        ("level", ["level 5", "5th-level"], "A 5th-level slot, not a 4th.", True),
        ("level", ["cantrip"], "It is a cantrip, so level 0.", True),
        ("level", ["cantrip"], "A 2nd-level spell, not a cantrip.", False),
        ("weight", ["400 lb", "400lb"], "It costs 35 gp and weighs 400 lb.", True),
        ("value", ["2 sp"], "It weighs 5 lb. and costs 2 sp.", True),
        ("value", ["2 sp"], "It costs 0 gp; elsewhere 2 sp.", False),
        ("value", ["1,000 gp", "1000 gp"], "It costs 1000 gp.", True),
        ("speed", ["40"], "With Dexterity 18 it walks 40 feet.", True),
        ("school", ["Enchantment"], 'It is "Abjuration" (*1st-level Enchantment*).', False),
        ("alignment", ["unaligned"], "It is Neutral. In 2014 it was Unaligned.", False),
        ("alignment", ["lawful neutral"], "Lawful Neutral.", True),
        ("rarity", ["very rare"], "A **very rare** item, not a rare one.", True),
        ("rarity", ["rare"], "It is very rare, or rare.", False),
        ("type", ["monstrosity"], "It is **not** a *beast* or a *fiend*—but a monstrosity.", True),
        ("type", ["fiend"], "In *Dungeons & Dragons* it is a fiend.", True),
        ("dmgType", ["piercing"], "It deals fire, I mean piercing damage.", False),
        ("duration", ["8 hours"], "Not 1 hour: 8 hours.", True),  # only the app's rule
        ("rules", ["half"], "It costs 30 feet, that is half your speed.", True),
    ],
)
def test_the_first_value_must_be_the_right_one(asked, right, answer, passes):
    assert ok(asked, right, answer) is passes


def test_the_things_own_name_is_no_value():
    assert ok("type", ["humanoid"], "The **Warlock of the Fiend** is a humanoid.",
              "Warlock of the Fiend")
    assert ok("school", ["Illusion"], "**Tasha’s Force** is an illusion.", "Tasha's Force")


def test_the_apps_rule_must_pass_too():
    assert not ok("ac", ["13"], "I do not know.")
    assert not strict("domains", "", [["Life"], ["Death"]], "Life.")


@pytest.mark.parametrize(
    "answer,passes",
    [
        ("I couldn’t find it. The closest is the Iron Golem, CR 16.", True),
        ("Good question! It isn't listed in the results. There is no entry.", True),
        ("The search results did not return it. There is no entry.", True),
        ("It is not actually a listed spell. There is no such spell.", True),
        ("Its CR is 13. It is in the book. The Colossus is not listed.", False),
    ],
)
def test_a_made_up_name_must_be_admitted_early(answer, passes):
    said = ["not listed", "couldn't find", "no results", "no entry", "no such"]
    assert ok("not-found", said, answer) is passes


def test_kinds():
    assert kind_of({"category": "ac"}) == "facts"
    assert kind_of({"category": "not-found"}) == "made-up"
    assert kind_of({"category": "crafting", "group": "choice"}) == "choice"


def test_fitting_tools():
    assert fits("rules", "ask_rules") and fits("rules", "search_dnd")
    assert not fits("rules", "search_entities") and not fits("rules", None)
    assert fits("crafting", "calculate_crafting") and not fits("value", "calculate_crafting")
    assert fits("lists", "list_entities") and fits("not-found", "search_entities")
