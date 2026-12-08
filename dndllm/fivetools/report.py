"""The build report (spec: Build report): totals, breakdowns, drops, warnings and skips."""

from __future__ import annotations

from collections import Counter, defaultdict

from dndllm.documents import QUIZ, TRAIN, VAL
from dndllm.fivetools.build import BuildResult
from dndllm.fivetools.entries import ENTRY_COUNTS
from dndllm.text import ESTIMATE_RULE, fmt_tokens

_DROPS = ("empty", "duplicates", "cut for size", "untitled chapters")


def _breakdown(docs: list[dict], key: str) -> list[str]:
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for d in docs:
        totals[d[key]][0] += 1
        totals[d[key]][1] += d["est_tokens"]
    rows = sorted(totals.items(), key=lambda kv: -kv[1][1])
    return [f"    {name:<28} {n:>6,} docs {fmt_tokens(t):>8}" for name, (n, t) in rows]


def format_build(result: BuildResult, out_dir: str) -> str:
    docs = result.docs
    total = sum(d["est_tokens"] for d in docs)
    sets = Counter(d["holdout"] for d in docs)
    lines = [
        f"dndllm 5etools build → {out_dir} (token counts are estimates: {ESTIMATE_RULE})",
        f"  documents {len(docs):,}, {fmt_tokens(total)} tokens: train {sets[TRAIN]:,}, "
        f"quiz {sets[QUIZ]:,} (trained on, no Q&A), val {sets[VAL]:,} (held out)",
    ]
    for title, key in (
        ("book kind", "book_kind"),
        ("setting", "setting"),
        ("source edition", "source_edition"),
    ):
        lines.append(f"  by {title}:")
        lines += _breakdown(docs, key)
    lines.append("  by source:")
    by_source: dict[str, list[dict]] = defaultdict(list)
    for d in docs:
        by_source[d["book"]].append(d)
    for source_id, stats in result.sources.items():
        source_docs = by_source[source_id]
        title = source_docs[0]["book_title"] if source_docs else source_id
        kind = source_docs[0]["book_kind"] if source_docs else ""
        tokens = sum(d["est_tokens"] for d in source_docs)
        drops = ", ".join(f"{name} {stats[name]:,}" for name in _DROPS if stats[name])
        lines.append(
            f"    {source_id:<12} {title[:40]:<40} {kind:<10} {len(source_docs):>5,} docs "
            f"{fmt_tokens(tokens):>8} | train {stats[TRAIN]:,}, quiz {stats[QUIZ]:,}, "
            f"val {stats[VAL]:,}" + (f" | {drops}" if drops else "")
        )
    totals: Counter = Counter()
    for stats in result.sources.values():
        totals.update(stats)
    lines.append(
        "  dropped: " + (", ".join(f"{n} {totals[n]:,}" for n in _DROPS if totals[n]) or "none")
    )
    lines.append(f"  entries ({', '.join(result.entries)}):")
    for kind, counted in result.entries.items():
        shown = ", ".join(f"{name} {counted[name]:,}" for name in ENTRY_COUNTS if counted[name])
        lines.append(f"    {kind:<8} {shown or 'none'}")
    warned = ", ".join(f"{w} {n:,}" for w, n in result.warnings.most_common())
    lines.append(f"  warnings (documents): {warned or 'none'}")
    lines.append(f"  skipped sources ({len(result.skipped)}):")
    lines += [f"    {sid:<12} {name[:40]:<40} {reason}" for sid, name, reason in result.skipped]
    if result.missing:
        lines.append(
            f"  missing: {len(result.missing):,} sections in holdout.json are no longer "
            "in the sources (their assignments are kept)"
        )
    return "\n".join(lines)
