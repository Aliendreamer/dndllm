"""A 5etools book or adventure → one section per titled entry, three levels deep (design D3).

Level 1 is a chapter (a top-level item of the file's `data`), levels 2 and 3 its named `section`
or `entries` children; each starts a section. Deeper titled entries stay inside as heading lines,
unless the section is over `max_tokens`: then it is cut again at its titled entries. Text before
or between titled children is a section of its own under the parent's path.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from dndllm.fivetools.blocks import Refs
from dndllm.fivetools.render import Renderer, render_tags
from dndllm.text import clean_text, est_tokens

CUT_LEVEL = 3  # chapters, sections and subsections always start a document
UNTITLED = "Untitled"


@dataclass
class Section:
    path: tuple[str, ...]
    body: str
    page: int | None
    warnings: set[str] = field(default_factory=set)


def _starts_section(entry: object) -> bool:
    return (
        isinstance(entry, dict)
        and entry.get("type", "entries") in ("entries", "section")
        and bool(entry.get("name"))
    )


def _page(entry: dict, inherited: int | None) -> int | None:
    try:
        return int(entry["page"])
    except (KeyError, TypeError, ValueError):
        return inherited


def _name(entry: dict) -> str:
    return render_tags(str(entry["name"]), set()).strip() or UNTITLED


class _Splitter:
    def __init__(self, max_tokens: int, refs: Refs | None) -> None:
        self.max_tokens = max_tokens
        self.refs = refs
        self.sections: list[Section] = []
        self.stats: Counter = Counter()

    def _render(self, entries: list) -> tuple[str, set[str]]:
        renderer = Renderer(self.refs)
        return "\n".join(renderer.lines(entries)), renderer.warnings

    def _add(self, path: tuple[str, ...], text: str, warnings: set[str], page: int | None) -> None:
        body = clean_text(text).strip()
        if not body:
            self.stats["empty"] += 1
            return
        self.sections.append(Section(path, body, page, warnings))

    def flush(self, path: tuple[str, ...], entries: list, page: int | None) -> None:
        if entries:
            self._add(path, *self._render(entries), page)

    def emit(self, path: tuple[str, ...], entry: dict, level: int, page: int | None) -> None:
        page = _page(entry, page)
        children = entry.get("entries", [])
        if not isinstance(children, list):
            children = [children]
        if not any(_starts_section(c) for c in children):
            self.flush(path, children, page)
            return
        if level >= CUT_LEVEL:  # rendered once: kept whole if it fits, else cut at its titles
            text, warnings = self._render(children)
            if est_tokens(text) <= self.max_tokens:
                self._add(path, text, warnings, page)
                return
            self.stats["cut for size"] += 1
        pending: list = []
        for child in children:
            if _starts_section(child):
                self.flush(path, pending, page)
                pending = []
                self.emit((*path, _name(child)), child, level + 1, page)
            else:
                pending.append(child)
        self.flush(path, pending, page)


def split_sections(
    data: list, max_tokens: int, refs: Refs | None = None
) -> tuple[list[Section], Counter]:
    """Every section of one source's `data`, in reading order, and counts for the report.

    `refs` gives pointed-to recipes, crochet patterns and decks their full text (design D5a).
    """
    splitter = _Splitter(max_tokens, refs)
    for chapter in data:
        if _starts_section(chapter):
            splitter.emit((_name(chapter),), chapter, 1, None)
        else:
            splitter.stats["untitled chapters"] += 1
            splitter.flush((UNTITLED,), [chapter], None)
    return splitter.sections, splitter.stats
