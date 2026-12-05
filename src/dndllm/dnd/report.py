"""The build report: counts and estimated tokens by book, edition, setting and type."""

from __future__ import annotations

from collections import Counter, defaultdict

from dndllm.dnd.build import BuildResult
from dndllm.dnd.holdout import QUIZ, TRAIN, VAL
from dndllm.text import ESTIMATE_RULE, fmt_tokens


def _table(title: str, docs: list[dict], key) -> list[str]:
    groups: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for d in docs:
        group = groups[key(d)]
        group[0] += 1
        group[1] += d["est_tokens"]
    lines = [f"  by {title}:"]
    for name, (count, tokens) in groups.items():
        lines.append(f"    {name:<56} {count:>7,} docs {fmt_tokens(tokens):>8}")
    return lines


def format_build(result: BuildResult, out_dir: str) -> str:
    docs = result.docs
    total = sum(d["est_tokens"] for d in docs)
    sets = Counter(d["holdout"] for d in docs)
    lines = [
        f"dndllm dnd build → {out_dir} (token counts are estimates: {ESTIMATE_RULE})",
        f"  documents {len(docs):,}, {fmt_tokens(total)} tokens: train {sets[TRAIN]:,}, "
        f"quiz {sets[QUIZ]:,} (trained on, no Q&A), val {sets[VAL]:,} (held out)",
    ]
    lines += _table("book", docs, lambda d: f"{d['book_title']} ({d['source_edition']})")
    lines += _table(
        "edition (core books only; supplements and settings: both)", docs, lambda d: d["edition"]
    )
    lines += _table("setting", docs, lambda d: d["setting"])
    lines += _table("type", docs, lambda d: d["type"])
    drops = ", ".join(f"{k} {v:,}" for k, v in sorted(result.report.drops.items())) or "none"
    lines.append(f"  dropped: {drops}")
    for file, reason in result.report.skipped.items():
        lines.append(f"  skipped: {file} ({reason})")
    if result.missing:
        lines.append(
            f"  missing: {len(result.missing):,} entities in holdout.json are no longer "
            "in the books (their assignments are kept)"
        )
    return "\n".join(lines)
