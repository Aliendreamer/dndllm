"""Plain records of one PDF page: what the PDF adapter produces and everything else reads.

Coordinates are PDF points with the origin at the top left (`top` grows downwards), as in
pdfplumber. `mcid` links an object to the accessibility tag (Figure) that labels it.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Box:
    x0: float
    x1: float
    top: float
    bottom: float

    @property
    def mid_x(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def mid_y(self) -> float:
        return (self.top + self.bottom) / 2

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.bottom - self.top


@dataclass(frozen=True)
class Char(Box):
    text: str = ""
    font: str = ""
    size: float = 0.0
    mcid: int | None = None


@dataclass(frozen=True)
class Shape(Box):
    """One filled vector path; an icon is one or more of these drawn close together."""

    points: int = 0
    mcid: int | None = None


@dataclass(frozen=True)
class Figure:
    """An accessibility-tagged figure: its label and the marked content it covers."""

    label: str
    mcids: frozenset[int]


@dataclass
class Page:
    number: int  # 1-based
    width: float
    height: float
    chars: list[Char] = field(default_factory=list)  # in PDF stream order
    shapes: list[Shape] = field(default_factory=list)
    rects: list[Box] = field(default_factory=list)  # filled rectangles (boxes, panels)
    figures: list[Figure] = field(default_factory=list)
    tag_error: bool = False  # the page's tags could not be read: no labels on this page
