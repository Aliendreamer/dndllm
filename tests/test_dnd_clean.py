import pytest

from dndllm.dnd.clean import clean_page
from tests.dnd_fixtures import LORE_WITH_BULLETS, MONSTER, RULE, SPELL_2014, SPELL_2024

# --- 2.1 split words and wrapped prose ---


def test_split_word_is_rejoined():
    text = "Title\nA creature takes 2d10 Cold damage or half as much dam-\nage on a successful one."
    assert "half as much damage on a successful one." in clean_page(text)


def test_hyphen_before_a_capital_is_kept():
    text = "Title\nThe party met a traveler who was a proud Half-\nElf from the northern hills."
    assert "proud Half-Elf from the northern hills." in clean_page(text)


def test_compound_split_at_its_own_hyphen_keeps_the_hyphen():
    text = "Title\nEach creature standing inside the 20-foot-\nradius sphere makes a saving throw."
    assert "20-foot-radius sphere" in clean_page(text)


def test_wrapped_column_lines_are_joined():
    text = (
        "Title\nThe ruins lie beneath the old city walls, and\n"
        "few who enter them ever return to the surface\nto tell of what they saw."
    )
    assert clean_page(text) == (
        "Title\nThe ruins lie beneath the old city walls, and few who enter "
        "them ever return to the surface to tell of what they saw."
    )


def test_lines_ending_a_sentence_are_not_joined():
    text = "Title\nThe first paragraph ends right here with a stop.\nThe second paragraph begins."
    assert clean_page(text) == text


def test_short_lines_are_not_joined():
    text = "Title\nShort line\nAnother short line"
    assert clean_page(text) == text


@pytest.mark.parametrize("text", [RULE, SPELL_2014])
def test_unwrapped_text_is_unchanged(text):
    assert clean_page(text) == text


# --- 2.2 protected lines ---


def test_spell_header_lines_stay_and_prose_after_is_joined():
    lines = clean_page(SPELL_2024).split("\n")
    assert lines[:6] == SPELL_2024.split("\n")[:6]  # name, level line, Casting Time … Duration
    assert lines[6] == (
        "A spray of frost bursts from a point you choose within range. Each creature "
        "in a 10-foot Sphere makes a Constitution saving throw, taking 3d6 Cold "
        "damage on a failed save or half as much damage on a successful one."
    )
    assert lines[7] == (
        "Using a Higher-Level Spell Slot. The damage increases by 1d6 for each "
        "spell slot level above 2."
    )
    assert len(lines) == 8


def test_monster_stat_lines_stay_and_action_prose_is_joined():
    lines = clean_page(MONSTER).split("\n")
    original = MONSTER.split("\n")
    assert lines[:13] == original[:13]  # name … CR, and the "Actions" heading
    assert lines[13] == (
        "Headbutt. Melee Attack Roll: +4, reach 5 ft. Hit: 5 (1d6 + 2) Bludgeoning "
        "damage, and the target can't take Reactions until the start of its next "
        "turn."
    )
    assert len(lines) == 14


def test_bullets_are_never_joined():
    lines = clean_page(LORE_WITH_BULLETS).split("\n")
    assert (
        lines[1]
        == "Members of the guild keep three promises that they repeat at every meeting of the "
        "guild:"
    )
    assert lines[2:] == ["• Keep the lamps lit.", "• Share the road.", "• Never sell a map twice."]


def test_level_heading_is_not_glued_to_wrapped_prose():
    text = (
        "Oath of Embers\nPaladins of this oath swear to keep the hearth fires\n"
        "Level 3: Ember Spells\nYou always have these spells prepared."
    )
    lines = clean_page(text).split("\n")
    assert "Level 3: Ember Spells" in lines


def test_title_line_is_never_joined():
    text = "A Very Long Title That Has No Punctuation At All\nbody text follows here."
    assert clean_page(text).split("\n")[0] == "A Very Long Title That Has No Punctuation At All"


