"""What the model is asked (spec: Model-written pairs; design D4, D8).

Raise PROMPT_VERSION whenever the wording changes: it is part of the reply cache's key, so a
new prompt asks every document again.
"""

from __future__ import annotations

import hashlib

PROMPT_VERSION = 4

# The shape of each question, with its share in percent. The shares follow the question styles of
# the assistant's own evaluation cases: mostly plain questions, then a player's own character, then
# situations and permissions.
SHAPES: dict[str, tuple[str, int]] = {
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


def pair_count(tokens: int, *, per: int, low: int, high: int) -> int:
    """One pair per `per` tokens, at least `low` and at most `high`."""
    return max(low, min(high, round(tokens / per)))


def shapes_for(text: str, count: int) -> list[str]:
    """The shape of each pair, drawn by the shares from the document text alone, so a stored
    reply (keyed by prompt version, model, count and text) always matches its prompt."""
    shapes = []
    for i in range(count):
        roll = int(hashlib.sha256(f"{i}:{text}".encode()).hexdigest(), 16) % 100
        for name, (_, share) in SHAPES.items():
            if roll < share:
                shapes.append(name)
                break
            roll -= share
    return shapes


def system_prompt(count: int, text: str) -> str:
    lines = "\n".join(f"{i}. {SHAPES[s][0]}" for i, s in enumerate(shapes_for(text, count), 1))
    return _SYSTEM.format(count="1 pair" if count == 1 else f"{count} pairs", shapes=lines)
