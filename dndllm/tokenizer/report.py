"""Compare domain weights (design D6): one in-memory tokenizer per weight, measured on validation.

Measures tokens per word (words = whitespace-separated pieces) and characters per token on every
validation set, and shows how each configured test term splits. Nothing is saved, so the
configured tokenizer is never touched.
"""

from __future__ import annotations

from dataclasses import replace

from tokenizers import Tokenizer

from dndllm.documents import VAL
from dndllm.tokenizer.config import TokenizerConfig
from dndllm.tokenizer.inputs import input_files, read_texts
from dndllm.tokenizer.train import train_in_memory

BATCH_CHARS = 8_000_000  # characters encoded per call, as in the token builder
METRICS = (("tokens/word", "tokens_per_word"), ("chars/token", "chars_per_token"))


def _validation_texts(cfg: TokenizerConfig) -> dict[str, list[str]]:
    texts = {}
    for source in cfg.sources:
        val = [t for f in input_files(cfg, source) if f.split == VAL for t in read_texts(f.path)]
        if val:
            texts[source] = val
    return texts


def _tokens(tok: Tokenizer, texts: list[str]) -> int:
    total, batch, chars = 0, [], 0
    for text in texts:
        batch.append(text)
        chars += len(text)
        if chars >= BATCH_CHARS:
            total += sum(map(len, tok.encode_batch(batch)))
            batch, chars = [], 0
    return total + sum(map(len, tok.encode_batch(batch)))


def compare_weights(
    cfg: TokenizerConfig, weights: tuple[float, ...] | None = None, sample_chars: int | None = None
) -> dict:
    if sample_chars is not None:
        cfg = replace(cfg, sample_chars=sample_chars)
    weights = cfg.report_weights if weights is None else weights
    val = _validation_texts(cfg)
    # Words and characters do not depend on the tokenizer: count them once.
    sizes = {s: (sum(len(t.split()) for t in ts), sum(map(len, ts))) for s, ts in val.items()}
    rows, terms = [], []
    for weight in weights:
        tok, _ = train_in_memory(cfg, weight)
        for source, texts in val.items():
            tokens = _tokens(tok, texts)
            words, chars = sizes[source]
            rows.append(
                {
                    "weight": weight,
                    "source": source,
                    "tokens": tokens,
                    "tokens_per_word": round(tokens / max(words, 1), 4),
                    "chars_per_token": round(chars / max(tokens, 1), 4),
                }
            )
        for term in cfg.report_terms:
            # As it appears mid-sentence (after a space), the usual case in running text.
            pieces = [tok.decode([i]) for i in tok.encode(f" {term}").ids]
            terms.append({"weight": weight, "term": term, "pieces": pieces})
    return {"sample_chars": cfg.sample_chars, "validation": rows, "terms": terms}


def format_report(report: dict) -> str:
    weights = sorted({r["weight"] for r in report["validation"]})
    sources = list(dict.fromkeys(r["source"] for r in report["validation"]))
    per = {(r["weight"], r["source"]): r for r in report["validation"]}
    head = "".join(f"{f'w={w:g}':>12}" for w in weights)
    lines = [f"Sample: {report['sample_chars']:,} characters per tokenizer"]
    for title, key in METRICS:
        lines += ["", f"{title:<14}{head}"]
        for s in sources:
            lines.append(f"{s:<14}" + "".join(f"{per[(w, s)][key]:>12.3f}" for w in weights))
    lines += ["", "Term splits, as found mid-sentence (pieces separated by |):"]
    by_term: dict[str, list[dict]] = {}
    for r in report["terms"]:
        by_term.setdefault(r["term"], []).append(r)
    for term, rows in by_term.items():
        lines.append(f"  {term}")
        for r in rows:
            lines.append(f"    w={r['weight']:<6g} {len(r['pieces'])}: {'|'.join(r['pieces'])}")
    return "\n".join(lines)
