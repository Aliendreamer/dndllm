from dndllm.cosmere.config import parse_config
from dndllm.cosmere.extract import BookExtract, Line, Slot
from dndllm.cosmere.sections import SectionRules, clean_body, heading_level, split_sections
from tests.cosmere_fixtures import config_dict

RULES = SectionRules.from_config(parse_config(config_dict("src", "out")))
SIG = ((4,), 0.9)


def L(text, size=9.5, font="Helvetica", page=1, box=False, parts=None):  # noqa: N802
    return Line(page, 0, size, 50, 300, font, size, box=box, parts=parts or [text])


def H(level, text, page=1):  # noqa: N802
    size, font = {1: (24, "Helvetica"), 2: (18, "Helvetica"), 3: (16, "Helvetica")}.get(
        level, (12, "Helvetica-Bold")
    )
    return L(text, size=size, font=font, page=page)


def _split(lines, rules=RULES, catalog=None, tag_errors=()):
    book = BookExtract(pages=9, lines=lines, stats={}, tag_error_pages=list(tag_errors))
    return split_sections(book, rules, catalog or {})


# ---- 4.1 heading levels ----------------------------------------------------------------------


def test_heading_levels_by_size_and_font():
    assert heading_level(H(1, "Storms"), RULES) == 1
    assert heading_level(H(2, "Light"), RULES) == 2
    assert heading_level(H(3, "Stance"), RULES) == 3
    assert heading_level(H(4, "Highstorm Warnings"), RULES) == 4
    assert heading_level(L("A plain 12 pt line", size=12, font="Helvetica"), RULES) is None
    assert heading_level(L("Body text"), RULES) is None


def test_long_lines_and_handwriting_are_never_headings():
    assert heading_level(L("x" * 81, size=18), RULES) is None
    rules = SectionRules.from_config(
        parse_config({**config_dict("s", "o"), "handwritten_fonts": ["Scrawl"]})
    )
    assert heading_level(L("Note to self", size=18, font="Scrawl-Regular"), rules) is None


def test_wrapped_heading_lines_are_joined():
    sections, _ = _split([H(2, "The Long Road to"), H(2, "Urithiru"), L("Body.")])
    assert sections[0].path == ("The Long Road to Urithiru",)


# ---- 4.2 sectioning --------------------------------------------------------------------------


def test_sections_and_paths():
    lines = [
        H(1, "Chapter One"),
        L("Intro text."),
        H(2, "Gathering Light"),
        L("Light text."),
        H(3, "Stonestance"),
        L("Stance text."),
        H(2, "Second Section", page=3),
        L("More."),
    ]
    sections, _ = _split(lines)
    assert [(s.path, s.page) for s in sections] == [
        (("Chapter One",), 1),
        (("Chapter One", "Gathering Light"), 1),
        (("Chapter One", "Gathering Light", "Stonestance"), 1),
        (("Chapter One", "Second Section"), 3),
    ]


def test_minor_headings_stay_inside_as_lines():
    lines = [
        H(2, "Talents"),
        L("Intro."),
        H(4, "First Talent"),
        L("One."),
        H(4, "Second"),
        L("Two."),
    ]
    (section,), _ = _split(lines)
    assert section.text({}) == "Intro.\nFirst Talent\nOne.\nSecond\nTwo."


def test_lines_before_the_first_heading_are_counted_not_kept():
    sections, stats = _split([L("Cover text."), H(1, "Chapter"), L("Body.")])
    assert len(sections) == 1 and stats["lines before the first heading"] == 1


def test_decorative_numbers_and_logos_are_dropped():
    rules = SectionRules.from_config(
        parse_config({**config_dict("s", "o"), "logo_texts": ["COSMERE RPG"]})
    )
    lines = [H(1, "3"), H(1, "Chapter Three"), H(2, "COSMERE RPG"), H(1, "3 4 5 6"), L("Body.")]
    sections, stats = _split(lines, rules)
    assert [s.path for s in sections] == [("Chapter Three",)]
    assert stats["decorative lines"] == 3


def test_empty_sections_are_dropped():
    sections, _ = _split([H(1, "Part One"), H(2, "First"), L("Body.")])
    assert [s.path for s in sections] == [("Part One", "First")]


def test_sections_whose_body_renders_empty_are_dropped():
    unknown = L("", parts=[Slot(((9,), 1.0), None)])  # an unknown icon alone renders as nothing
    sections, _ = _split([H(2, "Ornament"), unknown, H(2, "Real"), L("Body.")])
    assert [s.path for s in sections] == [("Real",)]


# ---- 4.3 size limit --------------------------------------------------------------------------


def test_long_section_is_cut_at_minor_headings():
    rules = SectionRules.from_config(parse_config({**config_dict("s", "o"), "max_tokens": 50}))
    body = "Words that fill the section up well past its limit. " * 3
    lines = [H(2, "Big"), L("Opening."), H(4, "Part A"), L(body), H(4, "Part B"), L(body)]
    sections, stats = _split(lines, rules)
    assert [s.path for s in sections] == [("Big",), ("Big", "Part A"), ("Big", "Part B")]
    assert all("cut-for-size" in s.warnings for s in sections)
    assert sections[1].text({}).startswith("Words that fill")
    assert stats["sections cut for size"] == 1


def test_section_within_the_limit_is_not_cut():
    sections, _ = _split([H(2, "Small"), H(4, "Part A"), L("Short.")])
    assert len(sections) == 1 and not sections[0].warnings


# ---- 4.4 skip titles -------------------------------------------------------------------------


def test_skip_titles_drop_their_content_and_children():
    lines = [
        H(2, "Contents"),
        L("Chapter One 5"),
        H(3, "Part list"),
        L("Part One 7"),
        H(1, "Chapter One"),
        L("Body."),
        H(2, "INDEX"),
        L("Alethi, 12"),
    ]
    sections, stats = _split(lines)
    assert [s.path for s in sections] == [("Chapter One",)]
    assert stats["skipped sections"] == 2


# ---- 4.6 cleaning ----------------------------------------------------------------------------


def test_wrapped_paragraph_and_split_word_are_rejoined():
    body = [
        "The bridge crews wait for the order to run across",
        "the chasm, and the sergeant counts each of them be-",
        "fore the horn sounds.",
    ]
    assert clean_body(body) == (
        "The bridge crews wait for the order to run across the chasm, and the sergeant "
        "counts each of them before the horn sounds."
    )


def test_layout_lines_keep_their_own_lines():
    body = [
        "Every soldier in the warcamp knows the drill by heart",
        "Prerequisite: Stonestance talent",
        "[1 action] Strike the ground and make every foe nearby",
        "Strength 2. Physical Defense 1",
    ]
    assert clean_body(body).split("\n") == body


def test_soft_hyphens_become_hyphens():
    assert clean_body(["a thousand­foot­long chasm"]) == "a thousand-foot-long chasm"


def test_icon_slots_render_and_unknown_icons_are_warned():
    lines = [
        H(2, "Moves"),
        L("", parts=["Spend ", Slot(SIG, None), " to move."]),
        L("", parts=["Then ", Slot(((9,), 1.0), None), " again."]),
    ]
    (section,), stats = _split(lines, catalog={SIG: "1 action"})
    assert section.text({SIG: "1 action"}) == "Spend [1 action] to move.\nThen again."
    assert section.warnings == {"unknown-icon"}
    assert stats["unknown icons"] == 1


def test_box_and_tag_error_warnings():
    lines = [H(2, "Sidebar", page=2), L("Inside.", page=2, box=True)]
    (section,), _ = _split(lines, tag_errors=[2])
    assert section.warnings == {"in-box", "tag-error"}
