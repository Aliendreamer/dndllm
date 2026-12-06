"""Full text for the recipes, crochet patterns and card decks a book points to (design D5a).

A book holds only a pointer (`{"type": "statblock", "tag": "recipe", "name": …, "source": …}`);
the entry itself is in `recipes.json`, `homecrafts.json` or `decks.json`. `Refs` looks them up and
the `*_lines` functions turn them into text lines with the document's `Renderer`.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dndllm.fivetools.render import Renderer

# kind (the pointer's `tag`) -> (data file, list key in it)
REF_FILES = {
    "recipe": ("recipes.json", "recipe"),
    "crochet": ("homecrafts.json", "crochetPattern"),
    "deck": ("decks.json", "deck"),
}
CARDS_FILE, CARDS_KEY = "decks.json", "card"

_AMOUNT = re.compile(r"\{=(amount\d+)(?:/(\w+))?\}")
_FRACTIONS = ((1 / 8, "⅛"), (1 / 4, "¼"), (1 / 3, "⅓"), (1 / 2, "½"), (2 / 3, "⅔"), (3 / 4, "¾"))
_WORDS = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
    "nineteen", "twenty",
)  # fmt: skip
_LEVELS = {"B": "beginner", "I": "intermediate", "A": "advanced"}
_SIZES = ("height", "width", "depth", "length")


def amount_text(value: float, flags: str = "") -> str:
    """A recipe amount as printed: `1½`, `⅔`; flag `x` spells whole numbers, `t` capitalizes."""
    whole = int(value)
    rest = value - whole
    if "x" in flags and rest == 0 and whole < len(_WORDS):
        text = _WORDS[whole]
    elif rest < 0.01:
        text = str(whole)
    else:
        sign = next((s for f, s in _FRACTIONS if abs(rest - f) < 0.04), None)
        text = f"{whole or ''}{sign}" if sign else f"{value:g}"
    return text[:1].upper() + text[1:] if "t" in flags else text


def fill_amounts(text: str, values: Mapping[str, object]) -> str:
    """Replace `{=amountN/flags}` with the entry's `amountN`; an unknown name is left as is."""

    def one(m: re.Match) -> str:
        value = values.get(m.group(1))
        if not isinstance(value, int | float):
            return m.group(0)
        return amount_text(float(value), m.group(2) or "")

    return _AMOUNT.sub(one, text)


def _key(*parts: object) -> tuple[str, ...]:
    return tuple(str(p or "").lower() for p in parts)


class Refs:
    """The pointed-to entries, by kind, name and source (case ignored), and the deck cards."""

    def __init__(self, files: Mapping[str, Mapping]) -> None:
        self._entries = {
            _key(kind, e.get("name"), e.get("source")): e
            for kind, (name, key) in REF_FILES.items()
            for e in files[name].get(key, [])
        }
        names = Counter((kind, name) for kind, name, _ in self._entries)
        self._by_name = {
            (kind, name): e
            for (kind, name, _), e in self._entries.items()
            if names[kind, name] == 1
        }
        self._cards = {
            _key(c.get("name"), c.get("set"), c.get("source")): c
            for c in files[CARDS_FILE].get(CARDS_KEY, [])
        }

    def find(self, kind: str, name: object, source: object) -> dict | None:
        """By kind, name and source; a pointer with no source matches a name only one entry has."""
        if source:
            return self._entries.get(_key(kind, name, source))
        return self._by_name.get(_key(kind, name))

    def card(self, uid: str, deck: Mapping) -> tuple[str, dict | None]:
        """A deck's card id is `name|set|source`; a missing set or source is the deck's own."""
        name, card_set, source = ([*uid.split("|"), "", ""])[:3]
        found = self._cards.get(_key(name, card_set or deck["name"], source or deck["source"]))
        return name, found


def _bullets(r: Renderer, items: object) -> list[str]:
    """One "- " line per item; a titled group keeps its title as a line of its own."""
    out = []
    for item in items if isinstance(items, list) else [items]:
        if isinstance(item, dict) and item.get("type") == "entries" and item.get("name"):
            out.append(r.text(item["name"]))
            out += _bullets(r, item.get("entries", []))
        else:
            out += [f"- {line}" for line in r.lines(item)]
    return out


