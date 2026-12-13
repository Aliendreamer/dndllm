"""The build report: counts and estimated tokens by book, edition, setting and type."""

from __future__ import annotations

from collections import defaultdict

from dndllm.dnd.build import BuildResult
from dndllm.report import missing_lines, summary_lines
from dndllm.text import fmt_tokens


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
    lines = summary_lines("dnd", docs, out_dir)
    lines += _table("book", docs, lambda d: f"{d['book_title']} ({d['source_edition']})")
    lines += _table(
        "edition (core books only; supplements and settings: both)", docs, lambda d: d["edition"]
    )
    lines += _table("setting", docs, lambda d: d["setting"])
    lines += _table("type", docs, lambda d: d["type"])
    drops = ", ".join(f"{k} {v:,}" for k, v in sorted(result.report.drops.items())) or "none"
    lines.append(f"  dropped: {drops}")
    for label, counts in (
        ("facts blocks", result.report.facts),
        ("book tables", result.report.tables),
        ("not rendered", result.report.unrendered),
    ):
        if counts:
            lines.append(
                f"  {label}: " + ", ".join(f"{k} {v:,}" for k, v in sorted(counts.items()))
            )
    for file, reason in result.report.skipped.items():
        lines.append(f"  skipped: {file} ({reason})")
    lines += missing_lines(result.missing, "entities", "books")
    return "\n".join(lines)
