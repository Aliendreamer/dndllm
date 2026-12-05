import re

from dndllm.lines import join_lines

WRAPPED = (
    "The storm rolls over the plateau long before the soldiers see it, and the\n"
    "wind carries the first drops of rain across the broken stone.\n"
)


def test_wrapped_prose_is_rejoined_without_a_layout():
    assert join_lines(WRAPPED) == (
        "The storm rolls over the plateau long before the soldiers see it, and the "
        "wind carries the first drops of rain across the broken stone."
    )


def test_split_word_is_rejoined():
    text = "The scouts followed the river until the cur-\nrent grew too strong to cross safely."
    assert join_lines(text) == (
        "The scouts followed the river until the current grew too strong to cross safely."
    )


def test_general_layout_lines_are_kept_without_a_system_pattern():
    text = (
        "A long opening sentence that wraps over to the next physical line of the\n"
        "• a bullet item that starts its own line in every system we read\n"
        "Prerequisite: a field line that also keeps its own line in every system\n"
    )
    assert join_lines(text).split("\n") == [
        "A long opening sentence that wraps over to the next physical line of the",
        "• a bullet item that starts its own line in every system we read",
        "Prerequisite: a field line that also keeps its own line in every system",
    ]


def test_system_layout_pattern_keeps_its_lines():
    text = "Every soldier on the plateau knew the drill by heart, and each kept\nHealth 12 (8-16)\n"
    plain = join_lines(text)
    kept = join_lines(text, re.compile(r"Health \d"))
    assert plain.count("\n") == 0
    assert kept.split("\n") == [
        "Every soldier on the plateau knew the drill by heart, and each kept",
        "Health 12 (8-16)",
    ]


def test_title_flag_never_joins_the_first_line():
    text = (
        "A Heading That Is Long Enough To Look Like Wrapped Prose\nand a lowercase line after it."
    )
    assert join_lines(text, title=True).split("\n")[0] == (
        "A Heading That Is Long Enough To Look Like Wrapped Prose"
    )
    assert join_lines(text).count("\n") == 0


def test_bullet_continues_into_a_line_opening_a_parenthesis():
    text = "• Location of one powerful creature\n(the guide's choice) that guards the gate\n"
    assert (
        join_lines(text)
        == "• Location of one powerful creature (the guide's choice) that guards the gate"
    )


def test_each_bullet_keeps_its_own_line():
    text = "• The first item of a list that is long enough to wrap\n• The second item\n"
    assert join_lines(text).split("\n") == [
        "• The first item of a list that is long enough to wrap",
        "• The second item",
    ]
