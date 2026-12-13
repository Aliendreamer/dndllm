"""5etools markup → plain text (design D4: inline tags, D5: entry types).

General rules only, never per-source edits. A tag or entry type not covered here keeps whatever
plain text it has and leaves a warning (`tag:<name>` or `entry:<type>`) for the build report.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from functools import partial

from dndllm.fivetools.blocks import EXPANDERS, Refs, fill_amounts

_TAG = re.compile(r"\{@(\w+)(?:\s([^{}]*))?\}")

# `{@tag name|source|display}`: the display text, when given, is the third field.
REF_TAGS = frozenset(
    {
        "action", "background", "boon", "card", "charoption", "class", "condition", "creature",
        "creatureFluff", "cult", "deck", "deity", "disease", "facility", "feat", "hazard",
        "item", "itemMastery", "itemProperty", "language", "legroup", "object", "optfeature",
        "psionic", "race", "recipe", "reward", "sense", "skill", "spell", "status", "table",
        "trap", "variantrule", "vehicle", "vehupgrade",
    }
)  # fmt: skip
# Tags whose readable text is the first field (styling, links, cross-references).
FIRST_TAGS = frozenset(
    {
        "5etools", "5etoolsAudio", "5etoolsImg", "adventure", "area", "b", "bold", "book",
        "classFeature", "code", "coinflip", "color", "comic", "comicH1", "comicH2", "comicH3",
        "comicH4", "comicNote", "crochet", "damage", "filter", "font", "footnote", "help",
        "highlight", "homebrew", "i", "italic", "kbd", "link", "loader", "note", "quickref",
        "s", "strike", "style", "sub", "subclass", "subclassFeature", "sup", "tip", "u",
        "underline",
    }
)  # fmt: skip
FIXED = {
    "h": "Hit: ",
    "hom": "Hit or Miss: ",
    "actSaveFail": "Failure:",
    "actSaveSuccess": "Success:",
    "actSaveSuccessOrFail": "Failure or Success:",
    "actTrigger": "Trigger:",
    "actResponse": "Response:",
}
ATK = {
    "mw": "Melee Weapon Attack:",
    "rw": "Ranged Weapon Attack:",
    "mw,rw": "Melee or Ranged Weapon Attack:",
    "ms": "Melee Spell Attack:",
    "rs": "Ranged Spell Attack:",
    "ms,rs": "Melee or Ranged Spell Attack:",
}
ATKR = {
    "m": "Melee Attack Roll:",
    "r": "Ranged Attack Roll:",
    "m,r": "Melee or Ranged Attack Roll:",
}
ABILITIES = {
    "str": "Strength",
    "dex": "Dexterity",
    "con": "Constitution",
    "int": "Intelligence",
    "wis": "Wisdom",
    "cha": "Charisma",
}


def _signed(value: str) -> str:
    value = value.strip()
    return value if value.startswith(("+", "-")) else f"+{value}"


def _tag(name: str, body: str, warnings: set[str]) -> str:
    parts = body.split("|")
    first = parts[0]
    second = parts[1] if len(parts) > 1 and parts[1] else ""
    if name in FIXED:
        return FIXED[name]
    if name in REF_TAGS:
        return parts[2] if len(parts) > 2 and parts[2] else first
    if name in FIRST_TAGS:
        return first
    if name == "dice":
        return second or first
    if name in ("hit", "d20"):
        return second or _signed(first)
    if name == "dc":  # the books never write "DC" before the tag: it prints it
        return second or f"DC {first}"
    if name == "chance":
        return second or f"{first} percent"
    if name in ("scaledice", "scaledamage"):
        return parts[-1]
    if name == "recharge":
        return f"(Recharge {first}–6)" if first and first != "6" else "(Recharge 6)"
    if name == "atk":
        return ATK.get(first, ATK["mw"])
    if name == "atkr":
        return ATKR.get(first, ATKR["m"])
    if name == "skillCheck":  # {@skillCheck sleight_of_hand 2}
        skill, _, bonus = first.rpartition(" ")
        return f"{skill.replace('_', ' ').title().replace(' Of ', ' of ')} {_signed(bonus)}"
    if name == "savingThrow":  # {@savingThrow con 3}
        ability, _, bonus = first.partition(" ")
        return f"{ABILITIES.get(ability, ability.title())} {_signed(bonus)}"
    if name == "ability":  # {@ability str 18|+4}
        ability, _, score = first.partition(" ")
        mod = f" ({second})" if second else ""
        return f"{ABILITIES.get(ability, ability.title())} {score}{mod}"
    if name == "unit":  # {@unit 2|egg|eggs}: amounts are filled in first
        if len(parts) < 3:
            return first
        return parts[1] if first.strip() == "1" else parts[2]
    if name == "actSave":
        return f"{ABILITIES.get(first, first.title())} Saving Throw:"
    warnings.add(f"tag:{name}")
    return first


def _replace(warnings: set[str], match: re.Match[str]) -> str:
    return _tag(match.group(1), match.group(2) or "", warnings)


def render_tags(text: str, warnings: set[str]) -> str:
    """Replace every `{@tag …}` (innermost first) with its plain text."""
    if "{@" not in text:
        return text
    replace = partial(_replace, warnings)
    changed = 1
    while changed:  # a replacement never contains braces, so each pass unwraps one nesting level
        text, changed = _TAG.subn(replace, text)
    if "{@" in text:
        warnings.add("tag:malformed")
        text = text.replace("{@", "{")
    return text


BLOCK_LABELS = {  # statblock `tag` → line label
    "creature": "Stat block",
    "variantrule": "Variant rule",
    "charoption": "Character option",
    "crochet": "Crochet pattern",
}
DROPPED = frozenset(
    {"image", "gallery", "hr", "hexColsOdd", "hexColsEven", "hexRowsOdd", "hexRowsEven"}
)
TITLED_TYPES = (
    "entries", "section", "inset", "insetReadaloud", "variant", "variantInner", "variantSub",
    "flowBlock",
)  # fmt: skip
ITEM_TYPES = ("item", "itemSub", "itemSpell")


def _attributes(entry: dict) -> str:
    return " or ".join(ABILITIES.get(a, a) for a in entry.get("attributes", []))


class Renderer:
    """Renders entries to lines; collects warnings for one document."""

    def __init__(self, refs: Refs | None = None) -> None:
        self.refs = refs  # pointed-to recipes, crochet patterns and decks (None: one line each)
        self.warnings: set[str] = set()

    def text(self, value: object) -> str:
        return render_tags(str(value), self.warnings).strip()

    def lines(self, entry: object) -> list[str]:
        if entry is None:
            return []
        if isinstance(entry, list):
            return [line for e in entry for line in self.lines(e)]
        if not isinstance(entry, dict):
            line = self.text(entry)  # text, numbers and the like
            return [line] if line else []
        kind = entry.get("type", "entries")
        if kind in DROPPED:
            return []
        handler = self._BY_TYPE.get(kind)
        if handler is None:
            self.warnings.add(f"entry:{kind}")
            return self._titled(entry)
        return handler(self, entry)

    def _children(self, entry: dict) -> list[str]:
        out = []
        for key in ("entries", "entry", "items"):
            if key in entry:
                out += self.lines(entry[key])
        return out

    def _titled(self, entry: dict) -> list[str]:
        name = self.text(entry["name"]) if entry.get("name") else ""
        return ([name] if name else []) + self._children(entry)

    def _inline(self, entry: dict) -> list[str]:
        joined = " ".join(self.lines(entry.get("entries", [])))
        return [joined] if joined else []

    def item(self, entry: dict) -> str:
        """ "name. text" on one line (no added full stop after a name ending in punctuation)."""
        name = self.text(entry.get("name", ""))
        body = " ".join(self._children(entry))
        if name and body:
            return f"{name}{'' if name.endswith(('.', ':', '?', '!')) else '.'} {body}"
        return name or body

    def _list(self, entry: dict, depth: int) -> list[str]:
        pad = "  " * depth
        out = []
        for item in entry.get("items", []):
            if isinstance(item, dict) and item.get("type") == "list":
                out += self._list(item, depth + 1)
                continue
            if isinstance(item, dict) and item.get("type") in ITEM_TYPES:
                text = self.item(item)
            else:
                text = " ".join(self.lines(item))
            if text:
                out.append(f"{pad}- {text}")
        return out

    def _cell(self, cell: object) -> str:
        kind = cell.get("type") if isinstance(cell, dict) else None
        if kind == "dice":  # class tables: {"toRoll": [{"number": 3, "faces": 6}]}
            return " + ".join(f"{d['number']}d{d['faces']}" for d in cell.get("toRoll", []))
        if kind in ("bonus", "bonusSpeed"):
            value = int(cell.get("value", 0))
            if kind == "bonus":
                return f"{value:+d}"
            return f"{value:+d} ft." if value else "—"  # the books print no speed bonus as —
        if kind == "cell":
            roll = cell.get("roll")
            if roll:
                if "exact" in roll:
                    return str(roll["exact"])
                return f"{roll.get('min', '')}–{roll.get('max', '')}"
            return " ".join(self.lines(cell.get("entry", "")))
        return " ".join(self.lines(cell))

    def _table(self, entry: dict) -> list[str]:
        out = []
        if entry.get("caption"):
            out.append(self.text(entry["caption"]))
        if entry.get("colLabels"):
            out.append(" | ".join(self.text(c) for c in entry["colLabels"]))
        for row in entry.get("rows", []):
            cells = row.get("row", []) if isinstance(row, dict) else row
            out.append(" | ".join(self._cell(c) for c in cells))
        for footnote in entry.get("footnotes", []):
            out += self.lines(footnote)
        return out

    def _table_group(self, entry: dict) -> list[str]:
        name = [self.text(entry["name"])] if entry.get("name") else []
        return name + self.lines(entry.get("tables", []))

    def _quote(self, entry: dict) -> list[str]:
        out = self.lines(entry.get("entries", []))
        by = self.text(entry.get("by", ""))
        source = self.text(entry.get("from", ""))
        if by or source:
            out.append("— " + ", ".join(p for p in (by, source) if p))
        return out

    def _ingredient(self, entry: dict) -> list[str]:
        line = self.text(fill_amounts(str(entry.get("entry", "")), entry))
        return [line] if line else []

    def _statblock(self, entry: dict) -> list[str]:
        """An embedded reference: a line with its kind and name, then the full text of a recipe,
        crochet pattern or deck (design D5a); other kinds have their full text elsewhere."""
        kind = entry.get("tag", "creature")
        label = BLOCK_LABELS.get(kind, kind.capitalize())
        name = entry.get("displayName") or entry.get("name") or kind
        lines = [f"{label}: {self.text(name)}"]
        if self.refs is None or kind not in EXPANDERS:
            return lines
        found = self.refs.find(kind, entry.get("name"), entry.get("source"))
        if found is None:
            self.warnings.add(f"ref:{kind}")
            return lines
        name = entry.get("displayName") or found.get("name") or name  # the entry's own spelling
        return [f"{label}: {self.text(name)}", *EXPANDERS[kind](self, found)]

    def _spellcasting(self, entry: dict) -> list[str]:
        out = self._titled({"name": entry.get("name", "")})
        out += self.lines(entry.get("headerEntries", []))
        for spell in entry.get("will", []):
            out.append(f"At will: {self.text(spell)}")
        for times, spells in entry.get("daily", {}).items():  # "1": 1/day; "1e": 1/day each
            each = " each" if times.endswith("e") else ""
            names = ", ".join(self.text(s) for s in spells)
            out.append(f"{times.removesuffix('e')}/day{each}: {names}")
        for level, block in sorted(entry.get("spells", {}).items()):
            label = "Cantrips" if level == "0" else f"Level {level}"
            slots = f" ({block['slots']} slots)" if block.get("slots") else ""
            out.append(
                f"{label}{slots}: {', '.join(self.text(s) for s in block.get('spells', []))}"
            )
        out += self.lines(entry.get("footerEntries", []))
        return out

    def _ability_formula(self, entry: dict, formula: str) -> list[str]:
        name = self.text(entry.get("name", ""))
        return [f"{name} {formula} + your {_attributes(entry)} modifier"]

    def _ability_generic(self, entry: dict) -> list[str]:
        name = self.text(entry.get("name", ""))
        text = self.text(entry.get("text", ""))
        return [f"{name} = {text}" if name else text]

    _BY_TYPE: dict[str, Callable[[Renderer, dict], list[str]]] = {
        **dict.fromkeys(TITLED_TYPES, _titled),
        **dict.fromkeys(ITEM_TYPES, lambda self, e: [self.item(e)]),
        "inline": _inline,
        "inlineBlock": _inline,
        "list": lambda self, e: self._list(e, 0),
        "ingredient": _ingredient,
        "table": _table,
        "tableGroup": _table_group,
        "quote": _quote,
        "statblock": _statblock,
        "flowchart": lambda self, e: self.lines(e.get("blocks", [])),
        "spellcasting": _spellcasting,
        "abilityDc": lambda self, e: self._ability_formula(
            e, "save DC = 8 + your proficiency bonus"
        ),
        "abilityAttackMod": lambda self, e: self._ability_formula(
            e, "attack modifier = your proficiency bonus"
        ),
        "abilityGeneric": _ability_generic,
    }
