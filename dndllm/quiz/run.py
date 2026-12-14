"""Score a checkpoint (design D1, D3b, D6): load it with its run's training config, answer every
question with our own code, score the answers, write the report and send it to MLflow."""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

import torch

from dndllm.fact_match import all_match
from dndllm.io import file_hash, write_json
from dndllm.quiz.config import QuizConfig
from dndllm.quiz.questions import (
    CASE,
    QUIZ,
    SPOT,
    Question,
    QuizError,
    case_questions,
    quiz_questions,
    spot_questions,
)
from dndllm.tokenizer.train import load_tokenizer
from dndllm.training.checkpoints import RunModel, run_model
from dndllm.training.config import TrainingError
from dndllm.training.pairs import prompt_text
from dndllm.training.samples import answer, answer_precision
from dndllm.training.tracking import connect

Say = Callable[[str], None]
PROGRESS = 250  # questions between progress lines
CASE_TARGET = 0.9  # DndMcpAICsharpFun's goal for its chat, shown next to its sets


def _answer_all(loaded: RunModel, questions: list[Question], say: Say) -> list[dict]:
    tok, cfg = load_tokenizer(loaded.cfg.tokenizer_dir), loaded.cfg
    out, started = [], time.perf_counter()
    with torch.inference_mode(), answer_precision(loaded.device):
        for i, q in enumerate(questions, 1):
            prompt = prompt_text(q.system, q.edition, q.question)
            text = answer(loaded.model, tok, prompt, q.tokens, cfg.model.context, loaded.device)
            row = {
                "kind": q.kind,
                "id": q.id,
                "group": q.group,
                "sub": q.sub,
                "system_line": q.system_line,
                "question": q.question,
                "expected": q.expected,
                "answer": text.strip(),
            }
            if q.answer:
                row["template_answer"] = q.answer
            if q.kind != SPOT:
                row["passed"] = all_match(q.expected, text)
            out.append(row)
            if i % PROGRESS == 0 and i < len(questions):
                left = (time.perf_counter() - started) / i * (len(questions) - i)
                say(f"  {i:,}/{len(questions):,} answered, about {left / 60:.0f} min left")
    return out


def tally(rows: list[dict]) -> dict[str, tuple[int, int]]:
    """(passed, asked) per score: overall, per group and question type (quiz); per set and
    category (cases). Spot-checks are not scored."""
    out: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for row in rows:
        if row["kind"] == QUIZ:
            keys = ("quiz/overall", f"quiz/{row['group']}", f"quiz/field/{row['sub']}")
        elif row["kind"] == CASE:
            keys = (f"cases/{row['group']}", f"cases/{row['group']}/{row['sub']}")
        else:
            continue
        for key in keys:
            out[key][0] += row["passed"]
            out[key][1] += 1
    return {key: (v[0], v[1]) for key, v in sorted(out.items())}


def _line(name: str, passed: int, total: int, extra: str = "") -> str:
    return f"    {name:<24} {passed / total:6.1%}  ({passed:,}/{total:,}){extra}"


def scorecard(report: dict) -> list[str]:
    counts = tally(report["questions"])

    def part(prefix: str) -> dict[str, tuple[int, int]]:
        return {k.removeprefix(prefix): v for k, v in counts.items() if k.startswith(prefix)}

    passed, asked = counts["quiz/overall"]
    sample = f", a sample of {report['sample']:,}" if report["sample"] else ""
    lines = [
        f"quiz pairs ({report['quiz_file']}{sample}): {passed / asked:.1%} ({passed:,}/{asked:,})"
    ]
    fields = part("quiz/field/")
    lines += [_line(k, *v) for k, v in part("quiz/").items() if k != "overall" and "/" not in k]
    lines.append("  by question type:")
    lines += [_line(k, *v) for k, v in fields.items()]
    lines.append(f"DndMcpAICsharpFun questions (its chat aims for {CASE_TARGET:.0%}):")
    for name, v in part("cases/").items():
        lines.append(_line(name, *v) if "/" not in name else "  " + _line(name.split("/")[1], *v))
    lines.append(
        "spot-checks and not-found questions (read them: a good answer says it does not exist):"
    )
    for r in report["questions"]:
        if r["kind"] == SPOT or r["sub"] == "not-found":
            lines.append(f"  [{r['system_line']}] {r['question']}\n    → {r['answer']}")
    return lines


