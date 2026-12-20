"""Training conversations from the relay's recordings and the eval tool's reports (design D4, B5).

A passed case's conversation is the recorded call that gave the scored answer: its request holds
every tool call and result before it, its reply is the answer.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from dndllm.io import write_atomic
from dndllm.tokenizer.train import load_tokenizer
from dndllm.toolchat.config import ToolchatConfig
from dndllm.toolchat.render import RenderError, first_call, render
from dndllm.toolchat.score import fits, kind_of, strict
from dndllm.training.toolchat import tokenized

REPORT_CHARS = 600  # what the app's report keeps of an answer (Attribution.cs, MaxTextLength)
FIT_SHARE = 0.8  # go on recording when at least this share fits the context (design B7)

SCHEMA = pa.schema(
    [
        ("id", pa.string()),
        ("doc_id", pa.string()),
        ("set", pa.string()),  # train or val
        ("tools", pa.string()),  # JSON, as sent to Ollama
        ("messages", pa.string()),  # JSON, as sent, plus the final answer
        ("kind", pa.string()),  # facts, made-up, rules, crafting, lists or choice
        ("asked", pa.string()),  # the case's category: the fact's field, rules, not-found, …
        ("name", pa.string()),  # the thing asked about; "" without a document
        ("facts", pa.list_(pa.list_(pa.string()))),  # what the answer must state
        ("tokens", pa.int32()),
    ]
)


class BuildError(RuntimeError):
    """No conversations can be built; the message says why."""


def _squash(text: str) -> str:
    return "".join(text.split())


def _prompt(call: dict) -> str | None:
    users = (m for m in call["request"]["messages"] if m["role"] == "user")
    return next((m.get("content") for m in users), None)


def _gave(call: dict, scored: str) -> bool:
    """Whether this call's reply is the scored answer. The report's text also has what the model
    said next to its tool calls, and only the first characters."""
    reply = call["reply"]
    if reply["tool_calls"] or not reply["content"].strip():
        return False
    messages = call["request"]["messages"]
    before = [m.get("content") or "" for m in messages if m.get("tool_calls")]
    whole = ["".join(before[i:]) + reply["content"] for i in range(len(before) + 1)]
    # .NET counts UTF-16 units, and the cut may have split the last character
    cut = len(scored.encode("utf-16-le", "surrogatepass")) // 2 >= REPORT_CHARS
    wanted = _squash(scored.rstrip("\ufffd") if cut else scored)
    if not cut:
        return any(_squash(text) == wanted for text in whole)
    return any(_squash(text).startswith(wanted) for text in whole)


def _recordings(folder: Path, prompts: set[str]) -> tuple[dict[str | None, list[dict]], int]:
    """The recorded calls of each prompt, and how many belong to none of them."""
    calls, strangers = defaultdict(list), 0
    for path in sorted(folder.glob("*.jsonl")):
        with path.open(encoding="utf-8") as file:
            for line in file:
                call = json.loads(line)
                if (prompt := _prompt(call)) in prompts:
                    calls[prompt].append(call)
                else:
                    strangers += 1
    return calls, strangers


def _results(cfg: ToolchatConfig) -> list[tuple[dict, dict]]:
    """(question, its result) of every recorded batch."""
    out = []
    for path in sorted(cfg.reports_dir.glob("batch-*.json")):
        cases = {c["id"]: c for c in json.loads((cfg.questions_dir / path.name).read_text())}
        for result in json.loads(path.read_text())["cases"]:
            if result["id"] not in cases:
                raise BuildError(f"{path}: {result['id']} is not in this batch's questions")
            out.append((cases[result["id"]], result))
    if not out:
        raise BuildError(f"no report in {cfg.reports_dir}: record a batch first")
    return out


def _share(part: int, whole: int) -> str:
    return f"{part / whole:.0%}" if whole else "–"


def build(cfg: ToolchatConfig, say: Callable[[str], None]) -> dict[str, int]:
    """Write the conversations file; returns the counts it reports."""
    tok = load_tokenizer(cfg.tokenizer_dir)
    results = _results(cfg)
    documents = pq.read_table(cfg.app_documents, columns=["id", "name"]).to_pylist()
    names = {d["id"]: d["name"] for d in documents}
    calls, strangers = _recordings(cfg.raw_dir, {case["prompt"] for case, _ in results})
    counts: Counter[str] = Counter(
        cases=len(results),
        passed=0,
        matched=0,
        unmatched=0,
        unusable=0,
        too_long=0,
        muddled=0,
        wrong_start=0,
        strangers=strangers,
    )
    failed: Counter[str] = Counter()
    asked, passed = Counter(), Counter()  # per kind of question
    rows, lengths, heads = [], [], []
    for case, result in results:
        kind, category = kind_of(case), case["category"]
        asked[kind] += 1
        if not result["passed"]:
            failed.update(result["outcomes"])
            continue
        counts["passed"] += 1
        passed[kind] += 1
        scored = result["runDetails"][0]["text"]
        call = next((c for c in reversed(calls[case["prompt"]]) if _gave(c, scored)), None)
        if call is None:
            counts["unmatched"] += 1
            continue
        counts["matched"] += 1
        tools = call["request"].get("tools") or []
        messages = [
            *call["request"]["messages"],
            {"role": "assistant", "content": call["reply"]["content"]},
        ]
        try:
            parts = render(tools, messages)
        except RenderError:
            parts = None
        first = first_call(messages)
        if parts is None or first is None:
            counts["unusable"] += 1
            continue
        facts = [f["variants"] for f in case["answerFacts"]]
        about = case["docId"] or next(iter(case.get("evidence") or ()), "")
        name = names.get(about, "")
        if case["set"] == "train":  # what is only scored needs no good example (C3, C5)
            if not strict(category, name, facts, call["reply"]["content"]):
                counts["muddled"] += 1
                continue
            if not fits(category, first[1]):
                counts["wrong_start"] += 1
                continue
        tokens = len(tokenized(tok, parts).ids)
        lengths.append(tokens)
        heads.append(len(tok.encode(parts[0].text, add_special_tokens=False).ids))
        if tokens > cfg.context:
            counts["too_long"] += 1
            continue
        rows.append(
            {
                "id": case["id"],
                "doc_id": case["docId"],
                "set": case["set"],
                "tools": json.dumps(tools, ensure_ascii=False),
                "messages": json.dumps(messages, ensure_ascii=False),
                "kind": kind,
                "asked": category,
                "name": name,
                "facts": facts,
                "tokens": tokens,
            }
        )
    _report(cfg, counts, failed, rows, lengths, heads, say)
    say("  passed: " + ", ".join(f"{k} {passed[k]:,} of {n:,}" for k, n in asked.items()))
    if not rows:
        raise BuildError("no conversation can be trained on; nothing was written")
    table = pa.Table.from_pylist(rows, schema=SCHEMA)
    write_atomic(cfg.conversations, lambda tmp: pq.write_table(table, tmp))
    say(f"→ {cfg.conversations}")
    return dict(counts)


def _report(
    cfg: ToolchatConfig,
    counts: Counter[str],
    failed: Counter[str],
    rows: list[dict],
    lengths: list[int],
    heads: list[int],
    say: Callable[[str], None],
) -> None:
    sets = Counter(row["set"] for row in rows)
    say(
        f"{counts['cases']:,} questions recorded, {counts['passed']:,} passed "
        f"({_share(counts['passed'], counts['cases'])})"
    )
    if failed:
        say("  failed: " + ", ".join(f"{k} {n}" for k, n in failed.most_common()))
    say(
        f"  {counts['matched']:,} found in the recordings, {counts['unmatched']:,} not found, "
        f"{counts['unusable']:,} unusable, {counts['too_long']:,} over {cfg.context:,} tokens"
    )
    say(
        f"  not trained on: {counts['muddled']:,} with a muddled answer, "
        f"{counts['wrong_start']:,} begun with a tool that does not fit"
    )
    say(f"  {counts['strangers']:,} recorded calls belong to no question, ignored")
    say(f"conversations: {sets['train']:,} to train on, {sets['val']:,} held out")
    if lengths:
        half, most = np.percentile(lengths, (50, 90))
        fit = 1 - counts["too_long"] / len(lengths)
        verdict = "go on recording" if fit >= FIT_SHARE else "stop and decide (design B7)"
        say(
            f"  tokens: half up to {half:,.0f}, 90% up to {most:,.0f}, at most {max(lengths):,}; "
            f"of which persona and tools {np.median(heads):,.0f}"
        )
        say(f"  {fit:.0%} fit {cfg.context:,} tokens: {verdict}")
