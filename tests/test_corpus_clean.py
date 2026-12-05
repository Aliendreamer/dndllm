import json

import pytest

from dndllm.corpus.clean import (
    Drop,
    clean_text,
    est_tokens,
    gutenberg_keep,
    gutenberg_text,
    text_sha1,
)


def test_clean_text_normalizes_and_trims():
    # "e" + combining acute → NFC "é"; surrounding whitespace removed
    assert clean_text("  Café \n") == "Café"


def test_clean_text_collapses_blank_lines():
    assert clean_text("a\n\n\n\n\nb\n\nc") == "a\n\n\nb\n\nc"


def test_clean_text_normalizes_line_endings():
    assert clean_text("a\r\nb\rc") == "a\nb\nc"


def test_est_tokens_is_chars_over_four_rounded_up():
    assert est_tokens("") == 0
    assert est_tokens("abcd") == 1
    assert est_tokens("abcde") == 2


def test_sha1_is_stable_and_text_sensitive():
    assert text_sha1("hello") == text_sha1("hello")
    assert text_sha1("hello") != text_sha1("hello!")
    assert len(text_sha1("x")) == 20


def test_drop_reasons_are_named():
    assert {d.value for d in Drop} >= {"empty", "too_short", "duplicate", "not_fiction",
                                       "author_not_public_domain", "not_english", "bad_metadata"}


def _meta(**kw) -> str:
    base = {"language": "en", "text_id": 1, "title": "T", "subjects": "", "locc": "PR",
            "bookshelves": "", "authors": "Doyle, Arthur Conan, 1859-1930"}
    return json.dumps(base | kw)


PREFIXES = ("PR", "PS", "PZ")


@pytest.mark.parametrize(
    ("meta", "expected"),
    [
        (_meta(), None),
        (_meta(locc="PS"), None),
        (_meta(locc="QA", subjects="Mathematics"), Drop.NOT_FICTION),
        (_meta(locc="", subjects="Adventure stories; Fiction"), None),
        (_meta(locc="DA", bookshelves="Science Fiction"), None),
        (_meta(authors="Someone, Alive, 1950-"), Drop.AUTHOR_NOT_PD),
        (_meta(authors="Late, Writer, 1900-1960"), Drop.AUTHOR_NOT_PD),
        (_meta(authors="Anonymous"), Drop.AUTHOR_NOT_PD),
        # comma-joined people is not Gutenberg's format ("; " is): excluded, to be safe
        (_meta(authors="Doyle, Arthur Conan, 1859-1930, Bell, Joseph, 1837-1911"),
         Drop.AUTHOR_NOT_PD),
        (_meta(authors="Doyle, Arthur Conan, 1859-1930, Young, Author, 1920-1999"),
         Drop.AUTHOR_NOT_PD),
        (_meta(authors="Homer, 751? BCE-651? BCE"), None),
        (_meta(authors="Austen, Jane, 1775-1817"), None),
        (_meta(language="de"), Drop.NOT_ENGLISH),
        ("not json", Drop.BAD_METADATA),
        (_meta(authors="Doyle, Arthur Conan, 1859-1930, Anonymous"), Drop.AUTHOR_NOT_PD),
        # real Gutenberg formats: authors separated by "; ", roles in brackets
        (_meta(authors="Twain, Mark, 1835-1910"), None),
        (_meta(authors="Dickens, Charles, 1812-1870; Leech, John, 1817-1864 [Illustrator]"), None),
        (_meta(authors="Hugo, Victor, 1802-1885; Hapgood, Isabel Florence, 1850-1928 [Translator]"),
         None),
        (_meta(authors="Epictetus, 55-135; Crossley, Hastings [Translator]"), Drop.AUTHOR_NOT_PD),
        (_meta(authors="Unknown; Doe, J., 1800-1850"), Drop.AUTHOR_NOT_PD),
        (_meta(authors="A, 1800-1850; Unknown; B, 1860-1900"), Drop.AUTHOR_NOT_PD),
        (_meta(authors="Various"), Drop.AUTHOR_NOT_PD),
        (_meta(authors="Bryant, Sara Cone, 1873-"), Drop.AUTHOR_NOT_PD),
        (_meta(authors="Marshall, Logan, 1884- [Editor]"), Drop.AUTHOR_NOT_PD),
        (_meta(authors="Shakespeare, William, 1564?-1616"), None),
        (_meta(authors="Virgil, 70 BCE-19 BCE"), None),
        (_meta(locc="PR; PZ"), None),
        (_meta(locc="B; PA"), Drop.NOT_FICTION),
        # unexpected shapes never crash
        (_meta(language=["en"]), None),
        (_meta(locc=["PR"]), None),
        (_meta(authors=None), Drop.AUTHOR_NOT_PD),
        (json.dumps(["not", "a", "dict"]), Drop.BAD_METADATA),
    ],
)
def test_gutenberg_keep(meta, expected):
    assert gutenberg_keep(meta, cutoff=1955, locc_prefixes=PREFIXES) == expected


def test_gutenberg_text_strips_boilerplate_and_unwraps():
    raw = (
        "*** START OF THE PROJECT GUTENBERG EBOOK THE TALE ***\n"
        "CHAPTER I\n\n"
        "It was a dark and\nstormy night; the rain\nfell in torrents.\n\n"
        "The end.\n"
        "*** END OF THE PROJECT GUTENBERG EBOOK THE TALE ***\n"
        "Updated editions will replace the previous one.\n"
    )
    text = gutenberg_text(raw)
    assert "PROJECT GUTENBERG" not in text
    assert "Updated editions" not in text
    assert "It was a dark and stormy night; the rain fell in torrents." in text
    assert text.startswith("CHAPTER I\n\n")
    assert text.endswith("The end.")


def test_gutenberg_text_without_markers_is_kept_whole():
    assert gutenberg_text("Line one\nline two.\n\nNext.") == "Line one line two.\n\nNext."


def test_gutenberg_text_cuts_old_style_license_markers():
    raw = ("License blah\n*END*THE SMALL PRINT! FOR PUBLIC DOMAIN EBOOKS*Ver.04.29.93*END*\n"
           "The story begins here.\n\nThe end.\n"
           "*** START: FULL LICENSE ***\nTHE FULL PROJECT GUTENBERG LICENSE\n")
    text = gutenberg_text(raw)
    assert text == "The story begins here.\n\nThe end."


def test_gutenberg_text_handles_double_spaced_books():
    # this dataset stores many books with a blank line after every wrapped line (CRLF CRLF);
    # there a blank line is a wrap, and two blank lines are a paragraph break
    raw = ("*** START OF THE PROJECT GUTENBERG EBOOK X ***\r\n\r\n"
           "Call me Ishmael. Some years ago\r\n\r\nnever mind how long.\r\n\r\n\r\n"
           "There now is your\r\n\r\ninsular city.\r\n\r\n"
           "*** END OF THE PROJECT GUTENBERG EBOOK X ***")
    assert gutenberg_text(raw) == (
        "Call me Ishmael. Some years ago never mind how long.\n\nThere now is your insular city."
    )
