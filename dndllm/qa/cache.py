"""The model's raw replies, kept as soon as they arrive (spec: Resumable generation; design D6).

One JSON line per document reply, appended and flushed to disk at once, so a stopped run loses
at most the reply in flight. The check runs on the stored reply at every build: tuning the check
never needs the GPU again. A line damaged by a crash is skipped on load.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


def reply_key(prompt_version: int | str, model: str, options: object, count: int, text: str) -> str:
    """What decides a reply: the prompt, the model and its request options, the pairs asked for
    and the document."""
    raw = json.dumps([prompt_version, model, options, count, text], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


class ReplyCache:
    def __init__(self, path: Path):
        self.path = path
        self._entries: dict[str, dict] = {}
        self._newline_first = False  # the file ends in a cut-off line
        if not path.exists():
            return
        with path.open(encoding="utf-8") as f:
            for line in f:
                self._newline_first = not line.endswith("\n")
                try:
                    entry = json.loads(line)
                    self._entries[entry["key"]] = entry
                except (ValueError, KeyError, TypeError):
                    continue  # damaged by a stopped run: that document is asked again

    def get(self, key: str) -> dict | None:
        return self._entries.get(key)

    def put(self, key: str, entry: dict) -> None:
        entry = {"key": key, **entry}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        with self.path.open("a", encoding="utf-8") as f:
            f.write(("\n" if self._newline_first else "") + line)
            f.flush()
            os.fsync(f.fileno())
        self._newline_first = False
        self._entries[key] = entry
