"""Q&A pairs as training conversations (spec: instruction-tuning; design D2, D3, D5).

Each pair becomes one conversation in the chat format the tokenizer has markers for. Only the
answer and its end-of-turn marker count in the loss. Conversations are packed whole into the
model's windows; a window's tokens that do not count carry the `NOT_COUNTED` bit above the 16-bit
token id, so a pairs window travels through the mix like a text window (whose ids never have it).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pyarrow.parquet as pq
from tokenizers import Tokenizer

from dndllm.documents import QUIZ, rank
from dndllm.qa.check import normalise
from dndllm.tokenizer.train import EOT
from dndllm.training.config import TrainConfig, TrainingError
from dndllm.training.samples import IM_END

IM_START = "<|im_start|>"
NOT_COUNTED = 1 << 16  # token ids are below 2**16 (uint16 token files)
ID_BITS = NOT_COUNTED - 1
COLUMNS = ["id", "doc_id", "set", "system", "edition", "question", "answer"]


def system_line(system: str, edition: str) -> str:
    """The game system and edition a question is about, as the system turn says it."""
    if not edition:
        return system
    return f"{system} {'2014 and 2024' if edition == 'both' else edition}"


def prompt_text(system: str, edition: str, question: str) -> str:
    """The conversation up to where the assistant's answer starts: also what it is asked later."""
    return (
        f"{IM_START}system\n{system_line(system, edition)}{IM_END}\n"
        f"{IM_START}user\n{question}{IM_END}\n"
        f"{IM_START}assistant\n"
    )


@dataclass
class Conversation:
    ids: np.ndarray  # token ids
    counts: np.ndarray  # bool per token: counts in the loss (the answer and its end marker)


def conversations(tok: Tokenizer, pairs: Sequence[dict]) -> list[Conversation]:
    """Every pair as a tokenized conversation, in the same order. The closing `\n<|endoftext|>`
    is context only: it does not count, and answering stops at the end-of-turn marker."""
    prompts = [prompt_text(p["system"], p["edition"], p["question"]) for p in pairs]
    answers = [f"{p['answer']}{IM_END}" for p in pairs]
    tail = tok.encode(f"\n{EOT}", add_special_tokens=False).ids
    out = []
    for prompt, answer in zip(
        tok.encode_batch(prompts, add_special_tokens=False),
        tok.encode_batch(answers, add_special_tokens=False),
        strict=True,
    ):
        ids = [*prompt.ids, *answer.ids, *tail]
        counts = np.zeros(len(ids), dtype=bool)
        counts[len(prompt.ids) : len(prompt.ids) + len(answer.ids)] = True
        out.append(Conversation(np.array(ids, dtype=np.int32), counts))
    return out


def held_out_documents(seed: int, doc_ids: set[str], share: float) -> set[str]:
    """`share` of the documents (rounded), the same for the same seed. The hash has its own salt:
    the document builds rank by sha256(seed:id) and hold out the lowest, so the training documents
    left in a pairs file are the high ones under that hash (documents.rank)."""
    ranked = sorted(doc_ids, key=lambda doc_id: rank(seed, f"pairs-holdout:{doc_id}"))
    return set(ranked[: round(share * len(doc_ids))])


def _same(pair: dict) -> tuple[str, str]:
    """What makes two pairs the same: question and answer, compared as the Q&A build compares
    questions (normalised, case ignored)."""
    return normalise(pair["question"]).lower(), normalise(pair["answer"]).lower()


