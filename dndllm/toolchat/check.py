"""Does the model call the right tool, and answer from the results? (design D8)

Each held-out conversation is asked twice, always taking the likeliest next token:
- up to its first tool call: does the model write a tool call that parses, for a tool that fits?
- up to its final answer, with the recorded tool results: is the answer right? (`score.strict`)
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from itertools import chain, zip_longest
from pathlib import Path

from tokenizers import Tokenizer

from dndllm.fact_match import all_match
from dndllm.io import file_hash, write_json
from dndllm.model.qwen3 import Qwen3, greedy_cached
from dndllm.tokenizer.train import load_tokenizer
from dndllm.toolchat.render import Part, first_call, parse_call, render
from dndllm.toolchat.score import fits, strict
from dndllm.training.checkpoints import run_model
from dndllm.training.config import TrainingError
from dndllm.training.pairs import IM_START
from dndllm.training.samples import answer_precision, end_ids
from dndllm.training.toolchat import load_rows, part_ids
from dndllm.training.tracking import send_scores

CALL_TOKENS = 100  # a tool call is about 40
ANSWER_TOKENS = 200
# Conversations asked at a validation; a checkpoint's own check asks all of them. A token takes
# about 45 ms on our GPU, and a model that has not learned to stop goes to the limits.
AT_VALIDATION = 12
EXPERIMENT = "dndllm-toolchat"

# the model's likeliest continuation of some token ids, up to a number of tokens
Reply = Callable[[list[int], int], str]


@dataclass
class Checked:
    scores: dict[str, float]
    rows: list[dict]  # what the model wrote for each conversation


def model_reply(model: Qwen3, tok: Tokenizer, device: str) -> Reply:
    stops = end_ids(tok)

    def reply(ids: list[int], limit: int) -> str:
        with answer_precision(device):
            return tok.decode(greedy_cached(model, ids, limit, stops))

    return reply


def _asked(tok: Tokenizer, tools: list[dict], messages: list[dict]) -> list[int]:
    """The conversation so far, up to where the model speaks."""
    parts = [*render(tools, messages), Part(f"{IM_START}assistant\n", False)]
    return [i for ids in part_ids(tok, parts) for i in ids]


def sample(rows: list[dict], count: int) -> list[dict]:
    """`count` conversations, one of each kind of question in turn: most of them ask for facts."""
    by_kind = defaultdict(list)
    for row in rows:
        by_kind[row["kind"]].append(row)
    turns = chain.from_iterable(zip_longest(*by_kind.values()))
    return [row for row in turns if row is not None][:count]


def judged(row: dict, answer: str) -> dict[str, bool]:
    """Whether the answer passes our score, and the app's kinder rule alone."""
    return {
        "passed": strict(row["asked"], row["name"], row["facts"], answer),
        "app_rule": all_match(row["facts"], answer),
    }


def check(reply: Reply, tok: Tokenizer, rows: list[dict]) -> Checked:
    out = []
    for row in rows:
        tools, messages = row["tools"], row["messages"]
        at, expected = first_call(messages)
        called = reply(_asked(tok, tools, messages[:at]), CALL_TOKENS)
        answer = reply(_asked(tok, tools, messages[:-1]), ANSWER_TOKENS)
        tool = parse_call(called)
        out.append(
            {
                "id": row["id"],
                "kind": row["kind"],
                "question": next(m["content"] for m in messages if m["role"] == "user"),
                "expected_tool": expected,
                "called": called,
                "tool": tool,
                "right_tool": fits(row["asked"], tool),
                "facts": row["facts"],
                "answer": answer,
                "recorded_answer": messages[-1]["content"],
                **judged(row, answer),
            }
        )
    return Checked(_scores(out), out)


def _scores(rows: list[dict]) -> dict[str, float]:
    good = {
        "tool_call": [r["tool"] is not None for r in rows],
        "same_tool": [r["tool"] == r["expected_tool"] for r in rows],
        "right_tool": [r["right_tool"] for r in rows],
        "answer": [r["passed"] for r in rows],
        "app_rule": [r["app_rule"] for r in rows],
    }
    return {name: sum(some) / len(some) for name, some in good.items()}


def scores_by(key: str, rows: list[dict]) -> dict[str, dict[str, float]]:
    """The scores per kind of question (`kind`) or first recorded tool (`expected_tool`)."""
    groups = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    return {name: {"count": len(some), **_scores(some)} for name, some in sorted(groups.items())}


def shown(checked: Checked) -> str:
    s = checked.scores
    return (
        f"  held-out tool conversations ({len(checked.rows)}): tool call {s['tool_call']:.0%} | "
        f"right tool {s['right_tool']:.0%} | answer {s['answer']:.0%} "
        f"(by the app's rule {s['app_rule']:.0%})"
    )


def run_check(
    checkpoint: Path, train_config: Path, *, device: str, say: Callable[[str], None]
) -> dict:
    """Check `checkpoint` with the conversations of its run; returns the report, also written next
    to the run and sent to MLflow."""
    checkpoint, train_config = Path(checkpoint), Path(train_config)
    loaded = run_model(checkpoint, train_config, device)
    cfg = loaded.cfg
    if cfg.toolchat is None:
        raise TrainingError(f"{train_config} names no tool conversations (toolchat: …)")
    tok = load_tokenizer(cfg.tokenizer_dir)
    rows = load_rows(cfg)["val"]
    say(f"dndllm toolchat check {checkpoint} on {device}: {len(rows)} held-out conversations")
    checked = check(model_reply(loaded.model, tok, device), tok, rows)
    report = {
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": file_hash(checkpoint),
        "train_config": str(train_config),
        "toolchat": str(cfg.toolchat),
        "toolchat_sha256": file_hash(cfg.toolchat),
        "scores": checked.scores,
        "by_kind": scores_by("kind", checked.rows),
        "by_tool": scores_by("expected_tool", checked.rows),
        "conversations": checked.rows,
    }
    run_dir = checkpoint.parent.parent
    path = run_dir / "toolchat" / f"{checkpoint.stem}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, report)
    for row in checked.rows:
        say(f"  {row['question']}")
        say(f"    tool: {row['tool'] or 'none'} (recorded: {row['expected_tool']})")
        say(f"    {'PASS' if row['passed'] else 'FAIL'}: {' '.join(row['answer'].split())[:200]}")
    say(shown(checked))
    for kind, s in report["by_kind"].items():
        say(
            f"    {kind} ({s['count']}): right tool {s['right_tool']:.0%}, answer {s['answer']:.0%}"
        )
    say(f"report: {path}")
    if cfg.mlflow_tracking_uri:
        send_scores(
            cfg.mlflow_tracking_uri,
            EXPERIMENT,
            f"{run_dir.name}/{checkpoint.stem}",
            params={k: v for k, v in report.items() if isinstance(v, str)},
            scores={f"toolchat/{k}": v for k, v in checked.scores.items()}
            | {
                f"toolchat/{kind}/{name}": s[name]
                for kind, s in report["by_kind"].items()
                for name in ("right_tool", "answer")
            },
            report=path,
            say=say,
        )
    return report
