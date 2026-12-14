"""Template pairs for D&D stat facts (spec: Template pairs for stat facts; design D3).

A renderer turns one structured field (5etools shapes) into a `Fact`: a label, a display value
and the evidence that must appear in the document text. Evidence is a tuple of groups; every
group must match, and a group matches when any of its alternatives does (2014 and 2024 books
word some values differently). A shape a renderer doesn't know gives `None`: the field is
counted as unparsed, never guessed.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from dndllm import fact_match
from dndllm.qa.check import UNPARSED_FIELD, VALUE_NOT_IN_TEXT, contains, normalise

Evidence = tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Fact:
    field: str
    label: str
    value: str
    evidence: Evidence
    forms: tuple[tuple[str, str], ...] = ()  # (question, answer) wordings; default ones if empty


Renderer = Callable[[str, Any], Fact | None]
NO_FACT = Fact("", "", "", ())  # a filled field with nothing worth asking (a flag set to false)

SIZES = {"T": "Tiny", "S": "Small", "M": "Medium", "L": "Large", "H": "Huge", "G": "Gargantuan"}
_ALIGN = {"L": "lawful", "N": "neutral", "NX": "neutral", "NY": "neutral", "C": "chaotic"}
_ALIGN_2 = {"G": "good", "E": "evil", "N": "neutral", "NY": "neutral"}
ABILITIES = {
    "str": "Strength",
    "dex": "Dexterity",
    "con": "Constitution",
    "int": "Intelligence",
    "wis": "Wisdom",
    "cha": "Charisma",
}


def int_value(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _join(words: list[str], last: str = "and") -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} {last} {words[-1]}"


def _simple(label: str) -> Renderer:
    """A field holding plain text or a number, shown as it is."""

    def render(field: str, value: Any) -> Fact | None:
        if isinstance(value, bool) or not isinstance(value, str | int) or value == "":
            return None
        return Fact(field, label, str(value), ((str(value),),))

    return render


# ---- Monster ---------------------------------------------------------------------------------


def _cr(field: str, value: Any) -> Fact | None:
    if isinstance(value, dict):
        value = value.get("cr")
    return _simple("challenge rating")(field, value)


def _ac(field: str, value: Any) -> Fact | None:
    first = value[0] if isinstance(value, list) and value else None
    ac = int_value(first.get("ac") if isinstance(first, dict) else first)
    return None if ac is None else Fact(field, "Armor Class", str(ac), ((str(ac),),))


def _hp(field: str, value: Any) -> Fact | None:
    if not isinstance(value, dict) or int_value(value.get("average")) is None:
        return None
    average, formula = value["average"], value.get("formula")
    if not isinstance(formula, str) or not formula:
        return Fact(field, "hit points", str(average), ((str(average),),))
    return Fact(
        field,
        "hit points",
        f"{average} ({formula})",
        ((str(average),), (formula.replace(" ", ""),)),
    )


def _size(field: str, value: Any) -> Fact | None:
    if not isinstance(value, list) or not value or any(s not in SIZES for s in value):
        return None
    words = [SIZES[s] for s in value]
    return Fact(field, "size", _join(words, "or"), tuple((w,) for w in words))


def _type(field: str, value: Any) -> Fact | None:
    if isinstance(value, dict):
        value = value.get("type")
    if not isinstance(value, str) or not value:
        return None
    return Fact(field, "creature type", value, ((value,),))


def alignment_words(value: Any) -> str | None:
    if not isinstance(value, list) or not 1 <= len(value) <= 2:
        return None
    if not all(isinstance(v, str) for v in value):  # alignments with chances: [{...}, {...}]
        return None
    if value == ["U"]:
        return "unaligned"
    if value == ["A"]:
        return "any alignment"
    if len(value) == 1:
        return "neutral" if value[0] == "N" else None
    first, second = _ALIGN.get(value[0]), _ALIGN_2.get(value[1])
    if not first or not second:
        return None
    return "neutral" if first == second == "neutral" else f"{first} {second}"


def _alignment(field: str, value: Any) -> Fact | None:
    words = alignment_words(value)
    if words is None:
        return None
    # God entries write the short form ("Alignment: NE")
    short = "".join(value) if len(value) == 2 and all(len(v) == 1 for v in value) else None
    return Fact(field, "alignment", words, ((words, short) if short else (words,),))


def speed_parts(value: Any) -> list[tuple[str, int]] | None:
    """(mode, feet) for each movement mode with a number; `walk` first."""
    if int_value(value) is not None:
        return [("walk", value)]
    if not isinstance(value, dict):
        return None
    parts = []
    for mode in ("walk", "burrow", "climb", "fly", "swim"):
        raw = value.get(mode)
        feet = int_value(raw.get("number") if isinstance(raw, dict) else raw)
        if feet is not None:
            parts.append((mode, feet))
    return parts or None


def _speed(field: str, value: Any) -> Fact | None:
    parts = speed_parts(value)
    if parts is None:
        return None
    shown = [f"{feet} feet" if mode == "walk" else f"{mode} {feet} feet" for mode, feet in parts]
    return Fact(field, "speed", ", ".join(shown), tuple((str(feet),) for _, feet in parts))


def _ability(name: str) -> Renderer:
    def render(field: str, value: Any) -> Fact | None:
        score = int_value(value)
        return None if score is None else Fact(field, f"{name} score", str(score), ((str(score),),))

    return render


_MONSTER: dict[str, Renderer] = {
    "cr": _cr,
    "ac": _ac,
    "hp": _hp,
    "size": _size,
    "type": _type,
    "alignment": _alignment,
    "speed": _speed,
    **{key: _ability(name) for key, name in ABILITIES.items()},
}

# ---- Spell -----------------------------------------------------------------------------------

SCHOOLS = {
    "A": "Abjuration",
    "C": "Conjuration",
    "D": "Divination",
    "E": "Enchantment",
    "V": "Evocation",
    "I": "Illusion",
    "N": "Necromancy",
    "T": "Transmutation",
}
TIME_UNITS = {"action": "action", "bonus": "bonus action", "reaction": "reaction"}


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def plural(n: int, unit: str) -> str:
    return f"{n} {unit}" if n == 1 else f"{n} {unit}s"


def _level(field: str, value: Any) -> Fact | None:
    level = int_value(value)
    if level is None or not 0 <= level <= 9:
        return None
    if level == 0:
        return Fact(field, "spell level", "cantrip", (("cantrip",),))
    th = ordinal(level)
    return Fact(
        field, "spell level", f"level {level}", ((f"level {level}", f"{th} level", f"{th}-level"),)
    )


def _school(field: str, value: Any) -> Fact | None:
    school = SCHOOLS.get(value) if isinstance(value, str) else None
    return None if school is None else Fact(field, "school of magic", school, ((school,),))


def _time(field: str, value: Any) -> Fact | None:
    first = value[0] if isinstance(value, list) and value else None
    if not isinstance(first, dict):
        return None
    n, unit = int_value(first.get("number")), first.get("unit")
    if n is None or not isinstance(unit, str):
        return None
    if unit in TIME_UNITS:
        if n != 1:
            return None
        words = TIME_UNITS[unit]
        return Fact(field, "casting time", f"1 {words}", ((f"1 {words}", words),))
    if unit in ("minute", "hour"):
        shown = plural(n, unit)
        return Fact(field, "casting time", shown, ((f"{n} {unit}", shown),))
    return None


def _distance(distance: Any) -> tuple[str, tuple[str, ...]] | None:
    if not isinstance(distance, dict):
        return None
    kind, n = distance.get("type"), int_value(distance.get("amount"))
    if kind in ("self", "touch", "sight", "unlimited"):
        return kind.capitalize(), (kind,)
    if kind == "feet" and n is not None:
        return f"{n} feet", (f"{n} feet", f"{n} ft")
    if kind == "miles" and n is not None:
        shown = plural(n, "mile")
        return shown, (f"{n} mile", shown)
    return None


def _range(field: str, value: Any) -> Fact | None:
    if not isinstance(value, dict) or value.get("type") != "point":
        return None
    found = _distance(value.get("distance"))
    return None if found is None else Fact(field, "range", found[0], (found[1],))


def _components(field: str, value: Any) -> Fact | None:
    if not isinstance(value, dict):
        return None
    codes = [c.upper() for c in ("v", "s", "m") if value.get(c)]
    if not codes:
        return None
    material = value.get("m")
    if isinstance(material, dict):
        material = material.get("text")
    shown = ", ".join(codes)
    evidence: list[tuple[str, ...]] = [(shown,)]
    if isinstance(material, str) and material:
        evidence.append((material,))
        shown = f"{shown} ({material})"
    return Fact(field, "components", shown, tuple(evidence))


def _duration(field: str, value: Any) -> Fact | None:
    first = value[0] if isinstance(value, list) and value else None
    if not isinstance(first, dict):
        return None
    if first.get("type") == "instant":
        return Fact(field, "duration", "Instantaneous", (("Instantaneous",),))
    timed = first.get("duration")
    if first.get("type") != "timed" or not isinstance(timed, dict):
        return None
    n, unit = int_value(timed.get("amount")), timed.get("type")
    if n is None or unit not in ("round", "minute", "hour", "day"):
        return None
    shown = plural(n, unit)
    evidence: tuple[tuple[str, ...], ...] = ((f"{n} {unit}", shown),)
    if first.get("concentration"):
        return Fact(
            field, "duration", f"Concentration, up to {shown}", (("concentration",), *evidence)
        )
    return Fact(field, "duration", shown, evidence)


def _names(label: str, last: str = "and") -> Renderer:
    """A list of names, all of which must appear in the text."""

    def render(field: str, value: Any) -> Fact | None:
        if (
            not isinstance(value, list)
            or not value
            or not all(isinstance(v, str) and v for v in value)
        ):
            return None
        return Fact(field, label, _join(value, last), tuple((v,) for v in value))

    return render


def _flag(label: str, word: str, forms: tuple[tuple[str, str], ...]) -> Renderer:
    """A yes/no field: only a set flag is a fact worth asking."""

    def render(field: str, value: Any) -> Fact | None:
        if value is True:
            return Fact(field, label, "yes", ((word,),), forms)
        return NO_FACT if value is False else None

    return render


_SPELL: dict[str, Renderer] = {
    "level": _level,
    "school": _school,
    "time": _time,
    "range": _range,
    "components": _components,
    "duration": _duration,
    "ritual": _flag(
        "ritual",
        "ritual",
        (
            ("Can {name} be cast as a ritual?", "Yes, {name} can be cast as a ritual."),
            ("Is {name} a ritual spell?", "Yes, {name} has the ritual tag."),
        ),
    ),
    "concentration": _flag(
        "concentration",
        "concentration",
        (
            ("Does {name} require concentration?", "Yes, {name} requires concentration."),
            (
                "Do you have to concentrate to keep {name} going?",
                "Yes, {name} needs concentration.",
            ),
        ),
    ),
    "classes": _names("classes"),
}

# ---- other entity types ----------------------------------------------------------------------

DAMAGE_TYPES = {
    "A": "acid",
    "B": "bludgeoning",
    "C": "cold",
    "F": "fire",
    "O": "force",
    "L": "lightning",
    "N": "necrotic",
    "P": "piercing",
    "I": "poison",
    "Y": "psychic",
    "R": "radiant",
    "S": "slashing",
    "T": "thunder",
}
PROPERTIES = {
    "A": "ammunition",
    "AF": "ammunition",
    "BF": "burst fire",
    "F": "finesse",
    "H": "heavy",
    "L": "light",
    "LD": "loading",
    "R": "reach",
    "RLD": "reload",
    "S": "special",
    "T": "thrown",
    "2H": "two-handed",
    "V": "versatile",
}
ARMOR_TYPES = {"LA": "light", "MA": "medium", "HA": "heavy", "S": "shield"}
NO_RARITY = {"none", "unknown", "unknown (magic)", "varies", ""}
_COINS = (("gp", 100), ("sp", 10), ("cp", 1))


def _code(label: str, names: dict[str, str]) -> Renderer:
    def render(field: str, value: Any) -> Fact | None:
        word = names.get(value) if isinstance(value, str) else None
        return None if word is None else Fact(field, label, word, ((word,),))

    return render


def _rarity(field: str, value: Any) -> Fact | None:
    if not isinstance(value, str) or not value or value.lower() in NO_RARITY:
        return None
    return Fact(field, "rarity", value, ((value,),))


_ATTUNE_FORMS = (
    ("Does {name} require attunement?", "Yes, {name} requires attunement{detail}."),
    ("Do you have to attune to {name} to use it?", "Yes, you must attune to {name}{detail}."),
)


def _attunement(field: str, value: Any) -> Fact | None:
    if value is True:
        return Fact(field, "attunement", "yes", (("attunement",),), _ATTUNE_FORMS)
    if isinstance(value, str) and value:
        return Fact(
            field, "attunement", f"yes, {value}", ((f"attunement {value}",),), _ATTUNE_FORMS
        )
    return NO_FACT if value is False else None


def _feet(label: str) -> Renderer:
    def render(field: str, value: Any) -> Fact | None:
        n = int_value(value)
        return None if n is None else Fact(field, label, f"{n} feet", ((f"{n} feet", f"{n} ft"),))

    return render


def _weight(field: str, value: Any) -> Fact | None:
    if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
        return None
    return Fact(field, "weight", f"{value:g} lb.", ((f"{value:g} lb", f"{value:g}lb"),))


def price_coins(value: Any) -> tuple[int, str] | None:
    """A price in copper pieces as (count, coin) in the largest coin that divides it."""
    cp = int_value(value)
    if cp is None or cp <= 0:
        return None
    return next((cp // size, unit) for unit, size in _COINS if cp % size == 0)


def _price(field: str, value: Any) -> Fact | None:
    coins = price_coins(value)
    if coins is None:
        return None
    n, unit = coins
    shown = f"{n:,} {unit}"
    alternatives = (shown,) if n < 1000 else (shown, f"{n} {unit}")
    return Fact(field, "price", shown, (alternatives,))


def _properties(field: str, value: Any) -> Fact | None:
    if not isinstance(value, list) or not value:
        return None
    words: list[str] = []
    for code in value:
        word = PROPERTIES.get(code.split("|")[0]) if isinstance(code, str) else None
        if word is None:
            return None
        if word not in words:
            words.append(word)
    return Fact(field, "properties", _join(words), tuple((w,) for w in words))


def _weapon_range(field: str, value: Any) -> Fact | None:
    if not isinstance(value, str) or "/" not in value:
        return None
    return Fact(field, "range", f"{value} feet", ((value,),))


def _armor_type(field: str, value: Any) -> Fact | None:
    kind = ARMOR_TYPES.get(value) if isinstance(value, str) else None
    if kind is None:
        return None
    return Fact(field, "armor type", "shield" if kind == "shield" else f"{kind} armor", ((kind,),))


def _strength_needed(field: str, value: Any) -> Fact | None:
    score = value if isinstance(value, str) and value.isdigit() else None
    return (
        None if score is None else Fact(field, "Strength needed", f"Strength {score}", ((score,),))
    )


def _requirement(part: Any) -> tuple[str, list[tuple[str, ...]]] | None:
    """One prerequisite option: its words and the evidence they need."""
    if not isinstance(part, dict) or not part:
        return None
    words: list[str] = []
    evidence: list[tuple[str, ...]] = []
    for key, value in part.items():
        if key == "level" and int_value(value) is not None:
            words.append(f"level {value}")
            evidence.append((f"level {value}", f"{ordinal(value)} level"))
        elif key == "race" and isinstance(value, list):
            names = [r.get("name") for r in value if isinstance(r, dict)]
            if not names or not all(isinstance(n, str) and n for n in names):
                return None
            words.append(_join(names, "or"))
            evidence += [(n,) for n in names]
        elif key == "ability" and isinstance(value, list):
            for choice in value:
                if not isinstance(choice, dict):
                    return None
                for ability, score in choice.items():
                    if ability not in ABILITIES or int_value(score) is None:
                        return None
                    words.append(f"{ABILITIES[ability]} {score}")
                    evidence.append((f"{ABILITIES[ability]} {score}",))
        elif key == "other" and isinstance(value, str) and value:
            words.append(value)
            evidence.append((value,))
        elif key == "feat" and isinstance(value, list) and all(isinstance(f, str) for f in value):
            names = [f.split("|")[0] for f in value]
            words.append(_join(names, "or"))
            evidence += [(n,) for n in names]
        else:
            return None
    return " and ".join(words), evidence


def _prerequisite(field: str, value: Any) -> Fact | None:
    if not isinstance(value, list) or not value:
        return None
    options = [_requirement(part) for part in value]
    if any(o is None for o in options):
        return None
    shown = _join([words for words, _ in options], "or")
    return Fact(field, "prerequisite", shown, tuple(e for _, ev in options for e in ev))


def _skills(field: str, value: Any) -> Fact | None:
    first = value[0] if isinstance(value, list) and value else None
    if not isinstance(first, dict) or not first or any(v is not True for v in first.values()):
        return None
    names = [skill.title() for skill in first]
    return Fact(field, "skill proficiencies", _join(names), tuple((n,) for n in names))


def _dc(label: str) -> Renderer:
    def render(field: str, value: Any) -> Fact | None:
        n = int_value(value)
        return None if n is None else Fact(field, label, f"DC {n}", ((f"DC {n}",),))

    return render


RENDERERS: dict[str, dict[str, Renderer]] = {
    "Monster": _MONSTER,
    "Spell": _SPELL,
    "MagicItem": {"rarity": _rarity, "reqAttune": _attunement},
    "God": {
        "pantheon": _simple("pantheon"),
        "domains": _names("domains"),
        "alignment": _alignment,
        "province": _simple("province"),
        "symbol": _simple("holy symbol"),
    },
    "Race": {"size": _size, "speed": _speed, "darkvision": _feet("darkvision")},
    "Weapon": {
        "dmg1": _simple("damage"),
        "dmgType": _code("damage type", DAMAGE_TYPES),
        "weaponCategory": _simple("weapon category"),
        "property": _properties,
        "range": _weapon_range,
        "weight": _weight,
    },
    "Armor": {
        "ac": _simple("Armor Class"),
        "type": _armor_type,
        "stealth": _flag(
            "Stealth",
            "stealth",
            (
                (
                    "Does {name} hurt your Stealth?",
                    "Yes, wearing {name} gives disadvantage on Dexterity (Stealth) checks.",
                ),
                (
                    "Is it harder to sneak in {name}?",
                    "Yes, {name} imposes disadvantage on Stealth checks.",
                ),
            ),
        ),
        "strength": _strength_needed,
        "weight": _weight,
    },
    "Feat": {"prerequisite": _prerequisite},
    "Background": {"skillProficiencies": _skills},
    "Item": {"value": _price, "weight": _weight},
    "Trap": {"detectDc": _dc("DC to spot it"), "disarmDc": _dc("DC to disarm it")},
}


def facts(etype: str, fields: dict) -> tuple[list[Fact], list[str]]:
    """The entity's facts in field order, and the supported fields whose shape is unknown."""
    renderers = RENDERERS.get(etype, {})
    found: list[Fact] = []
    unparsed: list[str] = []
    for field, render in renderers.items():
        value = fields.get(field)
        if value in (None, "", [], {}):
            continue
        fact = render(field, value)
        if fact is NO_FACT:
            continue
        if fact is None:
            unparsed.append(field)
        else:
            found.append(fact)
    return found, unparsed


