import pdfplumber

from tests.cosmere_fixtures import write_source


def test_every_fixture_pdf_opens(tmp_path):
    source = write_source(tmp_path / "src")
    pdfs = sorted(p.relative_to(source).as_posix() for p in source.rglob("*.pdf"))
    assert pdfs == ["alpha.pdf", "general/beta.pdf"]
    pages = {}
    for name in pdfs:
        with pdfplumber.open(source / name) as pdf:
            pages[name] = len(pdf.pages)
            assert pdf.pages[0].chars, name
    assert pages == {"alpha.pdf": 6, "general/beta.pdf": 1}


def test_alpha_has_icons_and_a_box(tmp_path):
    source = write_source(tmp_path / "src")
    with pdfplumber.open(source / "alpha.pdf") as pdf:
        first, second = pdf.pages[0], pdf.pages[1]
        assert [len(c["pts"]) for c in first.curves if c.get("fill")] == [4, 4]
        assert [r for r in second.rects if r.get("fill")]
