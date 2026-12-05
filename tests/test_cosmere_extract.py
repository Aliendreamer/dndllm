from dndllm.cosmere.extract import ExtractRules, Slot, extract_book, extract_page, signature
from dndllm.cosmere.pdf import read_pages
from dndllm.cosmere.records import Char, Figure, Shape
from tests.cosmere_fixtures import box, chars, labelled, page, triangle, write_source

RULES = ExtractRules()


def _texts(lines):
    return [line.plain() for line in lines]


# ---- 3.2 lines in stream order ---------------------------------------------------------------


def test_lines_follow_stream_order_and_spaces_come_from_gaps():
    left = chars("Left column line one.", 50, 100) + chars("Left line two.", 50, 112)
    right = chars("Right column top.", 320, 100)
    lines, _ = extract_page(page(left, right), RULES)
    assert _texts(lines) == ["Left column line one.", "Left line two.", "Right column top."]


def test_word_gap_without_a_space_char_becomes_a_space():
    run = chars("Wind", 50, 100) + chars("rises", 50 + 4 * 4.75 + 3, 100)
    lines, _ = extract_page(page(run), RULES)
    assert _texts(lines) == ["Wind rises"]


def test_dingbat_placeholders_are_dropped():
    placeholder = chars(" ", 69, 100, font="CosmereDingbats")
    run = chars("Use ", 50, 100) + placeholder + chars("it", 80, 100)
    lines, _ = extract_page(page(run), RULES)
    assert _texts(lines) == ["Use it"]


def test_line_records_font_size_and_page():
    lines, _ = extract_page(page(chars("Gathering Light", 50, 60, size=18), number=4), RULES)
    (line,) = lines
    assert (line.page, line.size, line.font) == (4, 18, "Helvetica")


# ---- 3.3 boxes -------------------------------------------------------------------------------


def test_text_inside_a_filled_rectangle_is_marked_as_box():
    inside = chars("Wardens ring the bells.", 60, 220)
    outside = chars("The camp goes on.", 320, 220)
    lines, _ = extract_page(page(inside, outside, rects=[box(40, 290, 200, 400)]), RULES)
    assert [(line.plain(), line.box) for line in lines] == [
        ("Wardens ring the bells.", True),
        ("The camp goes on.", False),
    ]


def test_small_rectangles_and_full_page_backgrounds_are_not_boxes():
    run = chars("Plain text.", 60, 220)
    rects = [box(55, 70, 215, 230), box(0, 600, 0, 800)]
    lines, _ = extract_page(page(run, rects=rects), RULES)
    assert not lines[0].box


# ---- 3.4 icons by label ----------------------------------------------------------------------


def _sentence_with_icons():
    """'use ▷ to gain ▶ to Disengage' with both icons labelled."""
    run = chars("use", 50, 100)  # ends at 64.25
    run += chars("to gain", 76, 100)  # ends at 109.25
    run += chars("to Disengage", 121, 100)
    shapes = [
        Shape(66, 73, 101, 109, points=4, mcid=1),
        Shape(66.5, 72.5, 101.5, 108.5, points=4, mcid=1),
        triangle(111.5, 101, mcid=2),
    ]
    figures = [labelled("Free Action", 1), labelled("Action", 2)]
    return page(run, shapes=shapes, figures=figures)


def test_labelled_icons_become_tokens_in_place():
    lines, stats = extract_page(_sentence_with_icons(), RULES)
    assert lines[0].render({}) == "use [free action] to gain [1 action] to Disengage"
    assert stats["icons labelled"] == 2


def test_icon_before_a_heading_starts_the_heading_line():
    heading = chars("Stonestance", 62, 100, size=16)
    lines, _ = extract_page(
        page(heading, shapes=[triangle(50, 104, mcid=5)], figures=[labelled("ACTION\x00", 5)]),
        RULES,
    )
    assert lines[0].render({}) == "[1 action] Stonestance"


def test_labels_are_case_insensitive_and_metals_are_tokens():
    run = chars("Burn", 50, 100) + chars("now", 80, 100)
    shapes = [triangle(71, 101, mcid=1)]
    lines, _ = extract_page(page(run, shapes=shapes, figures=[labelled("STEEL", 1)]), RULES)
    assert lines[0].render({}) == "Burn [steel] now"
    run = chars("Gain", 50, 100) + chars("here", 80, 100)
    lines, _ = extract_page(
        page(run, shapes=[triangle(71, 101, mcid=1)], figures=[labelled("opportunity", 1)]), RULES
    )
    assert lines[0].render({}) == "Gain [opportunity] here"


# ---- 3.5 unlabelled icons, the learned catalog -----------------------------------------------


def _unlabelled_sentence():
    run = chars("Spend", 50, 100) + chars("now", 86, 100)
    return page(run, shapes=[triangle(76, 101)])


def test_unlabelled_icon_gets_a_slot_with_its_signature():
    lines, stats = extract_page(_unlabelled_sentence(), RULES)
    (slot,) = [p for p in lines[0].parts if isinstance(p, Slot)]
    assert slot.token is None and slot.sig == signature([triangle(76, 101)])
    assert stats["icons unlabelled"] == 1


def test_learned_catalog_fills_unlabelled_slots():
    lines, _ = extract_page(_unlabelled_sentence(), RULES)
    catalog = {signature([triangle(0, 0)]): "1 action"}
    assert lines[0].render(catalog) == "Spend [1 action] now"


def test_unknown_shape_renders_nothing():
    lines, _ = extract_page(_unlabelled_sentence(), RULES)
    assert lines[0].render({}) == "Spend now"
    assert lines[0].unknown_icons({}) == 1