def _headed(r: Renderer, title: str, items: object) -> list[str]:
    lines = r.lines(items)
    return [title, *lines] if lines else []


def recipe_lines(r: Renderer, recipe: Mapping) -> list[str]:
    out = []
    serving = []
    if recipe.get("makes"):
        serving.append(f"Makes {r.text(recipe['makes'])}.")
    if serves := recipe.get("serves"):
        count = serves.get("exact") or f"{serves.get('min')}–{serves.get('max')}"
        note = f" ({r.text(serves['note'])})" if serves.get("note") else ""
        serving.append(f"Serves {count}{note}.")
    if serving:
        out.append(" ".join(serving))
    out += ["Ingredients", *_bullets(r, recipe.get("ingredients", []))]
    if recipe.get("equipment"):
        out += ["Equipment", *_bullets(r, recipe["equipment"])]
    steps = recipe.get("instructions", [])
    if steps:
        out.append("Instructions")
        for n, step in enumerate(steps, 1):
            text = r.item(step) if isinstance(step, dict) else " ".join(r.lines(step))
            out.append(f"{n}. {text}")
    out += _headed(r, "Cook's notes", recipe.get("noteCook", []))
    return out


def _hooks(hooks: list) -> str:
    parts = []
    for hook in hooks:
        if isinstance(hook, dict):
            parts.append(f"{hook.get('name', '')}: {_hooks(hook.get('hooks', []))}")
        else:
            parts.append(f"{hook:g} mm")
    return "; ".join(parts)


def crochet_lines(r: Renderer, pattern: Mapping) -> list[str]:
    out = []
    designers = pattern.get("designers", [])
    if designers:
        label = "Designers" if len(designers) > 1 else "Designer"
        out.append(f"{label}: {', '.join(r.text(d) for d in designers)}")
    level = _LEVELS.get(pattern.get("level", ""), pattern.get("level", ""))
    kind = pattern.get("patternType", "")
    if level or kind:
        out.append(
            " ".join(
                p for p in (level and f"Skill level: {level}.", kind and f"Type: {kind}.") if p
            )
        )
    for size in pattern.get("size", []):
        named = f" ({r.text(size['name'])})" if size.get("name") else ""
        dims = ", ".join(f"{k} {r.text(size[k]['entry'])}" for k in _SIZES if k in size)
        out.append(f"Size{named}: {dims}")
    out += r.lines(pattern.get("sizeNote", []))
    out += _headed(r, "Yarn", pattern.get("yarn", []))
    if pattern.get("hooks"):
        out.append(f"Hook: {_hooks(pattern['hooks'])}")
    out += _headed(r, "Gauge", pattern.get("gauge", []))
    if pattern.get("notions"):
        out += ["Notions", *_bullets(r, pattern["notions"])]
    for title, key in (("Stitches", "stitches"), ("Abbreviations", "abbreviations")):
        out += _headed(r, title, pattern.get(key, []))
    out += _headed(r, "Notes", pattern.get("notes", []))
    out += _headed(r, "Instructions", pattern.get("instructions", []))
    out += _headed(r, "Finishing", pattern.get("finishing", []))
    return out


def deck_lines(r: Renderer, deck: Mapping) -> list[str]:
    out = r.lines(deck.get("entries", []))
    for ref in deck.get("cards", []):
        uid = ref.get("uid", "") if isinstance(ref, dict) else str(ref)
        name, card = r.refs.card(uid, deck)  # only reached with refs: see Renderer._statblock
        out.append(r.text(name))
        if card is None:
            r.warnings.add("ref:card")
        else:
            out += r.lines(card.get("entries", []))
    return out


EXPANDERS: dict[str, Callable[[Renderer, Mapping], list[str]]] = {
    "recipe": recipe_lines,
    "crochet": crochet_lines,
    "deck": deck_lines,
}
