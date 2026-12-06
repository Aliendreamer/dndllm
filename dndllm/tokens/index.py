"""The token-file index: one `index.json` per source folder (design D8).

Owns the on-disk format so both the tokenizer (retrain guard) and the token builder read it the
same way. Imports nothing from the rest of dndllm, so either side can depend on it.
"""

from __future__ import annotations

import json
from pathlib import Path

INDEX = "index.json"
MAX_VOCAB = 2**16  # token files are uint16
FINGERPRINT = "tokenizer_fingerprint"


def read_index(folder: Path) -> dict | None:
    path = folder / INDEX
    return json.loads(path.read_text()) if path.is_file() else None


def fingerprints_in_use(tokens_dir: Path) -> dict[str, str]:
    """{source: tokenizer fingerprint} for every token index under `tokens_dir`."""
    return {
        path.parent.name: read_index(path.parent)[FINGERPRINT]
        for path in sorted(tokens_dir.glob(f"*/{INDEX}"))
    }
