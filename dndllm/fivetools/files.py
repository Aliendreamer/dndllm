"""Reading the 5etools JSON files, shared by the section and entry builds."""

from __future__ import annotations

import json
from pathlib import Path

from dndllm.documents import BuildError

SECTION = "Section"  # the document type of a book section
FIELDS = "fields.jsonl"  # entry document id -> its 5etools fields, for the Q&A templates (D5)
EDITION_2024_FROM = "2024-09-17"  # the 2024 Player's Handbook release (design D7)
UNLOCK = "if this checkout is encrypted, unlock it with `git-crypt unlock <key file>`"


def source_edition(published: str) -> str:
    return "2024" if published >= EDITION_2024_FROM else "2014"


def read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise BuildError(f"{path} not found") from exc
    except (UnicodeDecodeError, ValueError) as exc:
        raise BuildError(f"{path} is not readable JSON; {UNLOCK}") from exc
