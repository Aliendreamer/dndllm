"""Text output for `dndllm tokens build|status`."""

from __future__ import annotations


def format_file(result: dict) -> str:
    if result["status"] == "done":
        return f"  {result['file']:<26} already done  {result['tokens']:>14,} tokens"
    rate = result["tokens"] / max(result.get("seconds", 0), 1e-9)
    return (
        f"  {result['file']:<26} {result['docs']:>9,} docs {result['tokens']:>14,} tokens "
        f"({result['seconds']:.0f}s, {rate / 1e6:.1f}M tok/s)"
    )


def format_status(status: dict) -> str:
    lines = [f"{'source':<13}{'split':<7}{'files':>6}{'docs':>13}{'tokens':>17}{'MB':>10}"]
    for r in status["rows"]:
        lines.append(
            f"{r['source']:<13}{r['split']:<7}{r['files']:>6}{r['docs']:>13,}{r['tokens']:>17,}"
            f"{r['bytes'] / 1e6:>10,.1f}"
        )
    total = sum(r["tokens"] for r in status["rows"])
    lines.append(f"total tokens: {total:,}")
    fps = sorted(set(status["fingerprints"].values()))
    if fps:
        lines.append(f"tokenizer: {', '.join(fp[:16] for fp in fps)}")
    pending = status["pending"]
    lines.append(f"pending: {pending} input file(s)" if pending else "pending: none")
    return "\n".join(lines)
