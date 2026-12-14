"""Pairs from documents: templates, then the model through the reply cache, then the check
(spec: Pair records, Hold-out sets are respected, Resumable generation; design D7).

Training-set documents give training pairs (`pairs.parquet`); quiz documents give test-only pairs
(`quiz.parquet`). Validation documents are never loaded. Both files are written atomically, and
only when every document has its reply.

The partial pairs (`pairs-partial.parquet`; spec: Partial pairs without the model) are the training
pairs available without the model: every training document's template pairs, plus the model pairs
of the documents whose reply is already stored.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from dndllm.documents import QUIZ
from dndllm.io import write_atomic
from dndllm.qa import tracing
from dndllm.qa.cache import ReplyCache, reply_key
from dndllm.qa.check import (
    DUPLICATE_QUESTION,
    Rejected,
    check_reply,
    drop_counts,
    normalise,
    parse_pairs,
)
from dndllm.qa.client import QAClient, request_options
from dndllm.qa.config import QAConfig
from dndllm.qa.prompt import Prompt, pair_count, prompt_for
from dndllm.qa.sources import load_sources
from dndllm.qa.templates import template_pairs
from dndllm.text import text_sha1

TRAIN_FILE, QUIZ_FILE = "pairs.parquet", "quiz.parquet"
PARTIAL_FILE, QUIZ_PARTIAL_FILE = "pairs-partial.parquet", "quiz-partial.parquet"
CACHE_FILE = "cache/replies.jsonl"
PAIR_SCHEMA = pa.schema(
    [
        ("id", pa.string()),
        ("question", pa.string()),
        ("answer", pa.string()),
        ("quote", pa.string()),  # the supporting sentence; empty for template pairs
        ("origin", pa.string()),  # template | llm
        ("style", pa.string()),  # stat | explain
        ("field", pa.string()),  # the entity field of a template pair; empty for llm
        ("expected", pa.list_(pa.list_(pa.string()))),  # facts the answer states; [] for llm
        ("set", pa.string()),  # train | quiz (test only)
        ("doc_id", pa.string()),
        ("system", pa.string()),
        ("edition", pa.string()),
        ("setting", pa.string()),
        ("book", pa.string()),
        ("book_title", pa.string()),
        ("book_kind", pa.string()),  # core, adventure, … (adventure: the adventure prompt)
        ("doc_type", pa.string()),
    ]
)

Progress = Callable[[int, int, dict], None]  # (done, total, document) after each document


@dataclass
class Speed:
    documents: int = 0  # documents sent to the model in this run
    output_tokens: int = 0
    gen_seconds: float = 0.0
    seconds: float = 0.0

    def add(self, entry: dict) -> None:
        """Count one stored model reply."""
        self.documents += 1
        self.output_tokens += entry.get("output_tokens", 0)
        self.gen_seconds += entry.get("gen_seconds", 0.0)
        self.seconds += entry.get("seconds", 0.0)

    @property
    def tokens_per_second(self) -> float:
        return self.output_tokens / self.gen_seconds if self.gen_seconds else 0.0


@dataclass
class QAResult:
    pairs: list[dict] = field(default_factory=list)  # every kept pair, training and quiz
    stats: Counter = field(default_factory=Counter)
    speed: Speed = field(default_factory=Speed)


def _prompt(doc: dict, cfg: QAConfig) -> Prompt:
    count = pair_count(
        doc["est_tokens"], per=cfg.tokens_per_pair, low=cfg.min_pairs, high=cfg.max_pairs
    )
    return prompt_for(doc, count)


def _cache_key(doc: dict, prompt: Prompt, cfg: QAConfig) -> str:
    options = request_options(cfg.seed)
    return reply_key(prompt.version, cfg.model, options, prompt.count, doc["text"])


def model_reply(
    doc: dict, prompt: Prompt, cfg: QAConfig, client: QAClient, cache: ReplyCache
) -> tuple[dict, bool]:
    """(the stored reply for this document and prompt, whether the model was asked for it now)."""
    key = _cache_key(doc, prompt, cfg)
    entry = cache.get(key)
    if entry is not None:
        return entry, False
    reply = client.ask(prompt.system, doc["text"])
    entry = {
        "doc_id": doc["id"],
        "model": cfg.model,
        "prompt_version": prompt.version,
        "count": prompt.count,
        "reply": reply.text,
        "output_tokens": reply.output_tokens,
        "seconds": round(reply.seconds, 3),
        "gen_seconds": round(reply.gen_seconds, 3),
    }
    if reply.complete and parse_pairs(reply.text) is not None:
        cache.put(key, entry)  # a cut-off or broken reply is counted, not stored: asked again
    return entry, True


@dataclass
class DocumentPairs:
    records: list[dict]  # kept pairs, tagged
    rejected: Rejected  # dropped model pairs with their reason
    drops: Counter  # every drop by reason, template ones included
    entry: dict  # the model reply this document's pairs came from
    asked: bool  # the model was asked in this run (not read from storage)


def document_pairs(
    doc: dict,
    fields: dict | None,
    cfg: QAConfig,
    client: QAClient,
    cache: ReplyCache,
) -> DocumentPairs:
    """Template and model pairs for one document, checked, deduplicated and tagged. It is traced
    when the model has to be asked; a stored reply makes no trace."""
    prompt = _prompt(doc, cfg)
    trace = cache.get(_cache_key(doc, prompt, cfg)) is None
    inputs = {"doc_id": doc["id"], "pairs_asked": prompt.count, "document": doc["text"]}
    with tracing.span("document_pairs", "CHAIN", inputs, when=trace) as root:
        if trace:
            tracing.update_trace(
                request_preview=f"{doc['id']}: {prompt.count} pairs asked",
                metadata=_trace_metadata(doc, prompt, cfg),
            )
        entry, asked = model_reply(doc, prompt, cfg, client, cache)
        with tracing.span("check_reply", "PARSER", {"reply": entry["reply"]}, when=trace) as check:
            kept, rejected = check_reply(doc["text"], entry["reply"], prompt.title)
            dropped = [{"reason": reason, "pair": pair} for reason, pair in rejected]
            check.set_outputs({"kept": kept, "dropped": dropped})
        records, drops = _tagged_pairs(doc, fields, cfg, kept, rejected)
        root.set_outputs({"pairs": records, "drops": dict(drops)})
        if trace:
            summary = "".join(f", {n} dropped ({reason})" for reason, n in drops.items())
            tracing.update_trace(response_preview=f"{len(records)} pairs kept{summary}")
    return DocumentPairs(records, rejected, drops, entry, asked)


def _trace_metadata(doc: dict, prompt: Prompt, cfg: QAConfig) -> dict[str, str]:
    """What the document's trace can be filtered by."""
    tags = {k: doc[k] for k in ("source", "system", "edition", "book", "book_kind", "holdout")}
    tags |= {"doc_id": doc["id"], "model": cfg.model, "prompt_version": prompt.version}
    return {k: str(v) for k, v in tags.items()}


