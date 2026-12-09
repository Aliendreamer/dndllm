"""The build report: per book and in total, with the learned icon catalog (spec: Build report)."""

from __future__ import annotations

import statistics
from collections import Counter

from dndllm.cosmere.build import BuildResult
from dndllm.documents import QUIZ, TRAIN, VAL
from dndllm.report import missing_lines, summary_lines
from dndllm.text import fmt_tokens

# counts shown per book, in this order (missing counts are 0)
_COUNTS = (
    "sections cut for size",
    "skipped sections",
    "lines before the first heading",
    "decorative lines",
    "icons labelled",
    "icons by shape",
    "unknown icons",
    "stat labels",
    "other labels",
    "furniture lines",
    "drop caps",
    "duplicates",
    "pages with tag errors",
)


def section_sizes(docs: list[dict]) -> tuple[int, int, int]:
    """Shortest, median and longest document in estimated tokens."""
    sizes = sorted(d["est_tokens"] for d in docs)
    return (sizes[0], int(statistics.median(sizes)), sizes[-1]) if sizes else (0, 0, 0)


def _counts(stats: Counter) -> str:
    return ", ".join(f"{name} {stats[name]:,}" for name in _COUNTS if stats[name]) or (
        "no extraction counts"
    )


def _book_lines(title: str, docs: list[dict], stats: Counter) -> list[str]:
    tokens = sum(d["est_tokens"] for d in docs)
    low, mid, high = section_sizes(docs)
    lines = [
        f"    {title:<34} {stats['pages']:>4} pages {len(docs):>5,} docs {fmt_tokens(tokens):>8}"
        f" | sections shortest {low}, median {mid}, longest {high}"
        f" | train {stats[TRAIN]:,}, quiz {stats[QUIZ]:,}, val {stats[VAL]:,}"
    ]
    lines.append(f"      {_counts(stats)}")
    return lines


def format_build(result: BuildResult, out_dir: str) -> str:
    docs = result.docs
    low, mid, high = section_sizes(docs)
    lines = summary_lines("cosmere", docs, out_dir)
    lines += [
        f"  sections: shortest {low}, median {mid}, longest {high} tokens",
        "  by book:",
    ]
    titles = {d["book"]: d["book_title"] for d in docs}
    for key, stats in result.books.items():
        book_docs = [d for d in docs if d["book"] == key]
        lines += _book_lines(titles.get(key, key), book_docs, stats)
    totals: Counter = Counter()
    for stats in result.books.values():
        totals.update(stats)
    lines.append(f"  total: {_counts(totals)}")
    catalog = ", ".join(
        f"{pts}/{ratio} → {token}" for (pts, ratio), token in result.catalog.items()
    )
    lines.append(f"  learned icon catalog: {catalog or 'none'}")
    lines += missing_lines(result.missing, "sections", "books")
    return "\n".join(lines)