def test_shape_away_from_text_is_ignored():
    lines, stats = extract_page(page(chars("Text", 50, 100), shapes=[triangle(300, 400)]), RULES)
    assert _texts(lines) == ["Text"] and not stats["icons unlabelled"]


def test_large_shapes_are_not_icons():
    big = Shape(70, 100, 100, 130, points=4)
    lines, stats = extract_page(page(chars("Text", 50, 110), shapes=[big]), RULES)
    assert not any(isinstance(p, Slot) for p in lines[0].parts)


# ---- 3.6 graphic stat values -----------------------------------------------------------------


def test_stat_badge_label_becomes_a_line_in_the_stat_block():
    block = chars("Ridge Scout", 50, 60, size=18) + chars("Health: 12", 50, 120)
    badge = Figure("Strength 2. Physical Defense 1", frozenset({7}))
    shapes = [Shape(50, 90, 85, 110, points=30, mcid=7)]
    lines, stats = extract_page(page(block, shapes=shapes, figures=[badge]), RULES)
    assert _texts(lines) == ["Ridge Scout", "Strength 2. Physical Defense 1", "Health: 12"]
    assert stats["stat labels"] == 1


def test_other_labels_are_dropped_and_counted():
    art = Figure("A soldier on a bridge in the rain", frozenset({3}))
    shapes = [Shape(300, 500, 300, 500, points=40, mcid=3)]
    lines, stats = extract_page(page(chars("Text", 50, 100), shapes=shapes, figures=[art]), RULES)
    assert _texts(lines) == ["Text"] and stats["other labels"] == 1


# ---- 3.7 page furniture ----------------------------------------------------------------------


def test_drop_cap_repeating_the_first_letter_is_dropped():
    cap = [Char(50, 80, 100, 157, text="T", font="Drop", size=57)]
    lines, stats = extract_page(page(cap, chars("The storm came.", 85, 100)), RULES)
    assert _texts(lines) == ["The storm came."] and stats["drop caps"] == 1


def test_drop_cap_that_is_the_only_copy_joins_its_word():
    cap = [Char(50, 80, 100, 157, text="T", font="Drop", size=57)]
    lines, _ = extract_page(page(cap, chars("he storm came.", 85, 100)), RULES)
    assert _texts(lines) == ["The storm came."]


def test_watermark_fonts_are_dropped():
    rules = ExtractRules(watermark_fonts=("Stamp",))
    run = chars("Real text.", 50, 100) + chars("CORE RULEBOOK VERSION", 50, 300, font="Stamp")
    lines, _ = extract_page(page(run), rules)
    assert _texts(lines) == ["Real text."]


def test_edge_furniture_is_removed_but_repeated_body_lines_stay(tmp_path):
    source = write_source(tmp_path / "src")
    book = extract_book(read_pages(source / "alpha.pdf"), RULES)
    texts = _texts(book.lines)
    assert "THE TEST BOOK" not in texts
    assert not [t for t in texts if t.isdigit()]
    assert sum(t.startswith("Health:") for t in texts) == 4
    assert book.stats["furniture lines"] == 12  # a header and a page number on each of 6 pages


def test_whole_fixture_page_reads_in_order(tmp_path):
    source = write_source(tmp_path / "src")
    book = extract_book(read_pages(source / "alpha.pdf"), RULES)
    rendered = [line.render({signature([triangle(0, 0)]): "1 action"}) for line in book.lines]
    assert "Use [1 action] to Disengage from the fight." in rendered
    assert "[1 action] Stonestance" in rendered
    assert rendered.index("the wall of rain come closer with each breath.") < rendered.index(
        "On the far side of the chasm the bridge crews"
    )


def test_book_round_trips_through_json(tmp_path):
    source = write_source(tmp_path / "src")
    book = extract_book(read_pages(source / "alpha.pdf"), RULES)
    again = type(book).from_json(book.to_json())
    assert again == book


# ---- reading order: blocks ordered by column (design D3, revised) ----------------------------


def test_right_column_written_first_is_read_after_the_left():
    right = chars("History of the storms.", 320, 100) + chars("Right line two.", 320, 112)
    left = chars("Welcome to the plains.", 50, 100) + chars("Left line two.", 50, 112)
    lines, _ = extract_page(page(right, left), RULES)
    assert _texts(lines) == [
        "Welcome to the plains.",
        "Left line two.",
        "History of the storms.",
        "Right line two.",
    ]


def test_full_width_block_splits_the_page_into_bands():
    top_right = chars("Top right.", 320, 100)
    top_left = chars("Top left.", 50, 100)
    wide = chars("A table or heading that runs across both of the columns of the page.", 50, 300)
    wide += chars("Its second line runs across both columns of the page just as wide.", 50, 312)
    low_right = chars("Low right.", 320, 400)
    low_left = chars("Low left.", 50, 400)
    lines, _ = extract_page(page(top_right, wide, low_right, top_left, low_left), RULES)
    assert [t.split()[0] for t in _texts(lines)] == ["Top", "Top", "A", "Its", "Low", "Low"]
    assert _texts(lines)[0] == "Top left." and _texts(lines)[4] == "Low left."


def test_sidebar_keeps_its_place_in_its_column():
    above = chars("Column text above.", 50, 100)
    below = chars("Column text below.", 50, 300)
    sidebar = chars("Sidebar title", 50, 200) + chars("Sidebar text.", 50, 212)
    lines, _ = extract_page(page(above, below, sidebar), RULES)
    assert _texts(lines) == [
        "Column text above.",
        "Sidebar title",
        "Sidebar text.",
        "Column text below.",
    ]


def test_space_before_punctuation_is_removed():
    run = chars("Skate", 50, 100) + chars(". You glide.", 50 + 5 * 4.75 + 3, 100)
    lines, _ = extract_page(page(run), RULES)
    assert _texts(lines) == ["Skate. You glide."]
