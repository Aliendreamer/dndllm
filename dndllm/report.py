"""Report lines shared by every system's document build."""

from __future__ import annotations

from collections import Counter

from dndllm.documents import QUIZ, TRAIN, VAL
from dndllm.text import ESTIMATE_RULE, fmt_tokens


def summary_lines(command: str, docs: list[dict], out_dir: str) -> list[str]:
    """The opening lines: what was built, where, how much, and the hold-out sets."""
    total = sum(d["est_tokens"] for d in docs)
    sets = Counter(d["holdout"] for d in docs)
    return [
        f"dndllm {command} build → {out_dir} (token counts are estimates: {ESTIMATE_RULE})",
        f"  documents {len(docs):,}, {fmt_tokens(total)} tokens: train {sets[TRAIN]:,}, "
        f"quiz {sets[QUIZ]:,} (trained on, no Q&A), val {sets[VAL]:,} (held out)",
    ]


def missing_lines(missing: list[str], what: str, where: str) -> list[str]:
    """One line when documents assigned to a set before are gone; none otherwise."""
    if not missing:
        return []
    return [
        f"  missing: {len(missing):,} {what} in holdout.json are no longer "
        f"in the {where} (their assignments are kept)"
    ]
