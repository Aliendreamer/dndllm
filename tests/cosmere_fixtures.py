"""Synthetic Cosmere-like inputs for the tests. All text is invented; no book text is used.

Two kinds of fixture:
- page records (`chars`, `triangle`, `page`) for the extraction and section logic;
- small PDFs written with reportlab (`write_source`) for the PDF adapter and the whole build.
  They have two columns, headings at several sizes, drawn triangle icons, a filled box, running
  headers and page numbers at the page edges, and stat blocks with a repeated "Health:" line.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from reportlab.pdfgen import canvas

from dndllm.cosmere.records import Box, Char, Figure, Page, Shape

W, H = 600, 800  # fixture page size in points
BODY, BOLD = "Helvetica", "Helvetica-Bold"
CHAR_WIDTH = 0.5  # record fixtures: each character is half its font size wide


# ---- page records ----------------------------------------------------------------------------


def chars(
    text: str, x: float, top: float, size: float = 9.5, font: str = BODY, mcid=None
) -> list[Char]:
    """One record per character of `text`, laid out left to right from `x` on one line."""
    out, w = [], size * CHAR_WIDTH
    for i, ch in enumerate(text):
        x0 = x + i * w
        out.append(Char(x0, x0 + w, top, top + size, text=ch, font=font, size=size, mcid=mcid))
    return out


def triangle(x: float, top: float, mcid=None) -> Shape:
    """An action icon: a filled triangle 7 wide and 8 high, drawn as one 4-point path."""
    return Shape(x, x + 7, top, top + 8, points=4, mcid=mcid)


def page(*runs: list[Char], number: int = 1, **kw) -> Page:
    return Page(number, W, H, chars=[c for run in runs for c in run], **kw)


def labelled(label: str, mcid: int) -> Figure:
    return Figure(label, frozenset({mcid}))


def box(x0: float, x1: float, top: float, bottom: float) -> Box:
    return Box(x0, x1, top, bottom)


# ---- PDFs ------------------------------------------------------------------------------------

LEFT, RIGHT = 50, 320  # column x positions

WRAPPED_LEFT = [
    "The highstorm rolls across the broken plains,",
    "and every scout on the plateau turns to watch",
    "the wall of rain come closer with each breath.",
]
WRAPPED_RIGHT = [
    "On the far side of the chasm the bridge crews",
    "wait for the order to run, their packs light",
    "and their eyes on the sky above the camp.",
]


def _text(c: canvas.Canvas, x: float, y_top: float, text: str, size=9.5, font=BODY) -> float:
    """Draw `text` with its top at `y_top` (from the page top); return the x where it ends."""
    c.setFont(font, size)
    c.drawString(x, H - y_top - size * 0.8, text)
    return x + c.stringWidth(text, font, size)


def _triangle(c: canvas.Canvas, x: float, y_top: float) -> None:
    y = H - y_top - 8
    path = c.beginPath()
    path.moveTo(x, y)
    path.lineTo(x, y + 8)
    path.lineTo(x + 7, y + 4)
    path.close()
    c.drawPath(path, stroke=0, fill=1)


def _furniture(c: canvas.Canvas, number: int) -> None:
    _text(c, LEFT, 15, "THE TEST BOOK", size=8)  # running header, top edge
    _text(c, W / 2, H - 25, str(number), size=8)  # page number, bottom edge


def _book_alpha(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=(W, H))
    # page 1: contents, a chapter and a section, two columns, icons in a sentence and a heading
    _furniture(c, 1)
    _text(c, LEFT, 60, "Contents", size=18)
    _text(c, LEFT, 90, "Chapter One: Storms 1")
    _text(c, LEFT, 140, "Chapter One: Storms", size=24)
    _text(c, LEFT, 180, "Gathering Light", size=18)
    y = 220
    for line in WRAPPED_LEFT:
        _text(c, LEFT, y, line)
        y += 12
    end = _text(c, LEFT, y, "Use ")
    _triangle(c, end + 2, y)
    _text(c, end + 13, y, "to Disengage from the fight.")
    y = 220
    for line in WRAPPED_RIGHT:
        _text(c, RIGHT, y, line)
        y += 12
    _triangle(c, RIGHT, y + 20)
    _text(c, RIGHT + 12, y + 18, "Stonestance", size=16)
    _text(c, RIGHT, y + 44, "Your feet hold the ground like roots of stone.")
    c.showPage()
    # page 2: a filled box with its own title next to body text
    _furniture(c, 2)
    c.setFillGray(0.85)
    c.rect(LEFT - 10, H - 400, 250, 200, stroke=0, fill=1)
    c.setFillGray(0)
    _text(c, LEFT, 215, "Highstorm Warnings", size=12, font=BOLD)
    _text(c, LEFT, 240, "Wardens ring the bells an hour before the storm.")
    _text(c, RIGHT, 215, "Outside the box the story of the camp goes on.")
    c.showPage()
    # pages 3-6: adversary stat blocks, each with a "Health:" line in the body
    for n, name in enumerate(["Chasm Hound", "Ridge Scout", "Storm Warden", "Cave Lurker"], 3):
        _furniture(c, n)
        _text(c, LEFT, 60, name, size=18)
        _text(c, LEFT, 90, f"Health: {10 + n} ({n}-{20 + n})")
        _text(c, LEFT, 102, "Deflect: 1")
        _text(c, LEFT, 114, "Physical Skills: Athletics +4")
        _text(c, LEFT, 130, f"The {name.lower()} waits in the dark for prey.")
        c.showPage()
    c.save()


def _book_beta(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=(W, H))
    _text(c, LEFT, 60, "Rules Overview", size=24)
    _text(c, LEFT, 100, "Roll the dice and add your skill to the result.")
    c.showPage()
    c.save()


def write_source(folder: Path) -> Path:
    """A source folder with two books: `alpha.pdf` (6 pages) and `general/beta.pdf` (1 page)."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "general").mkdir(exist_ok=True)
    _book_alpha(folder / "alpha.pdf")
    _book_beta(folder / "general" / "beta.pdf")
    return folder


HEADINGS = [
    {"level": 1, "min_size": 20},
    {"level": 2, "min_size": 17},
    {"level": 3, "min_size": 15.5},
    {"level": 4, "min_size": 11.5, "font": "Bold"},
]


def config_dict(source: Path, out: Path) -> dict:
    return {
        "source_dir": str(source),
        "out_dir": str(out),
        "seed": 1234,
        "val_fraction": 0.2,
        "quiz_fraction": 0.2,
        "headings": HEADINGS,
        "cut_levels": 3,
        "max_tokens": 1500,
        "skip_titles": ["Contents", "Index", "Credits"],
        "watermark_fonts": [],
        "logo_texts": [],
        "handwritten_fonts": [],
        "books": [
            {
                "file": "alpha.pdf",
                "key": "alpha",
                "title": "Alpha Handbook",
                "setting": "Stormlight",
                "book_kind": "core",
            },
            {
                "file": "general/beta.pdf",
                "key": "beta",
                "title": "Beta Overview",
                "setting": "none",
                "book_kind": "core",
            },
        ],
    }


def write_config(path: Path, source: Path, out: Path) -> Path:
    path.write_text(yaml.safe_dump(config_dict(source, out), sort_keys=False))
    return path
