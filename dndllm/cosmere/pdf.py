"""The only code that reads PDFs: a page → plain records (design D2). Uses pdfplumber (MIT)."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pdfplumber

from dndllm.cosmere.records import Box, Char, Figure, Page, Shape

_SUBSET = re.compile(r"^[A-Z]{6}\+")  # "ABCDEF+PlantinMTPro-Regular": the subset prefix


def _label(node: dict) -> str:
    return (node.get("actual_text") or node.get("alt_text") or "").replace("\x00", "").strip()


def figures_from_tree(tree: list[dict]) -> list[Figure]:
    """Labelled nodes that cover marked content, in document order."""
    found: list[Figure] = []

    def walk(node: dict) -> None:
        label = _label(node)
        if label and node.get("mcids"):
            found.append(Figure(label, frozenset(node["mcids"])))
        for child in node.get("children") or []:
            walk(child)

    for node in tree:
        walk(node)
    return found


def _page(pl_page, number: int) -> Page:
    chars = [
        Char(
            c["x0"],
            c["x1"],
            c["top"],
            c["bottom"],
            text=c["text"],
            font=_SUBSET.sub("", c["fontname"]),
            size=round(c["size"], 2),
            mcid=c.get("mcid"),
        )
        for c in pl_page.chars
        if c.get("upright", True)  # rotated text: map labels and sideways credits, not prose
    ]
    shapes = [
        Shape(o["x0"], o["x1"], o["top"], o["bottom"], points=len(o["pts"]), mcid=o.get("mcid"))
        for o in pl_page.curves
        if o.get("fill")
    ]
    rects = [Box(o["x0"], o["x1"], o["top"], o["bottom"]) for o in pl_page.rects if o.get("fill")]
    try:
        figures, tag_error = figures_from_tree(pl_page.structure_tree), False
    except Exception:  # noqa: BLE001 - damaged tags on one page must not stop the book
        figures, tag_error = [], True
    return Page(
        number,
        float(pl_page.width),
        float(pl_page.height),
        chars=chars,
        shapes=shapes,
        rects=rects,
        figures=figures,
        tag_error=tag_error,
    )


def read_pages(path: Path) -> Iterator[Page]:
    """Every page of the PDF as records. Encrypted PDFs with an empty password open as usual."""
    with pdfplumber.open(path) as pdf:
        for i, pl_page in enumerate(pdf.pages, 1):
            yield _page(pl_page, i)
            pl_page.close()
