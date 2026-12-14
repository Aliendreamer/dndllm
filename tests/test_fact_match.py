"""The fact matcher: a port of DndMcpAICsharpFun's FactMatcher and its tests
(DndMcpAICsharpFun.Tests/Eval/Runner/FactMatcherTests.cs), so "passed" means the same in both."""

import pytest

from dndllm.fact_match import all_match, normalise


def test_normalise_strips_case_whitespace_and_commas():
    assert normalise("2,000 GP") == "2000gp"


def test_every_fact_is_needed():
    facts = [["d6"], ["intelligence"]]
    assert not all_match(facts, "Wizards use a d6")
    assert all_match(facts, "...d6... Intelligence and Wisdom")


def test_any_variant_is_enough():
    assert all_match([["3rd-level", "level 3", "3rd level"]], "It's a level 3 spell")


def test_like_the_original_no_facts_pass_and_an_empty_fact_does_not():
    assert all_match([], "anything")
    assert not all_match([[]], "anything")


@pytest.mark.parametrize(
    "variant, text",
    [
        ("d6", "a d60 die"),
        ("level 1", "a level 10 spell"),
        ("d10", "roll d100"),
        ("50 feet", "150 feet"),
        ("17", "170 feet"),
    ],
)
def test_no_match_inside_a_longer_number(variant, text):
    assert not all_match([[variant]], text)


def test_a_later_clean_occurrence_matches():
    assert all_match([["d6"]], "d60 or d6")


def test_json_unicode_escapes_are_decoded():
    assert all_match([["+2"]], '{"text":"a \\u002B2 bonus"}')
    assert all_match([["couldn't find"]], "I couldn\\u0027t find it")


def test_curly_apostrophes_fold():
    assert all_match([["couldn't find"]], "I couldn’t find it")
    assert all_match([["couldn't find"]], "I couldn‘t find it")


def test_a_fraction_is_not_a_number_prefix():
    assert not all_match([["challenge rating 1"]], "challenge rating 1/2")
    assert all_match([["challenge rating 1/2"]], "challenge rating 1/2")
    assert not all_match([["2"]], "1/2")


def test_hit_points_forms():
    facts = [["hit points 27", "hp 27"]]
    assert all_match(facts, "Hit Points: 27 (5d8 + 5)")
    assert all_match(facts, "HP 27")
    assert not all_match(facts, "HP 270")


def test_comma_numbers():
    assert all_match([["2000"]], "2,000 gp")


def test_markdown_and_labels_are_ignored():
    assert all_match([["750 gp"]], "That costs **750** gp in total")
    assert all_match([["level 3"]], "Level: 3")
    assert all_match([["d6"]], "hit die: `d6`")
    assert all_match([["dc 17"]], "**DC: 17**")


@pytest.mark.parametrize("dash", ["‑", "–", "−"])
def test_unicode_dashes_fold(dash):
    assert all_match([["3rd-level"]], f"3rd{dash}level spell")


def test_the_digit_edge_holds_after_noise_is_stripped():
    assert not all_match([["d6"]], "a d**60** die")


def test_parenthesised_cr_form():
    assert all_match([["(cr) of 3"]], "a **Challenge Rating (CR) of 3**.")


@pytest.mark.parametrize(
    "text, passed",
    [
        ("Stats: AC 17, 58 HP, STR 16", True),
        ("HP 58 and nothing else", True),
        ("She walks with pride", False),
    ],
)
def test_regex_variants_match_the_normalised_text(text, passed):
    assert all_match([[r"re:ac\d+", r"re:\d+hp", r"re:hp\d+"]], text) is passed