def _send(cfg: QuizConfig, report: dict, run_name: str, path: Path, say: Say) -> None:
    """One MLflow run per scored checkpoint; MLflow down → one warning, the quiz still finishes."""
    if not cfg.mlflow_tracking_uri:
        return
    try:
        from mlflow.entities import Metric, Param

        client = connect(cfg.mlflow_tracking_uri)
        found = client.get_experiment_by_name(cfg.mlflow_experiment)
        experiment = (
            found.experiment_id if found else client.create_experiment(cfg.mlflow_experiment)
        )
        run_id = client.create_run(experiment, run_name=run_name).info.run_id
        params = {
            k: str(report[k])
            for k in (
                "checkpoint",
                "checkpoint_sha256",
                "train_config",
                "quiz_file",
                "sample",
                "answer_tokens",
                "case_answer_tokens",
            )
        }
        params |= {f"sha256/{name}": sha for name, sha in report["hashes"].items()}
        now = int(time.time() * 1000)
        metrics = [Metric(k, v, now, 0) for k, v in report["scores"].items()]
        client.log_batch(run_id, metrics=metrics, params=[Param(k, v) for k, v in params.items()])
        client.log_text(run_id, path.read_text(), "report.json")
        client.set_terminated(run_id, "FINISHED")
        say(f"MLflow: run {run_name} in {cfg.mlflow_experiment}")
    except Exception as exc:  # noqa: BLE001 - MLflow trouble never loses the score
        say(
            f"MLflow could not be reached ({type(exc).__name__}: {exc}); the report file has it all"
        )


def run_quiz(
    checkpoint: Path,
    train_config: Path,
    cfg: QuizConfig,
    *,
    device: str,
    say: Say,
    limit: int | None = None,
) -> dict[str, Any]:
    """Score `checkpoint`; returns the report, also written next to its run (design D6)."""
    checkpoint, train_config = Path(checkpoint), Path(train_config)
    quiz, cases, spots = quiz_questions(cfg, limit), case_questions(cfg), spot_questions(cfg)
    try:
        loaded = run_model(checkpoint, train_config, device)
    except TrainingError as exc:
        raise QuizError(str(exc)) from exc
    sampled = limit if quiz.sample else None
    questions = quiz.questions + cases.questions + spots
    say(
        f"dndllm quiz {checkpoint} on {device}: {len(quiz.questions):,} quiz pairs"
        f"{f' (a sample of {sampled:,})' if sampled else ''} from {quiz.file}, "
        f"{len(cases.questions)} DndMcpAICsharpFun questions, {len(spots)} spot-checks"
    )
    rows = _answer_all(loaded, questions, say)
    report = {
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": file_hash(checkpoint),
        "train_config": str(train_config),
        "quiz_file": str(quiz.file),
        "sample": sampled,
        "seed": cfg.seed,
        "answer_tokens": cfg.answer_tokens,
        "case_answer_tokens": cfg.case_answer_tokens,
        "hashes": quiz.hashes | cases.hashes,
        "scores": {key: passed / asked for key, (passed, asked) in tally(rows).items()},
        "questions": rows,
    }
    name = checkpoint.stem + (f"-sample-{sampled}" if sampled else "")
    path = checkpoint.parent.parent / "quiz" / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, report)
    for line in scorecard(report):
        say(line)
    say(f"report: {path}")
    _send(cfg, report, f"{checkpoint.parent.parent.name}/{name}", path, say)
    return report
