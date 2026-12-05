"""Rejoin a PDF's line wraps into paragraphs, keeping layout lines (stat blocks, fields, lists).

General rules only, shared by every system. Each system passes its own layout-line pattern:
lines matching it, or the general layout lines here, are never joined to their neighbors.
"""

from __future__ import annotations

import re

from dndllm.text import clean_text

MIN_WRAPPED_LINE = 30  # wrapped column lines are 40–60 characters; stat and table lines are short

# Layout lines in every system: list items and "Label: value" fields.
_GENERAL_LAYOUT = re.compile(
    r"""^(?:
        [•●▪◦\-–][ ]
      | [A-Z][\w']*(?:\ [A-Za-z][\w']*){0,3}:\        # a field: "Casting Time: ", "Prerequisite: "
    )""",
    re.X,
)
_BULLET = re.compile(r"[•●▪◦\-–] ")
_ENDS_CLOSED = re.compile(r"""[.!?:;"”’)\]]$""")
_SPLIT_WORD = re.compile(r"(\S*[A-Za-z0-9])-$")  # "dam-", "20-"


class _Joiner:
    def __init__(self, layout: re.Pattern[str] | None) -> None:
        self.layout = layout

    def protected(self, line: str) -> bool:
        return bool(_GENERAL_LAYOUT.match(line) or (self.layout and self.layout.match(line)))

    def continues(self, prev: str, line: str) -> bool:
        """True when the physical line `prev` was wrapped by the page layout into `line`."""
        if not prev or not line or self.protected(line):
            return False
        # `line` is not layout; these signals hold even when `prev` is a stat line:
        # visibly unfinished, as in "M (a bell and a piece of" or "Perception +2,"
        if prev.count("(") > prev.count(")") or prev.endswith(","):
            return True
        # a sentence carried on: new fields and stat lines start with a capital, a wrap does not
        if line[0].islower() and not _ENDS_CLOSED.search(prev):
            return True
        # a list item carried on: "• one creature" + "(DM's choice) that is …"
        if line[0] == "(" and _BULLET.match(prev) and not _ENDS_CLOSED.search(prev):
            return True
        # below here a protected line never continues
        if self.protected(prev):
            return False
        if _SPLIT_WORD.search(prev):
            return True
        return len(prev) >= MIN_WRAPPED_LINE and not _ENDS_CLOSED.search(prev)


def _glue(current: str, line: str) -> str:
    """Append a continuation line, rejoining a word split with a hyphen ("dam-" + "age")."""
    if split := _SPLIT_WORD.search(current):
        word = split.group(1)
        # keep the hyphen of a real compound: "Half-Elf", "20-foot-radius"
        keep = line[0].isupper() or "-" in word or any(c.isdigit() for c in word)
        return (current if keep else current[:-1]) + line
    return f"{current} {line}"


def join_lines(text: str, layout: re.Pattern[str] | None = None, *, title: bool = False) -> str:
    """Rejoin wrapped prose and split words. `layout` matches the system's own layout lines;
    with `title`, the first line is a title and is never joined."""
    joiner = _Joiner(layout)
    lines = [line.rstrip() for line in clean_text(text).split("\n")]
    out = lines[:1] if title else []
    prev = None  # the previous physical line; None at the start and after the title
    for line in lines[len(out) :]:
        if prev is not None and joiner.continues(prev, line):
            out[-1] = _glue(out[-1], line)
        else:
            out.append(line)
        prev = line
    return clean_text("\n".join(out))