# ---- wordings and pairs ----------------------------------------------------------------------

# (question, answer) forms; fields: name, label, value, a (a/an before the label),
# detail ("yes, by X" -> " by X")
DEFAULT_FORMS = (
    ("What is the {label} of {name}?", "The {label} of {name} is {value}."),
    ("What {label} does {name} have?", "{name}'s {label} is {value}."),
    ("Tell me the {label} of {name}.", "{name} has {a} {label} of {value}."),
)
FORMS: dict[str, tuple[tuple[str, str], ...]] = {
    "Armor Class": (
        ("What is the Armor Class of {name}?", "{name} has an Armor Class of {value}."),
        ("How hard is {name} to hit?", "{name}'s Armor Class is {value}."),
        ("What AC does {name} have?", "The Armor Class of {name} is {value}."),
    ),
    "hit points": (
        ("How many hit points does {name} have?", "{name} has {value} hit points."),
        ("What are the hit points of {name}?", "The hit points of {name} are {value}."),
    ),
    "size": (
        ("How big is {name}?", "{name} is {value}."),
        ("What size is {name}?", "{name} is {value} in size."),
    ),
    "creature type": (
        ("What kind of creature is {name}?", "{name} is of the {value} creature type."),
        ("What is the creature type of {name}?", "The creature type of {name} is {value}."),
    ),
    "speed": (
        ("How fast is {name}?", "{name} has a speed of {value}."),
        ("What is the speed of {name}?", "The speed of {name} is {value}."),
    ),
    "components": (
        ("What components does {name} need?", "{name} needs the components {value}."),
        ("What are the components of {name}?", "The components of {name} are {value}."),
    ),
    "spell level": (
        ("What level is the spell {name}?", "{name} is a {value} spell."),
        ("What spell level is {name}?", "The spell {name} is {value}."),
    ),
    "school of magic": (
        ("What school of magic is {name}?", "{name} belongs to the {value} school of magic."),
        (
            "Which school does the spell {name} belong to?",
            "{name} is a spell of the {value} school.",
        ),
    ),
    "casting time": (
        ("How long does it take to cast {name}?", "Casting {name} takes {value}."),
        ("What is the casting time of {name}?", "The casting time of {name} is {value}."),
    ),
    "classes": (
        ("Which classes can cast {name}?", "{name} is on the spell list of {value}."),
        ("Who can learn the spell {name}?", "The spell {name} is available to {value}."),
    ),
    "domains": (
        ("What domains does {name} hold?", "The domains of {name} are {value}."),
        ("Which domains are associated with {name}?", "{name} is associated with {value}."),
    ),
    "holy symbol": (
        ("What is the holy symbol of {name}?", "The holy symbol of {name} is: {value}."),
        ("How is {name} symbolised?", "{name}'s symbol is: {value}."),
    ),
    "prerequisite": (
        ("What is the prerequisite for {name}?", "The prerequisite for {name} is {value}."),
        ("What do you need to take {name}?", "To take {name}, you need {value}."),
    ),
    "price": (
        ("How much does {name} cost?", "{name} costs {value}."),
        ("What is the price of {name}?", "The price of {name} is {value}."),
    ),
    "weight": (
        ("How much does {name} weigh?", "{name} weighs {value}"),
        ("What is the weight of {name}?", "The weight of {name} is {value}"),
    ),
}


