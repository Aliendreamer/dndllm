from dndllm.cosmere.pdf import figures_from_tree, read_pages
from tests.cosmere_fixtures import write_source


def test_pages_come_back_as_records(tmp_path):
    source = write_source(tmp_path / "src")
    pages = list(read_pages(source / "alpha.pdf"))
    assert [p.number for p in pages] == [1, 2, 3, 4, 5, 6]
    first = pages[0]
    assert (first.width, first.height) == (600, 800)
    text = "".join(c.text for c in first.chars)
    # stream order: the left column is complete before the right column starts
    assert text.index("each breath.") < text.index("On the far side")
    assert [s.points for s in first.shapes] == [4, 4]
    assert pages[1].rects and pages[1].rects[0].width == 250
    assert first.figures == [] and not first.tag_error


def test_char_records_carry_font_and_size(tmp_path):
    source = write_source(tmp_path / "src")
    chapter = [c for c in next(read_pages(source / "alpha.pdf")).chars if c.size > 20]
    assert "".join(c.text for c in chapter) == "Chapter One: Storms"
    assert chapter[0].font == "Helvetica"


def test_figures_from_tree_keep_labelled_nodes_with_content():
    tree = [
        {
            "type": "Sect",
            "children": [
                {"type": "Figure", "alt_text": "Two Actions\x00", "mcids": [3, 4]},
                {"type": "Figure", "alt_text": "A storm over the plains", "mcids": [9]},
                {"type": "Figure", "actual_text": "Reaction", "mcids": []},
                {"type": "P", "mcids": [1]},
            ],
        }
    ]
    figures = figures_from_tree(tree)
    assert [(f.label, sorted(f.mcids)) for f in figures] == [
        ("Two Actions", [3, 4]),
        ("A storm over the plains", [9]),
    ]


class _BrokenTags:
    width, height, chars, curves, rects = 600, 800, [], [], []

    @property
    def structure_tree(self):
        raise KeyError("damaged parent tree")


def test_damaged_tags_give_no_labels_and_a_flag():
    from dndllm.cosmere.pdf import _page

    page = _page(_BrokenTags(), 7)
    assert page.figures == [] and page.tag_error and page.number == 7


class _RotatedText:
    width, height, curves, rects, structure_tree = 600, 800, [], [], []
    chars = [
        {"x0": 50, "x1": 55, "top": 100, "bottom": 110, "text": "A", "fontname": "F", "size": 9.5},
        {
            "x0": 300,
            "x1": 310,
            "top": 100,
            "bottom": 105,
            "text": "Z",
            "fontname": "F",
            "size": 9.5,
            "upright": False,
        },
    ]


def test_rotated_characters_are_dropped():
    from dndllm.cosmere.pdf import _page

    assert [c.text for c in _page(_RotatedText(), 1).chars] == ["A"]
