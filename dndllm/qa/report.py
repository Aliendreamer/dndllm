"""The Q&A build report (spec: Build report)."""

from __future__ import annotations

from collections import Counter

from dndllm.documents import QUIZ
from dndllm.qa.build import QUIZ_PARTIAL_FILE, QAResult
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


def _pair_counts(pairs: list[dict]) -> list[str]:
    return [
        f"  by system: {_counts(Counter(system_label(p) for p in pairs))}",
        f"  by book kind: {_counts(Counter(p['book_kind'] for p in pairs))}",
        f"  by origin: {_counts(Counter(p['origin'] for p in pairs))}",
        f"  by style: {_counts(Counter(p['style'] for p in pairs))}",
    ]


def format_partial(result: QAResult, path: str) -> str:
    """The partial pairs report (spec: Partial pairs without the model)."""
    stats = result.stats
    train = [p for p in result.pairs if p["set"] != QUIZ]
    quiz = len(result.pairs) - len(train)
    scored = sum(bool(p["expected"]) for p in result.pairs if p["set"] == QUIZ)
    return "\n".join(
        [
            f"dndllm qa partial → {path} (training pairs only; not the full build)",
            f"  pairs {len(train):,}",
            *_pair_counts(train),
            f"  quiz pairs {quiz:,} (template pairs of quiz documents, test only; "
            f"{scored:,} with expected facts) → {QUIZ_PARTIAL_FILE}",
            f"  dropped: {format_drops(stats)}",
            f"  training documents: with a stored reply {stats['documents from storage']:,}, "
            f"without a reply {stats['documents without a reply']:,} (template pairs only), "
            f"without an entity {stats['documents without an entity']:,}",
        ]
    )


def format_build(result: QAResult, out_dir: str) -> str:
    pairs, stats, speed = result.pairs, result.stats, result.speed
    quiz = sum(p["set"] == QUIZ for p in pairs)
    lines = [
        f"dndllm qa build → {out_dir}",
        f"  pairs {len(pairs):,}: train {len(pairs) - quiz:,}, quiz {quiz:,} (test only)",
        *_pair_counts(pairs),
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
