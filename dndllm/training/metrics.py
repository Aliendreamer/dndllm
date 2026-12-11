"""The run log: `<run>/metrics.jsonl`, one JSON object per line (design D3)."""

from __future__ import annotations

import json
import time
from pathlib import Path

from dndllm.io import write_atomic


def _rows(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text().splitlines() if path.is_file() else []:
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            break  # cut off by a crash
    return rows


class MetricLog:
    def __init__(self, path: Path, step: int | None) -> None:
        """Continue the log after `step`, dropping lines from steps that were lost; start it
        over when there is no step to continue from."""
        kept = [] if step is None else [row for row in _rows(path) if row["step"] <= step]
        text = "".join(json.dumps(row) + "\n" for row in kept)
        write_atomic(path, lambda tmp: tmp.write_text(text))
        self._file = path.open("a")

    def write(self, kind: str, step: int, **values: object) -> None:
        row = {"kind": kind, "step": step, **values, "time": round(time.time(), 1)}
        self._file.write(json.dumps(row) + "\n")
        self._file.flush()

    def close(self) -> None:
        self._file.close()
