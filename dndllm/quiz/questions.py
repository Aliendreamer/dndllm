"""What the quiz asks (design D4, D5): the quiz pairs, DndMcpAICsharpFun's cases, spot-checks."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import pyarrow.parquet as pq

from dndllm.documents import rank
from dndllm.io import file_hash
from dndllm.qa.build import QUIZ_FILE, QUIZ_PARTIAL_FILE
from dndllm.quiz.config import QuizConfig
from dndllm.training.pairs import system_line

QUIZ, CASE, SPOT = "quiz", "case", "spot"
CASE_SYSTEM = "D&D 5e"
_YEAR = re.compile(r"\b(2014|2024)\b")


class QuizError(Exception):
    """The quiz cannot run; the message says what to fix."""


@dataclass(frozen=True)
class Question:
    kind: str  # quiz | case | spot
    id: str
    group: str  # quiz: system-edition slug; case: its set; spot: "spot"
    sub: str  # quiz: the entity field; case: its category
    system: str
    edition: str
    question: str
    expected: list[list[str]]  # facts the answer must state; [] for spot-checks
    tokens: int  # most answer tokens
    answer: str = ""  # the template answer of a quiz pair

    @property
    def system_line(self) -> str:
        return system_line(self.system, self.edition)


@dataclass
class Asked:
    questions: list[Question]
    file: Path | None = None  # the quiz file read
    sample: bool = False  # a --limit sample, not the whole quiz
    hashes: dict[str, str] = field(default_factory=dict)  # file label → sha256


def group_slug(system: str, edition: str) -> str:
    name = "dnd" if system.startswith("D&D") else re.sub(r"[^a-z0-9]+", "-", system.lower())
    return f"{name}-{edition}" if edition else name


def _sample(rows: list[dict], limit: int, seed: int) -> list[dict]:
    """A seeded sample of `limit` rows, proportional per system and edition, at least one each
    while there are fewer groups than `limit` (then the largest groups give one up)."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in sorted(rows, key=lambda r: rank(seed, f"quiz:{r['id']}")):
        groups[group_slug(row["system"], row["edition"])].append(row)
    shares = {g: len(rs) * limit / len(rows) for g, rs in groups.items()}
    take = {g: max(1, int(s)) for g, s in shares.items()}
    by_remainder = sorted(groups, key=lambda g: (int(shares[g]) - shares[g], g))
    for g in by_remainder:  # largest remainders first, up to the limit
        if sum(take.values()) >= limit:
            break
        if take[g] < len(groups[g]):
            take[g] += 1
    while sum(take.values()) > limit:  # more groups than the limit allows one each
        largest = max(take, key=lambda g: (take[g], len(groups[g]), g))
        take[largest] -= 1
    chosen = {r["id"] for g, rs in groups.items() for r in rs[: take[g]]}
    return [r for r in rows if r["id"] in chosen]


def quiz_questions(cfg: QuizConfig, limit: int | None = None) -> Asked:
    """The quiz pairs with expected facts: the full build's file if there, else the partial one."""
    path = next(
        (cfg.qa_dir / n for n in (QUIZ_FILE, QUIZ_PARTIAL_FILE) if (cfg.qa_dir / n).exists()), None
    )
    if path is None:
        raise QuizError(
            f"no quiz pairs in {cfg.qa_dir}: write them with `uv run dndllm qa partial` "
            "(or the full `dndllm qa build`)"
        )
    try:
        rows = [r for r in pq.read_table(path).to_pylist() if r.get("expected")]
        sha = file_hash(path)
    except (OSError, ValueError) as exc:
        raise QuizError(f"quiz file {path} cannot be read ({exc})") from exc
    if not rows:  # an older file, written before pairs had expected facts
        raise QuizError(
            f"no pair in {path} has expected facts: write it again with "
            "`uv run dndllm qa partial` (or the full `dndllm qa build`)"
        )
    sample = limit is not None and limit < len(rows)
    if sample:
        rows = _sample(rows, limit, cfg.seed)
    questions = [
        Question(
            QUIZ,
            r["id"],
            group_slug(r["system"], r["edition"]),
            r["field"],
            r["system"],
            r["edition"],
            r["question"],
            r["expected"],
            cfg.answer_tokens,
            r["answer"],
        )
        for r in rows
    ]
    return Asked(questions, path, sample, {path.name: sha})


def case_edition(prompt: str, evidence: list[str], books_2024: tuple[str, ...]) -> str:
    """The edition a case is about (design D4): a year in its question, else its evidence books."""
    years = set(_YEAR.findall(prompt))
    if len(years) == 1:
        return years.pop()
    editions = {"2024" if e.split(".")[0] in books_2024 else "2014" for e in evidence}
    return editions.pop() if len(editions) == 1 else "both"


def case_questions(cfg: QuizConfig) -> Asked:
    asked = Asked([])
    for name in cfg.case_sets:
        path = cfg.cases_dir / f"{name}.json"
        try:
            cases = json.loads(path.read_text())
            empty = [c["id"] for c in cases if not c.get("answerFacts")]
            if empty:  # no facts would pass any answer
                raise QuizError(f"case file {path}: no answerFacts in {', '.join(empty)}")
            questions = [
                Question(
                    CASE,
                    c["id"],
                    name,
                    c["category"],
                    CASE_SYSTEM,
                    case_edition(c["prompt"], c.get("evidence") or [], cfg.books_2024),
                    c["prompt"],
                    [list(f["variants"]) for f in c["answerFacts"]],
                    cfg.case_answer_tokens,
                )
                for c in cases
            ]
            asked.hashes[path.name] = file_hash(path)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise QuizError(f"case file {path} cannot be read ({exc})") from exc
        asked.questions += questions
    return asked


def spot_questions(cfg: QuizConfig) -> list[Question]:
    return [
        Question(SPOT, f"spot.{i}", SPOT, "", system, edition, question, [], cfg.case_answer_tokens)
        for i, (system, edition, question) in enumerate(cfg.spot_checks, 1)
    ]