def test_unicode_and_line_endings_are_normalized():
    assert clean_page("Café\r\nbody.") == "Café\nbody."


def test_protected_line_with_an_open_parenthesis_continues():
    text = (
        "Alarm Bell\nCasting Time: 1 minute\nComponents: V, S, M (a tiny bell and a piece of\n"
        "fine silver wire)\nDuration: 8 hours"
    )
    lines = clean_page(text).split("\n")
    assert "Components: V, S, M (a tiny bell and a piece of fine silver wire)" in lines
    assert "Duration: 8 hours" in lines


def test_protected_line_ending_in_a_comma_continues():
    text = (
        "Cave Sage\nSkills Arcana +5, History +5, Insight +2, Perception +2,\nReligion +5\n"
        "Senses Passive Perception 12"
    )
    lines = clean_page(text).split("\n")
    assert "Skills Arcana +5, History +5, Insight +2, Perception +2, Religion +5" in lines
    assert "Senses Passive Perception 12" in lines


def test_continuation_never_swallows_the_next_stat_line():
    text = "Cave Sage\nSkills Arcana +5,\nSenses Passive Perception 12"
    assert clean_page(text).split("\n")[1:] == ["Skills Arcana +5,", "Senses Passive Perception 12"]


def test_label_lines_start_new_lines():
    text = (
        "Lamplighter\nAbility Scores: Dexterity, Wisdom, Charisma\n"
        "Feat: Alert (see chapter 5)\n"
        "Skill Proficiencies: Perception and Stealth\nTool Proficiency: Tinker's Tools\n"
        "Equipment: Choose A or B: (A) Lamp, Oil (3 flasks), Ladder,\n"
        "Tinker's Tools; or (B) 50 GP\n"
        "You spent your early years climbing ladders across the old city every night."
    )
    assert clean_page(text).split("\n") == [
        "Lamplighter",
        "Ability Scores: Dexterity, Wisdom, Charisma",
        "Feat: Alert (see chapter 5)",
        "Skill Proficiencies: Perception and Stealth",
        "Tool Proficiency: Tinker's Tools",
        "Equipment: Choose A or B: (A) Lamp, Oil (3 flasks), Ladder, Tinker's Tools; or (B) 50 GP",
        "You spent your early years climbing ladders across the old city every night.",
    ]


def test_label_paragraph_continues_into_a_lowercase_line():
    text = (
        "Lamp Shop\nOrder: Trade\nTrade: Stock Lamps. When you issue the Trade\n"
        "order to this shop, its keeper buys new lamps."
    )
    assert clean_page(text).split("\n")[1:] == [
        "Order: Trade",
        "Trade: Stock Lamps. When you issue the Trade order to this shop, its keeper buys new "
        "lamps.",
    ]


def test_number_split_at_its_hyphen_is_rejoined():
    text = "Title\nEach creature inside the spell's area, a 20-\nfoot-radius sphere, is pulled up."
    assert "a 20-foot-radius sphere, is pulled up." in clean_page(text)


def test_level_table_rows_stay_on_their_own_lines():
    text = (
        "Archer Features\nLevel Proficiency Bonus Features\n1st +2 Fighting Style, Second Wind\n"
        "2nd +2 Action Surge, Tactical Mind\n3rd +2 Martial Archetype, Subclass"
    )
    assert clean_page(text) == text


@pytest.mark.parametrize(
    "stat_line",
    ["Saving Throws Str +4, Con +3", "Condition Immunities charmed, frightened"],
)
def test_stat_lines_after_a_long_line_start_their_own_line(stat_line):
    scores = "14 (+2) 12 (+1) 11 (+0) 6 (-2) 10 (+0) 7 (-2) and a long tail"
    text = f"Gnoll Raider\n{scores}\n{stat_line}\n"
    assert clean_page(text).split("\n")[2] == stat_line
