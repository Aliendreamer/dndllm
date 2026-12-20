"""Question batches in the case format of the app's eval tool (design D2, B4–B6, B9).

Each question asks for a fact of a template pair in one of our own wordings. A case has the fields
the app reads plus two of ours it ignores: `set` (train or val) and `docId`.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from dndllm.documents import QUIZ
from dndllm.io import write_atomic
from dndllm.toolchat.config import ToolchatConfig
from dndllm.toolchat.extra import ExtraError, ExtraWriter
from dndllm.toolchat.score import NOT_FOUND, kind_of
from dndllm.training.pairs import held_out_documents

COLUMNS = ["id", "doc_id", "set", "edition", "field", "expected"]
HIT_DICE = re.compile(r"^\d+d\d+")


class QuestionsError(RuntimeError):
    """The batches cannot be written; the message says why."""


def _read(path: Path, columns: list[str]) -> list[dict]:
    try:
        return pq.read_table(path, columns=columns).to_pylist()
    except (OSError, ValueError) as exc:
        raise QuestionsError(f"{path} cannot be read ({exc})") from exc


def _facts(row: dict) -> list[list[str]]:
    """The facts an answer must state. The hit dice behind the hit points are in no question of
    ours, so a good answer may leave them out."""
    facts = row["expected"] or []
    return [f for f in facts if row["field"] != "hp" or not any(map(HIT_DICE.match, f))]


class _Writer:
    """Picks facts and words questions, every prompt once."""

    def __init__(self, cfg: ToolchatConfig, names: dict[str, str]) -> None:
        self.cfg, self.names = cfg, names
        self.rng = np.random.default_rng(cfg.seed)
        self.prompts: set[str] = set()
        self.topics: dict[str, str] = {}  # what is held out together → its set (extra questions)
        self.asked_rules: dict[str, int] = {}  # rule document → questions about it so far

    def one_of(self, options: tuple[str, ...]) -> str:
        return options[int(self.rng.integers(len(options)))]

    def named(self, question: str, edition: str) -> str:
        """The question with its edition: the app assumes 2014 unless the question names one."""
        if edition == "2024" or (
            edition == "2014" and self.rng.random() < self.cfg.name_2014_share
        ):
            wording = self.one_of(self.cfg.edition_wordings)
            return wording.replace("{question}", question).replace("{edition}", edition)
        return question

    def _prompt(self, field: str, name: str, edition: str) -> str | None:
        question = self.one_of(self.cfg.wordings[field]).replace("{name}", name)
        prompt = self.named(question, edition)
        if prompt in self.prompts:
            return None
        self.prompts.add(prompt)
        return prompt

    def case(self, id: str, category: str, prompt: str, **more: object) -> dict:
        return {
            "id": id,
            "category": category,
            "prompt": prompt,
            "expectedTools": list(self.cfg.expected_tools),
            **more,
        }

    def ask(self, rows: list[dict], count: int, set_: str) -> list[dict]:
        """`count` questions, the kinds of facts in turn; a document is asked about again only
        when every one was."""
        by_field = defaultdict(list)
        for i in self.rng.permutation(len(rows)):
            by_field[rows[int(i)]["field"]].append(rows[int(i)])
        out: list[dict] = []
        used: set[str] = set()
        for again in (False, True):
            queues = {f: iter(by_field[f]) for f in self.cfg.wordings if f in by_field}
            while queues and len(out) < count:
                for field in list(queues):
                    if len(out) == count:
                        break
                    case = self._next(queues[field], used, again, set_)
                    if case is None:
                        del queues[field]
                    else:
                        out.append(case)
        if len(out) < count:
            raise QuestionsError(f"only {len(out):,} of {count:,} {set_} questions can be asked")
        return out

    def _next(self, rows, used: set[str], again: bool, set_: str) -> dict | None:
        for row in rows:
            doc = row["doc_id"]
            if (doc in used) != again:
                continue
            prompt = self._prompt(row["field"], self.names[doc], row["edition"])
            if prompt is None:
                continue
            used.add(doc)
            facts = [{"variants": list(f)} for f in _facts(row)]
            return self.case(
                f"tc.{row['id']}",
                row["field"],
                prompt,
                toolDataFacts=facts,
                answerFacts=facts,
                evidence=[doc],  # the eval tool picks this book when the app asks which one
                set=set_,
                docId=doc,
            )
        return None

    def made_up(self, count: int, names_of: dict[str, tuple[str, ...]]) -> list[dict]:
        taken = {name.lower() for name in self.names.values()}
        asked = [(field, name) for field, names in names_of.items() for name in names]
        if real := [name for _, name in asked if name.lower() in taken]:
            raise QuestionsError(f"made_up: {', '.join(real)} exists in the documents")
        if len(asked) < count:
            raise QuestionsError(f"made_up has only {len(asked)} names for {count} questions")
        out = []
        for i in self.rng.permutation(len(asked))[:count]:
            field, name = asked[int(i)]
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
            out.append(
                self.case(
                    f"tc.made-up.{slug}.{field}",
                    NOT_FOUND,
                    self._prompt(field, name, "") or "",
                    toolDataFacts=None,
                    answerFacts=[{"variants": list(self.cfg.not_found)}],
                    evidence=[],
                    set="train",
                    docId="",
                )
            )
        return out


def extra_writers(cfg: ToolchatConfig, writer: _Writer | None = None) -> list[ExtraWriter]:
    """The writers of the further sets. They go on from the first set's one after the other: what
    a set draws changes nothing in those before it."""
    docs = {
        d["id"]: d for d in _read(cfg.app_documents, ["id", "name", "text", "edition", "holdout"])
    }
    writer = writer or _Writer(cfg, {id: d["name"] for id, d in docs.items()})
    rows = _read(cfg.pairs, COLUMNS)
    held = held_out_documents(cfg.pairs_seed, {r["doc_id"] for r in rows}, cfg.pairs_holdout)
    return [ExtraWriter(writer, extra, docs, rows, held) for extra in cfg.extra]


def make_batches(cfg: ToolchatConfig) -> list[list[dict]]:
    """Every batch of questions, in recording order."""
    rows = _read(cfg.pairs, COLUMNS)
    if any(row["set"] == QUIZ for row in rows):
        raise QuestionsError(f"{cfg.pairs} holds quiz pairs: they are a test set")
    app = {d["id"]: d["name"] for d in _read(cfg.app_documents, ["id", "name"])}
    names = dict(app)
    for path in cfg.other_documents:
        names |= {d["id"]: d["name"] for d in _read(path, ["id", "name"])}
    held = held_out_documents(cfg.pairs_seed, {r["doc_id"] for r in rows}, cfg.pairs_holdout)
    held_names = {names[doc].lower() for doc in held if doc in names}
    usable = [r for r in rows if r["doc_id"] in app and r["field"] in cfg.wordings and _facts(r)]
    # nor the same thing in another book: its facts are the held-out ones
    train = [
        r for r in usable if r["doc_id"] not in held and app[r["doc_id"]].lower() not in held_names
    ]
    total = cfg.batches * cfg.batch_size
    n_held, n_made_up = round(total * cfg.held_out_share), round(total * cfg.made_up_share)
    writer = _Writer(cfg, names)
    cases = writer.ask([r for r in usable if r["doc_id"] in held], n_held, "val")
    cases += writer.made_up(n_made_up, cfg.made_up)
    cases += writer.ask(train, total - n_held - n_made_up, "train")
    cases = [cases[int(i)] for i in writer.rng.permutation(total)]
    batches = [cases[i : i + cfg.batch_size] for i in range(0, total, cfg.batch_size)]
    if not cfg.extra:
        return batches
    try:
        for more in extra_writers(cfg, writer):
            batches += more.batches(cfg.batch_size, cfg.held_out_share)
        return batches
    except ExtraError as exc:
        raise QuestionsError(str(exc)) from exc


def write_questions(cfg: ToolchatConfig, say: Callable[[str], None]) -> None:
    """Write the batch files. One that was recorded already must not change: its recording would
    no longer fit."""
    batches = make_batches(cfg)
    cases = [case for batch in batches for case in batch]
    files = {
        cfg.questions_dir / f"batch-{n:03}.json": json.dumps(batch, ensure_ascii=False, indent=1)
        + "\n"
        for n, batch in enumerate(batches, 1)
    }
    for path, text in files.items():
        recorded = (cfg.reports_dir / path.name).exists()
        if recorded and (not path.exists() or path.read_text() != text):
            raise QuestionsError(
                f"{path.name} was recorded with other questions; undo the change, "
                "or use another folder"
            )
    cfg.questions_dir.mkdir(parents=True, exist_ok=True)
    for path, text in files.items():
        write_atomic(path, lambda tmp, text=text: tmp.write_text(text))
    sets = Counter(c["set"] for c in cases)
    kinds = Counter(c["category"] for c in cases)
    groups = Counter(map(kind_of, cases))
    say(
        f"{len(cases):,} questions in {len(files)} batches → {cfg.questions_dir}: "
        f"{sets['train']:,} to train on, {sets['val']:,} held out, "
        f"{kinds[NOT_FOUND]:,} about made-up names"
    )
    say("  " + ", ".join(f"{kind} {n}" for kind, n in sorted(groups.items())))
    say("  asked for: " + ", ".join(f"{kind} {n}" for kind, n in sorted(kinds.items())))
