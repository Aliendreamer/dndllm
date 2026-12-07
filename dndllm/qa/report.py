"""The Q&A build report (spec: Build report)."""

from __future__ import annotations

from collections import Counter

from dndllm.documents import QUIZ
from dndllm.qa.build import QAResult
from dndllm.qa.check import DROP_REASONS


def system_label(pair: dict) -> str:
    edition = pair["edition"]
    if not edition:
        return pair["system"]
    return f"{pair['system']} ({'both editions' if edition == 'both' else edition})"


def _counts(counter: Counter) -> str:
    """Largest first, then by name: stable for equal counts."""
    items = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
    return ", ".join(f"{key} {n:,}" for key, n in items) or "none"


def format_drops(stats: Counter) -> str:
    return ", ".join(f"{r} {stats[r]:,}" for r in DROP_REASONS if stats[r]) or "none"


def format_build(result: QAResult, out_dir: str) -> str:
    pairs, stats, speed = result.pairs, result.stats, result.speed
    quiz = sum(p["set"] == QUIZ for p in pairs)
    lines = [
        f"dndllm qa build → {out_dir}",
        f"  pairs {len(pairs):,}: train {len(pairs) - quiz:,}, quiz {quiz:,} (test only)",
        f"  by system: {_counts(Counter(system_label(p) for p in pairs))}",
        f"  by book kind: {_counts(Counter(p['book_kind'] for p in pairs))}",
        f"  by origin: {_counts(Counter(p['origin'] for p in pairs))}",
        f"  by style: {_counts(Counter(p['style'] for p in pairs))}",
        "  template pairs by field: "
        + _counts(Counter(f"{p['doc_type']}.{p['field']}" for p in pairs if p["field"])),
        f"  dropped: {format_drops(stats)}",
        f"  documents: asked {stats['documents asked']:,}, "
        f"from storage {stats['documents from storage']:,}, "
        f"without an entity {stats['documents without an entity']:,}",
    ]
    if speed.documents:
        lines.append(
            f"  speed: {speed.tokens_per_second:,.0f} output tokens/s, "
            f"{speed.seconds / speed.documents:.1f} s per document, "
            f"{speed.seconds / 3600:.1f} h in this run"
        )
    else:
        lines.append("  speed: no documents sent to the model in this run")
    lines.append("  by book:")
    books = Counter(f"{p['book_title']} [{system_label(p)}]:" for p in pairs)
    lines += [
        f"    {book} {n:,}" for book, n in sorted(books.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    return "\n".join(lines)
