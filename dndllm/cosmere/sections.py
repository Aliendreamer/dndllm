"""Stage 2 (design D1, D7): a book's lines → titled sections, each one document.

- A line's heading level comes from its font size (and font), per the config's heading rules.
- Headings at levels 1..cut_levels start a section; minor headings stay inside it as lines.
- A section over `max_tokens` is cut again at its minor headings.
- Sections titled like front or back matter (contents, index, …) are skipped with their children.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from dndllm.cosmere.config import CosmereConfig, HeadingRule
from dndllm.cosmere.extract import STAT_LINE, BookExtract, Line, Signature
from dndllm.lines import join_lines
from dndllm.text import est_tokens

MAX_HEADING = 80  # a heading is a short line
SOFT_HYPHEN = "­"  # these books store visible hyphens as soft hyphens
# Cosmere layout lines, never joined to their neighbors (bullets and "Label: " fields are general):
# lines starting with an icon token, and stat badge lines.
COSMERE_LAYOUT = re.compile(rf"^(?:\[|{STAT_LINE})", re.X)


@dataclass(frozen=True)
class SectionRules:
    headings: tuple[HeadingRule, ...]
    cut_levels: int
    max_tokens: int
    skip_titles: frozenset[str]
    logo_texts: frozenset[str]
    handwritten_fonts: tuple[str, ...]

    @classmethod
    def from_config(cls, cfg: CosmereConfig) -> SectionRules:
        return cls(
            headings=cfg.headings,
            cut_levels=cfg.cut_levels,
            max_tokens=cfg.max_tokens,
            skip_titles=frozenset(cfg.skip_titles),
            logo_texts=frozenset(t.lower() for t in cfg.logo_texts),
            handwritten_fonts=cfg.handwritten_fonts,
        )


def heading_level(line: Line, rules: SectionRules) -> int | None:
    """The line's heading level, or None for body text."""
    if not line.font or any(f in line.font for f in rules.handwritten_fonts):
        return None
    level = next(
        (r.level for r in rules.headings if line.size >= r.min_size and r.font in line.font), None
    )
    if level is None:
        return None
    text = line.plain()  # rendered only for lines set at a heading size
    return level if text and len(text) <= MAX_HEADING else None


def clean_body(lines: list[str]) -> str:
    """Rejoin wrapped prose and split words, keep layout lines; soft hyphens become hyphens."""
    return join_lines("\n".join(lines).replace(SOFT_HYPHEN, "-"), COSMERE_LAYOUT)


@dataclass
class Section:
    path: tuple[str, ...]
    page: int
    lines: list[Line] = field(default_factory=list)
    titles: dict[int, str] = field(default_factory=dict)  # minor-heading line index -> its title
    heads: list[Line] = field(default_factory=list)  # the heading lines that named the section
    warnings: set[str] = field(default_factory=set)

    def text(self, catalog: dict[Signature, str]) -> str:
        """Each run of body lines is cleaned on its own; minor headings keep their own lines."""
        out: list[str] = []
        run: list[str] = []
        for i, line in enumerate(self.lines):
            if i in self.titles:
                if run:
                    out.append(clean_body(run))
                    run = []
                out.append(self.titles[i])
            else:
                run.append(line.render(catalog))
        if run:
            out.append(clean_body(run))
        return "\n".join(t for t in out if t)


def _grouped(lines: list[Line], rules: SectionRules, catalog, stats: Counter):
    """(level or None, title or None, lines) with wrapped headings joined into one item."""
    items: list[list] = []
    for line in lines:
        level = heading_level(line, rules)
        if level is not None:
            plain = line.plain()
            if plain.replace(" ", "").isdigit() or plain.lower() in rules.logo_texts:
                stats["decorative lines"] += 1
                continue
            text = line.render(catalog)
            last = items[-1] if items else None
            if last and last[0] == level and last[1] is not None:
                last[1] = f"{last[1]} {text}"
                last[2].append(line)
                continue
            items.append([level, text, [line]])
        else:
            items.append([None, None, [line]])
    return items


def _cut_for_size(section: Section, rules: SectionRules, catalog, stats: Counter) -> list[Section]:
    if not section.titles or est_tokens(section.text(catalog)) <= rules.max_tokens:
        return [section]
    parts: list[Section] = []
    current = Section(section.path, section.page)
    for i, line in enumerate(section.lines):
        if i in section.titles:
            parts.append(current)
            current = Section((*section.path, section.titles[i]), line.page)
        else:
            current.lines.append(line)
    parts.append(current)
    parts = [p for p in parts if p.lines]
    for p in parts:
        p.warnings = {*section.warnings, "cut-for-size"}
    stats["sections cut for size"] += 1
    return parts


def _warnings(section: Section, catalog, tag_errors: set[int], stats: Counter) -> None:
    unknown = sum(line.unknown_icons(catalog) for line in [*section.heads, *section.lines])
    if unknown:
        section.warnings.add("unknown-icon")
        stats["unknown icons"] += unknown
    if any(line.box for line in section.lines):
        section.warnings.add("in-box")
    if {section.page, *(line.page for line in section.lines)} & tag_errors:
        section.warnings.add("tag-error")


def split_sections(
    book: BookExtract, rules: SectionRules, catalog: dict[Signature, str]
) -> tuple[list[Section], Counter]:
    stats: Counter = Counter()
    sections: list[Section] = []
    path: list[tuple[int, str]] = []
    current: Section | None = None
    skip_level: int | None = None
    for level, title, group in _grouped(book.lines, rules, catalog, stats):
        line = group[0]
        if level is not None and level <= rules.cut_levels:
            if skip_level is not None and level > skip_level:
                continue  # a child of a skipped section
            skip_level = None
            path = [p for p in path if p[0] < level] + [(level, title)]
            if title.lower() in rules.skip_titles:
                skip_level, current = level, None
                stats["skipped sections"] += 1
                continue
            current = Section(tuple(t for _, t in path), line.page, heads=group)
            sections.append(current)
        elif skip_level is not None:
            continue
        elif current is None:
            stats["lines before the first heading"] += 1
        elif level is not None:  # a minor heading: a line of the section
            current.titles[len(current.lines)] = title
            current.lines.append(line)
            current.heads += group[1:]  # the wrapped part of a minor heading
        else:
            current.lines.append(line)
    tag_errors = set(book.tag_error_pages)
    out: list[Section] = []
    for section in sections:
        if len(section.titles) == len(section.lines) or not section.text(catalog):
            continue  # a heading with no text of its own
        _warnings(section, catalog, tag_errors, stats)
        out += _cut_for_size(section, rules, catalog, stats)
    return out, stats
