"""Human and JSON views of the corpus status."""

from __future__ import annotations

import json
from dataclasses import asdict

from dndllm.corpus.build import SourceStatus
from dndllm.text import ESTIMATE_RULE, fmt_tokens


def format_status(statuses: dict[str, SourceStatus]) -> str:
    lines = [
        f"dndllm corpus status (token counts are estimates: {ESTIMATE_RULE})",
        f"  {'source':<12} {'train docs':>11} {'train tok':>10} {'target':>9} {'done':>5}"
        f" {'val docs':>9} {'val tok':>8}  dropped",
    ]
    for s in statuses.values():
        done = min(100, int(100 * s.train_tokens / s.target)) if s.target else 100
        drops = ", ".join(f"{k} {v:,}" for k, v in sorted(s.drops.items())) or "-"
        lines.append(
            f"  {s.name:<12} {s.train_docs:>11,} {fmt_tokens(s.train_tokens):>10}"
            f" {fmt_tokens(s.target):>9} {done:>4}% {s.val_docs:>9,}"
            f" {fmt_tokens(s.val_tokens):>8}  {drops}"
        )
        if s.exhausted:
            lines.append(f"  {'':<12} source ran out of documents before its target")
        if s.val_short:
            lines.append(
                f"  {'':<12} WARNING: validation slice only {fmt_tokens(s.val_tokens)} of "
                f"{fmt_tokens(s.val_target)}: the source is too small; lower val_tokens"
            )
    pending = [s.name for s in statuses.values() if s.pending]
    lines.append(f"  pending: {', '.join(pending) if pending else 'none'}")
    return "\n".join(lines)


def status_json(statuses: dict[str, SourceStatus]) -> str:
    return json.dumps(
        {
            "estimate_rule": ESTIMATE_RULE,
            "pending": any(s.pending for s in statuses.values()),
            "sources": {
                n: asdict(s) | {"pending": s.pending, "val_short": s.val_short}
                for n, s in statuses.items()
            },
        },
        indent=2,
    )


def format_shard(source: str, shard: dict, status: SourceStatus) -> str:
    return (
        f"  {source:<12} {shard['name']:<20} {shard['docs']:>8,} docs"
        f" {fmt_tokens(shard['tokens']):>8}"
        f"  (train {fmt_tokens(status.train_tokens)} / {fmt_tokens(status.target)})"
    )