def _pick(seed: int, pair_id: str, n: int) -> int:
    return int(hashlib.sha256(f"{seed}:{pair_id}".encode()).hexdigest(), 16) % n


def _sentence(text: str) -> str:
    text = text[:1].upper() + text[1:]
    return text if text.endswith((".", "?")) else f"{text}."


def _wording(fact: Fact, name: str, seed: int, pair_id: str) -> tuple[str, str]:
    forms = fact.forms or FORMS.get(fact.label) or DEFAULT_FORMS
    question, answer = forms[_pick(seed, pair_id, len(forms))]
    detail = fact.value.removeprefix("yes,") if fact.value.startswith("yes,") else ""
    a = "an" if fact.label[:1].lower() in "aeiou" else "a"
    values = {"name": name, "label": fact.label, "value": fact.value, "detail": detail, "a": a}
    return _sentence(question.format(**values)), _sentence(answer.format(**values))


def _stated(variant: str) -> bool:
    """Whether a variant can be asked of an answer: the matcher drops spaces, so a short code
    ("LE", "V") would be found inside any word; numbers keep their digit edges."""
    normal = fact_match.normalise(variant)
    return len(normal) > 2 or normal.isdigit()


def _expected(fact: Fact, question: str, answer: str) -> list[list[str]]:
    """The fact's evidence groups that its answer states and its question does not: what a model's
    answer must state (some groups only check the document, such as "concentration")."""
    said, asked = fact_match.normalise(answer), fact_match.normalise(question)
    groups = [[v for v in group if _stated(v)] for group in fact.evidence]
    return [
        group
        for group in groups
        if group and fact_match.any_match(group, said) and not fact_match.any_match(group, asked)
    ]


def template_pairs(doc: dict, fields: dict, seed: int) -> tuple[list[dict], Counter]:
    """One pair per fact whose evidence is in the document text; drops counted by reason."""
    found, unparsed = facts(doc["type"], fields)
    stats: Counter = Counter()
    if unparsed:
        stats[UNPARSED_FIELD] += len(unparsed)
    text = normalise(doc["text"])
    pairs: list[dict] = []
    for fact in found:
        if not all(any(contains(text, alt) for alt in group) for group in fact.evidence):
            stats[VALUE_NOT_IN_TEXT] += 1
            continue
        pair_id = f"{doc['id']}.t.{fact.field}"
        question, answer = _wording(fact, doc["name"], seed, pair_id)
        pairs.append(
            {
                "id": pair_id,
                "question": question,
                "answer": answer,
                "quote": "",
                "origin": "template",
                "style": "stat",
                "field": fact.field,
                "expected": _expected(fact, question, answer),
            }
        )
    return pairs, stats
