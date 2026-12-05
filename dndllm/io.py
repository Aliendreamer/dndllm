"""Small file helpers shared by the data builders."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path


def write_atomic(path: Path, write: Callable[[Path], object]) -> None:
    """Write via `<name>.tmp` then rename, so a crash never leaves a half-written `path`."""
    tmp = path.with_name(path.name + ".tmp")
    write(tmp)
    os.replace(tmp, path)


def write_json(path: Path, obj: object) -> None:
    write_atomic(path, lambda p: p.write_text(json.dumps(obj, indent=1) + "\n"))
