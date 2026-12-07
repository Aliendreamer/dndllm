"""What the model is asked (spec: Model-written pairs, Question shapes; design D4, D8, and
5etools-qa D2, D3).

Two prompts: the player prompt for most documents, and the adventure prompt for documents of
adventure books (book kind `adventure`, in any system). Each has its own version, part of the
reply cache's key: raise PROMPT_VERSION or ADVENTURE_PROMPT_VERSION whenever that prompt's wording
changes, and only its documents are asked again.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

PROMPT_VERSION = 4
ADVENTURE_PROMPT_VERSION = "adventure-3"

Shapes = dict[str, tuple[str, int]]  # name -> (the instruction, its share in percent)

# The shape of each question, with its share in percent. The shares follow the question styles of
# the assistant's own evaluation cases: mostly plain questions, then a player's own character, then
# situations and permissions.
SHAPES: Shapes = {
    "plain": ('A plain question starting with "What", "How", "Which", "Who" or "Where".', 50),
    "character": (
        'A player asking about their own character, starting with "My character" or "I".',
        25,
    ),
    "situation": ('A situation, starting with "What happens when" or "If".', 15),
    "permission": ('Whether something is allowed, starting with "Can I" or "Can a".', 10),
}

_SYSTEM = """\
You write question-and-answer pairs for training a tabletop role-playing game assistant.
Read the document the user sends and write exactly {count} about different facts in it.
Ask the way a player at the table would ask. Write the pairs in this order, each question in its \
shape:
{shapes}

Rules:
- Each question must make sense on its own: name its subject (the creature, spell, item, rule, \
place or person) instead of saying "it" or "this".
- Answer in one to three sentences, using only what the document says. Add nothing from outside \
it, and do not guess.
- Do not calculate: every number in the answer must be written in the document. Put no numbers \
in the question that the document does not have: do not make up a character's scores, hit \
points, levels or rolls.
- Set "quote" to the one sentence of the document that supports the answer, copied exactly, \
word for word.
- Keep game terms and bracketed tokens such as [1 action] exactly as the document writes them.
- Do not ask about page numbers, the book, or the document's first line (its heading).

Reply only with JSON: {{"pairs": [{{"question": "...", "answer": "...", "quote": "..."}}]}}"""


# Adventure documents: what a Dungeon Master preparing or running the adventure would ask.
ADVENTURE_SHAPES: Shapes = {
    "plain": (
        'A plain question starting with "Who", "What", "Where", "Which" or "How", naming the '
        "adventure.",
        40,
    ),
    "location": (
        "What the characters can find or meet at a named place or area of the adventure.",
        20,
    ),
    "situation": ('A situation, starting with "What happens if the characters".', 20),
    "running": (
        "How the Dungeon Master runs a scene, creature or event of the adventure, answered only "
        "from the document.",
        20,
    ),
}

_ADVENTURE_SYSTEM = """\
You write question-and-answer pairs for training an assistant that helps a Dungeon Master run \
published tabletop role-playing adventures.
The document the user sends is part of the adventure "{title}". Read it and write exactly \
{count} about different facts in it.
Ask the way a Dungeon Master preparing or running "{title}" would ask. Write the pairs in this \
order, each question in its shape:
{shapes}

Rules:
- Every question must contain the adventure's title, "{title}", written exactly like that.
- Each question must make sense on its own: name its subject (the place, area, person, creature, \
item or event) instead of saying "it" or "this". Name places, areas and people exactly as the \
document writes them, and only those the document names.
- Answer in one to three sentences, using only what the document says. Add nothing from outside \
it, and do not guess.
- Do not calculate, count or add up: every number in the answer, in digits or in words, must be \
written in the document. Put no numbers in the question that the document does not have.
- Set "quote" to the one sentence of the document that supports the answer, copied exactly, \
word for word.
- Keep game terms and bracketed tokens such as [1 action] exactly as the document writes them.
- Do not ask about page numbers or the document's first line (its heading).

Reply only with JSON: {{"pairs": [{{"question": "...", "answer": "...", "quote": "..."}}]}}"""


@dataclass(frozen=True)
class Prompt:
    version: int | str  # part of the reply cache's key
    count: int  # pairs asked for
    system: str
    title: str | None  # the adventure's title, which every question must contain; None: no check


def pair_count(tokens: int, *, per: int, low: int, high: int) -> int:
    """One pair per `per` tokens, at least `low` and at most `high`."""
    return max(low, min(high, round(tokens / per)))


def shapes_for(text: str, count: int, table: Shapes = SHAPES) -> list[str]:
    """The shape of each pair, drawn by the shares from the document text alone, so a stored
    reply (keyed by prompt version, model, count and text) always matches its prompt."""
    shapes = []
    for i in range(count):
        roll = int(hashlib.sha256(f"{i}:{text}".encode()).hexdigest(), 16) % 100
        for name, (_, share) in table.items():
            if roll < share:
                shapes.append(name)
                break
            roll -= share
    return shapes


def _fill(template: str, table: Shapes, count: int, text: str, **extra: str) -> str:
    shapes = shapes_for(text, count, table)
    lines = "\n".join(f"{i}. {table[s][0]}" for i, s in enumerate(shapes, 1))
    pairs = "1 pair" if count == 1 else f"{count} pairs"
    return template.format(count=pairs, shapes=lines, **extra)


def system_prompt(count: int, text: str) -> str:
    """The player prompt."""
    return _fill(_SYSTEM, SHAPES, count, text)


def prompt_for(doc: dict, count: int) -> Prompt:
    """The adventure prompt for a document of an adventure book, else the player prompt."""
    if doc["book_kind"] == "adventure":
        title = doc["book_title"]
        system = _fill(_ADVENTURE_SYSTEM, ADVENTURE_SHAPES, count, doc["text"], title=title)
        return Prompt(ADVENTURE_PROMPT_VERSION, count, system, title)
    return Prompt(PROMPT_VERSION, count, system_prompt(count, doc["text"]), None)
