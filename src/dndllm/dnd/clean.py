"""Page text → clean document body: rejoin the PDF's line wraps, keep stat-block layout.

General rules only (design D2), no per-entity edits. About 70% of entities already have one
paragraph per line; their lines end in punctuation, so they pass through unchanged.
"""

from __future__ import annotations

import re

from dndllm.text import clean_text

MIN_WRAPPED_LINE = 30  # wrapped column lines are 40–60 characters; stat and table lines are short

# Lines that are layout, not wrapped prose: never joined to their neighbors.
_PROTECTED = re.compile(
    r"""^(?:
        AC\ \d | HP\ \d | Speed\ \d | MOD\ SAVE | (?:Str|Dex|Con|Int|Wis|Cha)\ \d
      | Skills\  | Senses\  | Languages\  | CR\ \d | Saving\ Throws\
      | Damage\ (?:Resistances|Immunities|Vulnerabilities)\  | Condition\ Immunities\
      | Level\ \d+\b | \d+(?:st|nd|rd|th)-level\  | \w+\ cantrip\b
      | (?:Traits|Actions|Bonus\ Actions|Reactions|Legendary\ Actions)$
      | [•●▪◦\-–]\
      | \d+(?:st|nd|rd|th)?\ \+\d                     # a level-table row: "3rd +2 …"
      | [A-Z][\w']*(?:\ [A-Za-z][\w']*){0,3}:\        # a field: "Casting Time: ", "Feat: "
    )""",
    re.X,
)
_ENDS_CLOSED = re.compile(r"""[.!?:;"”’)\]]$""")
_SPLIT_WORD = re.compile(r"(\S*[A-Za-z0-9])-$")  # "dam-", "20-"


def _protected(line: str) -> bool:
    return bool(_PROTECTED.match(line))


def _continues(prev: str, line: str) -> bool:
    """True when the physical line `prev` was wrapped by the page layout into `line`."""
    if not prev or not line or _protected(line):
        return False
    # `line` is not layout; these signals hold even when `prev` is a stat line:
    # visibly unfinished, as in "M (a bell and a piece of" or "Perception +2,"
    if prev.count("(") > prev.count(")") or prev.endswith(","):
        return True
    # a sentence carried on: new fields and stat lines start with a capital, a wrap does not
    if line[0].islower() and not _ENDS_CLOSED.search(prev):
        return True
    # below here a protected line never continues
    if _protected(prev):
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


def clean_page(text: str) -> str:
    """Rejoin wrapped prose and split words; the first line (the title) is never joined."""
    lines = [line.rstrip() for line in clean_text(text).split("\n")]
    out = [lines[0]]
    prev = None  # the previous physical line; None after the title
    for line in lines[1:]:
        if prev is not None and _continues(prev, line):
            out[-1] = _glue(out[-1], line)
        else:
            out.append(line)
        prev = line
    return clean_text("\n".join(out))