def load_pairs(cfg: TrainConfig) -> tuple[list[dict], list[dict], int]:
    """(training pairs, held-out pairs, training pairs left out as twins of held-out ones): whole
    documents are held out, chosen by the seed; a pair of another document with the same question
    and answer as a held-out pair (the same entity in another book) is not trained on either."""
    path = cfg.pairs
    try:
        rows = pq.read_table(path, columns=COLUMNS).to_pylist()
    except (OSError, ValueError) as exc:  # missing, unreadable or another file's columns
        raise TrainingError(f"pairs {path} cannot be read ({exc})") from exc
    if any(row["set"] == QUIZ for row in rows):
        raise TrainingError(f"pairs {path} holds quiz pairs: they are a test set, never trained on")
    if not rows:
        raise TrainingError(f"pairs {path} has no training pairs")
    held = held_out_documents(cfg.seed, {row["doc_id"] for row in rows}, cfg.pairs_holdout)
    if not held:
        raise TrainingError(
            f"pairs_holdout {cfg.pairs_holdout} holds out no document of {path}; raise it"
        )
    held_rows = [row for row in rows if row["doc_id"] in held]
    twins = {_same(row) for row in held_rows}
    others = [row for row in rows if row["doc_id"] not in held]
    train = [row for row in others if _same(row) not in twins]
    if not train:
        raise TrainingError(f"pairs {path} has no training pairs left after the hold-out")
    return train, held_rows, len(others) - len(train)


@dataclass(frozen=True)
class Packed:
    """Conversations packed whole into windows of `context + 1` tokens."""

    windows: np.ndarray  # (n, context + 1) token ids; `NOT_COUNTED` set outside the loss
    too_long: int  # conversations left out: longer than a window


def pack(convs: Sequence[Conversation], context: int, eos: int, seed: int) -> Packed:
    """Greedy, in an order drawn from the seed; a window's rest is padded with `eos` that does not
    count. No conversation is split over two windows."""
    size = context + 1
    windows: list[np.ndarray] = []
    current: list[np.ndarray] = []
    used = too_long = 0

    def close() -> None:
        window = np.full(size, eos | NOT_COUNTED, dtype=np.int32)
        window[:used] = np.concatenate(current)
        windows.append(window)

    for i in np.random.default_rng(seed).permutation(len(convs)):
        conv = convs[int(i)]
        if len(conv.ids) > size:
            too_long += 1
            continue
        if used + len(conv.ids) > size:
            close()
            current, used = [], 0
        current.append(np.where(conv.counts, conv.ids, conv.ids | NOT_COUNTED).astype(np.int32))
        used += len(conv.ids)
    if current:
        close()
    return Packed(np.stack(windows) if windows else np.zeros((0, size), np.int32), too_long)


@dataclass
class Pairs:
    """What a run with pairs trains on and scores (design D3, D5)."""

    train: Packed  # the training conversations: the `pairs` stream of the mix
    held: Packed  # the held-out conversations, scored at every validation
    held_rows: list[dict]  # the held-out pairs in a seeded order; the answer samples take the first
    train_pairs: int
    twins: int  # training pairs left out: the same question and answer as a held-out pair
    held_by_system: dict[str, int]  # held-out pairs of every system in the file; may be 0

    @property
    def too_long(self) -> int:
        return self.train.too_long + self.held.too_long


def open_pairs(cfg: TrainConfig, tok: Tokenizer) -> Pairs:
    train_rows, held_rows, twins = load_pairs(cfg)
    eos, context = tok.token_to_id(EOT), cfg.model.context
    order = np.random.default_rng(cfg.seed).permutation(len(held_rows))
    held_rows = [held_rows[int(i)] for i in order]
    held = Counter(row["system"] for row in held_rows)
    systems = {row["system"] for row in [*train_rows, *held_rows]}
    packed = {
        name: pack(conversations(tok, rows), context, eos, cfg.seed)
        for name, rows in (("training", train_rows), ("held-out", held_rows))
    }
    for name, done in packed.items():
        if not len(done.windows):
            raise TrainingError(
                f"no {name} pair fits a window of {context + 1:,} tokens "
                f"({done.too_long:,} are longer)"
            )
    return Pairs(
        train=packed["training"],
        held=packed["held-out"],
        held_rows=held_rows,
        train_pairs=len(train_rows),
        twins=twins,
        held_by_system={system: held[system] for system in systems},
    )
