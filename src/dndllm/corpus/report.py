"""Human and JSON views of the corpus status."""

from __future__ import annotations

import json
from dataclasses import asdict

from dndllm.corpus.build import ESTIMATE_RULE, SourceStatus


def _fmt(tokens: int) -> str:
    for unit, size in (("B", 1e9), ("M", 1e6), ("k", 1e3)):
        if tokens >= size:
            return f"{tokens / size:.2f}{unit}"
    return str(tokens)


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
            f"  {s.name:<12} {s.train_docs:>11,} {_fmt(s.train_tokens):>10} {_fmt(s.target):>9}"
            f" {done:>4}% {s.val_docs:>9,} {_fmt(s.val_tokens):>8}  {drops}"
        )
        if s.exhausted:
            lines.append(f"  {'':<12} source ran out of documents before its target")
        if s.val_short:
            lines.append(
                f"  {'':<12} WARNING: validation slice only {_fmt(s.val_tokens)} of "
                f"{_fmt(s.val_target)}: the source is too small; lower val_tokens"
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
        f"  {source:<12} {shard['name']:<20} {shard['docs']:>8,} docs {_fmt(shard['tokens']):>8}"
        f"  (train {_fmt(status.train_tokens)} / {_fmt(status.target)})"
    )
