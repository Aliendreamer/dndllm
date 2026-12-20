"""Stricter than the app's matching rule: what an answer claims first (tool-choice design C1, C4).

`fact_match` passes a fact wherever it stands, also after a wrong one. Here the first number, or the
first word of a fixed list, must be a right one too. A contradiction further on is not seen.
"""

from __future__ import annotations

import re

from dndllm.fact_match import all_match

NOT_FOUND = "not-found"  # what a question about a made-up name asks

ENTITY_TOOLS = ("search_entities", "get_entity", "search_dnd")
FITTING = {
    "rules": ("ask_rules", "search_dnd"),
    "crafting": ("calculate_crafting",),
    "lists": ("list_entities",),
}

# what is asked → the unit its number must have, if it has one
NUMBERS = dict.fromkeys(("ac", "hp", "cr", "level", "str", "dex", "con", "int", "wis", "cha"), "")
NUMBERS |= {"speed": r"\s*-?(?:ft|feet|foot)", "weight": r"\s*(?:lb|pound)"}
NUMBERS |= {"value": r"\s*(?:[cseg]p|pp|copper|silver|electrum|gold|platinum)\b"}
NUMBER = r"(?<![\d/])(\d[\d,]*(?:/\d+)?)"

FIRST_WORDS = {
    "school": "abjuration conjuration divination enchantment evocation illusion necromancy "
    "transmutation",
    "size": "tiny small medium large huge gargantuan",
    "type": "aberration beast celestial construct dragon elemental fey fiend giant humanoid "
    "monstrosity ooze plant undead",
    "dmgType": "acid bludgeoning cold fire force lightning necrotic piercing poison psychic "
    "radiant slashing thunder",
    "rarity": "very_rare uncommon common rare legendary artifact",
    "alignment": "lawful_good lawful_neutral lawful_evil neutral_good neutral_evil chaotic_good "
    "chaotic_neutral chaotic_evil unaligned neutral",
}
WORDS = {
    asked: re.compile(r"\b(?:" + words.replace(" ", "|").replace("_", " ") + r")\b")
    for asked, words in FIRST_WORDS.items()
}

# Nothing an answer claims: quotes, editions, pages, dice, and what it denies.
NOISE = (
    re.compile(r"^\s*>.*$", re.M),
    re.compile(r"\[?\b20(?:14|24|25)\b\]?|\b5e\b|\b5th edition\b"),
    re.compile(r"\b(?:pages?|pp?\.)\s*\d+"),
    re.compile(r"\b\d+d\d+(?:\s*[+-]\s*\d+)?"),
    re.compile(r"(?:\bnot\b|n't\b)[^.,;:—–\n]*?(?=[.,;:—–\n]|\bbut\b|\binstead\b|$)"),
)
DENIED = re.compile(
    r"(?:\bnot|n't)\s(?:\w+\s){0,4}?"
    r"(?:find|found|return\w*|includ\w*|list\w*|provid\w*|appear\w*|exist\w*|match\w*|mention\w*)\b"
)


def kind_of(case: dict) -> str:
    """The kind of question a case is; `category` says what it asks for."""
    return case.get("group") or ("made-up" if case["category"] == NOT_FOUND else "facts")


def fits(asked: str, tool: str | None) -> bool:
    """Whether a question that asks for this is well begun with this tool."""
    return tool in FITTING.get(asked, ENTITY_TOOLS)


def _plain(text: str) -> str:
    return re.sub(r"[*_`]", "", text.replace("’", "'").replace("‘", "'")).lower()


def _numbers(text: str) -> list[str]:
    return [n.replace(",", "") for n in re.findall(NUMBER, text)]


def strict(asked: str, name: str, facts: list[list[str]], answer: str) -> bool:
    """`asked`: a fact's field, `not-found`, `rules`, …; `name`: the thing asked about, or ""."""
    if not all_match(facts, answer):
        return False
    text = _plain(answer)
    if asked == NOT_FOUND:
        start = " ".join(re.split(r"(?<=[.!?])\s+|\n+", text.strip())[:2])
        return all_match(facts, start) or DENIED.search(start) is not None
    if asked not in NUMBERS and asked not in WORDS:
        return True
    if name:
        text = text.replace(_plain(name), " ")
    for noise in NOISE:
        text = noise.sub(" ", text)
    right = " ; ".join(_plain(v) for fact in facts for v in fact)
    if asked in WORDS:
        wanted, first = set(WORDS[asked].findall(right)), WORDS[asked].search(text)
        return not wanted or first is None or first[0] in wanted
    wanted = set(_numbers(right)) or ({"0"} if "cantrip" in right else set())
    first = re.search(NUMBER + NUMBERS[asked], text)
    return not wanted or first is None or first[1].replace(",", "") in wanted
