"""A small run to read before the full one (spec: Pilot run).

The sample is seeded and split evenly over the systems; within a system it takes documents
round-robin over the strata (D&D: entity type; Cosmere: chapter), so it covers several kinds of
text. Replies go through the same cache, so the full build reuses them.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from dndllm.documents import chapter, rank
from dndllm.io import write_atomic
from dndllm.qa.build import CACHE_FILE, DocumentPairs, Speed, document_pairs
from dndllm.qa.cache import ReplyCache
from dndllm.qa.client import QAClient
from dndllm.qa.config import QAConfig
from dndllm.qa.report import format_drops
from dndllm.qa.sources import load_sources

PILOT_FILE = "pilot.txt"


def _stratum(doc: dict) -> str:
    return chapter(doc) if doc["type"] == "Section" else doc["type"]


def pilot_sample(docs: list[dict], size: int, seed: int) -> list[dict]:
    """`size` documents split evenly over the systems, round-robin over each system's strata."""
    by_system: dict[str, list[dict]] = defaultdict(list)
    for doc in sorted(docs, key=lambda d: rank(seed, d["id"])):
        by_system[doc["system"]].append(doc)
    picked: list[dict] = []
    for i, system in enumerate(sorted(by_system)):
        share = size // len(by_system) + (i < size % len(by_system))
        strata: dict[str, list[dict]] = defaultdict(list)
        for doc in by_system[system]:
            strata[_stratum(doc)].append(doc)
        queues = [strata[k] for k in sorted(strata, key=lambda k: rank(seed, k))]
        while share and any(queues):
            for queue in queues:
                if queue and share:
                    picked.append(queue.pop(0))
                    share -= 1
    return picked


@dataclass
class PilotResult:
    docs: list[dict]
    pairs: list[dict] = field(default_factory=list)
    stats: Counter = field(default_factory=Counter)
    speed: Speed = field(default_factory=Speed)  # every sampled reply, stored ones included
    sample_tokens: int = 0  # document tokens in the sample
    all_tokens: int = 0  # document tokens of every training and quiz document

    @property
    def estimated_hours(self) -> float:
        if not self.sample_tokens:
            return 0.0
        return self.speed.seconds / self.sample_tokens * self.all_tokens / 3600


def _block(doc: dict, made: DocumentPairs) -> str:
    records, rejected, entry = made.records, made.rejected, made.entry
    lines = [
        f"===== {doc['id']} [{doc['system']} · {doc['type']}] "
        f"{doc['est_tokens']} tokens, {entry['count']} asked, {entry['seconds']:.1f} s",
        doc["text"],
        "",
        f"--- kept ({len(records)})",
    ]
    for p in records:
        lines += [f"[{p['origin']}] Q: {p['question']}", f"    A: {p['answer']}"]
        if p["quote"]:
            lines.append(f"    quote: {p['quote']}")
    lines.append(f"--- dropped ({len(rejected)})")
    for reason, pair in rejected:
        if isinstance(pair, dict):
            lines += [
                f"dropped: {reason}",
                f"    Q: {pair.get('question')}",
                f"    A: {pair.get('answer')}",
                f"    quote: {pair.get('quote')}",
            ]
        else:
            lines += [f"dropped: {reason}", f"    {str(pair)[:300]}"]
    return "\n".join(lines) + "\n"


def run_pilot(cfg: QAConfig, client: QAClient, sample: int | None = None) -> PilotResult:
    sources = load_sources(cfg)
    docs = pilot_sample(sources.docs, sample or cfg.pilot_sample, cfg.seed)
    cache = ReplyCache(cfg.out_dir / CACHE_FILE)
    result = PilotResult(docs=docs, all_tokens=sum(d["est_tokens"] for d in sources.docs))
    blocks: list[str] = []
    for doc in docs:
        made = document_pairs(doc, sources.fields.get(doc["id"]), cfg, client, cache)
        result.pairs += made.records
        result.stats.update(made.drops)
        result.speed.add(made.entry)
        result.sample_tokens += doc["est_tokens"]
        blocks.append(_block(doc, made))
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    write_atomic(cfg.out_dir / PILOT_FILE, lambda p: p.write_text("\n".join(blocks)))
    return result


def format_pilot(result: PilotResult, path: str) -> str:
    return "\n".join(
        [
            f"dndllm qa pilot → {path}",
            f"  pilot: {len(result.docs)} documents, {len(result.pairs):,} pairs kept",
            f"  dropped: {format_drops(result.stats)}",
            f"  speed: {result.speed.tokens_per_second:,.0f} output tokens/s, "
            f"{result.speed.seconds / max(1, len(result.docs)):.1f} s per document",
            f"  estimated full run: about {result.estimated_hours:.0f} h for "
            f"{result.all_tokens:,} document tokens (rough: the sample's seconds per token, "
            "model loading included)",
        ]
    )