def _tagged_pairs(
    doc: dict, fields: dict | None, cfg: QAConfig, kept: list[dict], rejected: Rejected
) -> tuple[list[dict], Counter]:
    """(template pairs and kept model pairs, deduplicated and tagged; every drop by reason)."""
    drops: Counter = Counter()
    raw: list[dict] = []
    if fields:
        made, template_drops = template_pairs(doc, fields, cfg.seed)
        raw += made
        drops.update(template_drops)
    drops.update(drop_counts(rejected))
    for pair in kept:
        raw.append(
            {
                **pair,
                "id": f"{doc['id']}.q.{text_sha1(pair['question']).hex()[:8]}",
                "origin": "llm",
                "style": "explain",
                "field": "",
                "expected": [],
            }
        )
    records: list[dict] = []
    seen: set[str] = set()
    for pair in raw:
        key = normalise(pair["question"]).lower()
        if key in seen:
            drops[DUPLICATE_QUESTION] += 1
            continue
        seen.add(key)
        records.append(
            {
                **pair,
                "set": QUIZ if doc["holdout"] == QUIZ else "train",
                "doc_id": doc["id"],
                "system": doc["system"],
                "edition": doc["edition"],
                "setting": doc["setting"],
                "book": doc["book"],
                "book_title": doc["book_title"],
                "book_kind": doc["book_kind"],
                "doc_type": doc["type"],
            }
        )
    return records, drops


def _write_table(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pylist(rows, schema=PAIR_SCHEMA)
    write_atomic(path, lambda tmp: pq.write_table(table, tmp, compression="zstd"))


def write_pairs(out_dir: Path, pairs: list[dict]) -> None:
    _write_table(out_dir / TRAIN_FILE, [p for p in pairs if p["set"] != QUIZ])
    _write_table(out_dir / QUIZ_FILE, [p for p in pairs if p["set"] == QUIZ])


def build_pairs(
    cfg: QAConfig, client: QAClient, *, on_progress: Progress | None = None
) -> QAResult:
    sources = load_sources(cfg)
    cache = ReplyCache(cfg.out_dir / CACHE_FILE)
    result = QAResult(stats=Counter(sources.stats))
    for i, doc in enumerate(sources.docs, 1):
        made = document_pairs(doc, sources.fields.get(doc["id"]), cfg, client, cache)
        result.pairs += made.records
        result.stats.update(made.drops)
        result.stats["documents asked" if made.asked else "documents from storage"] += 1
        if made.asked:
            result.speed.add(made.entry)
        if on_progress:
            on_progress(i, len(sources.docs), doc)
    write_pairs(cfg.out_dir, result.pairs)
    return result


def stored_pairs(
    doc: dict, fields: dict | None, cfg: QAConfig, cache: ReplyCache
) -> tuple[list[dict], Counter, bool]:
    """(a document's pairs, drops by reason, whether its reply was stored), without the model:
    no stored reply gives the template pairs only, and nothing is stored or traced."""
    prompt = _prompt(doc, cfg)
    entry = cache.get(_cache_key(doc, prompt, cfg))
    kept, rejected = check_reply(doc["text"], entry["reply"], prompt.title) if entry else ([], [])
    records, drops = _tagged_pairs(doc, fields, cfg, kept, rejected)
    return records, drops, entry is not None


def partial_pairs(cfg: QAConfig, *, on_progress: Progress | None = None) -> QAResult:
    """The pairs available without the model, written to the partial files only: training pairs
    (templates and stored replies) and the quiz documents' template pairs."""
    sources = load_sources(cfg)
    cache = ReplyCache(cfg.out_dir / CACHE_FILE)
    result = QAResult(stats=Counter(sources.stats))
    for i, doc in enumerate(sources.docs, 1):
        fields = sources.fields.get(doc["id"])
        if doc["holdout"] == QUIZ:  # template pairs only: the quiz has no use for model pairs
            records, _ = _tagged_pairs(doc, fields, cfg, kept=[], rejected=[])
        else:
            records, drops, stored = stored_pairs(doc, fields, cfg, cache)
            result.stats.update(drops)
            result.stats["documents from storage" if stored else "documents without a reply"] += 1
        result.pairs += records
        if on_progress:
            on_progress(i, len(sources.docs), doc)
    _write_table(cfg.out_dir / PARTIAL_FILE, [p for p in result.pairs if p["set"] != QUIZ])
    _write_table(cfg.out_dir / QUIZ_PARTIAL_FILE, [p for p in result.pairs if p["set"] == QUIZ])
    return result
