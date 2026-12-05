"""Page text → clean document body: rejoin the PDF's line wraps, keep stat-block layout.

General rules only (design D2), no per-entity edits. About 70% of entities already have one
paragraph per line; their lines end in punctuation, so they pass through unchanged. The joining
rules are shared (`dndllm.lines`); this module adds D&D's own layout lines.
"""

from __future__ import annotations

import re

from dndllm.lines import join_lines

# D&D layout lines, never joined to their neighbors (bullets and "Label: " fields are general).
DND_LAYOUT = re.compile(
    r"""^(?:
        AC\ \d | HP\ \d | Speed\ \d | MOD\ SAVE | (?:Str|Dex|Con|Int|Wis|Cha)\ \d
      | Skills\  | Senses\  | Languages\  | CR\ \d | Saving\ Throws[ ]
      | Damage\ (?:Resistances|Immunities|Vulnerabilities)\  | Condition\ Immunities[ ]
      | Level\ \d+\b | \d+(?:st|nd|rd|th)-level\  | \w+\ cantrip\b
      | (?:Traits|Actions|Bonus\ Actions|Reactions|Legendary\ Actions)$
      | \d+(?:st|nd|rd|th)?\ \+\d                     # a level-table row: "3rd +2 …"
    )""",
    re.X,
)


def clean_page(text: str) -> str:
    """Rejoin wrapped prose and split words; the first line (the title) is never joined."""
    return join_lines(text, DND_LAYOUT, title=True)
