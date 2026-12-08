"""Entries written as "a copy of another entry, with changes" (`_copy`), resolved to a full entry
(5etools-stat-blocks design D3).

A copy takes its base's fields (the base may itself be a copy), keeps its own fields over them,
and applies its `_mod` changes in order. Creature templates (`_templates`) and unknown change modes
are not resolved: a wrong resolution would give wrong stat facts.
"""

from __future__ import annotations

import copy as _deep
import re
from collections.abc import Callable
from typing import Any

TEMPLATE_COPY, UNKNOWN_CHANGE, MISSING_BASE = "template copy", "unknown change", "missing base"
REASONS = (TEMPLATE_COPY, UNKNOWN_CHANGE, MISSING_BASE)  # why a copy is not resolved

Lookup = dict[tuple[str, str], dict]  # (name, source) lowercased -> entry, of one kind

# a base's provenance, which a copy does not inherit (and entry fields do not keep)
PROVENANCE = {
    "page",
    "srd",
    "srd52",
    "basicRules",
    "basicRules2024",
    "otherSources",
    "additionalSources",
    "referenceSources",
    "reprintedAs",
    "hasToken",
    "hasFluff",
    "hasFluffImages",
    "legacy",
    "_versions",
}
# the fields whose text a `"*"` text replacement changes
_TEXT_FIELDS = (
    "trait",
    "action",
    "bonus",
    "reaction",
    "legendary",
    "mythic",
    "legendaryHeader",
    "mythicHeader",
    "actionHeader",
    "bonusHeader",
    "reactionHeader",
    "spellcasting",
    "variant",
    "entries",
)
_TAG = re.compile(r"(\{@[^{}]*\})")  # text inside a tag ({@spell fly}) is never replaced
_MAX_DEPTH = 10  # copies of copies; a longer chain is a loop


class _Unresolvable(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def resolve(entry: dict, lookup: Lookup) -> tuple[dict | None, str]:
    """The full entry, or None and the reason it cannot be resolved."""
    try:
        return _resolve(entry, lookup, 0), ""
    except _Unresolvable as exc:
        return None, exc.reason
    except (re.error, ValueError, TypeError, AttributeError, KeyError, IndexError):
        return None, UNKNOWN_CHANGE  # a change this data cannot take: never a guess


def _resolve(entry: dict, lookup: Lookup, depth: int) -> dict:
    spec = entry.get("_copy")
    if spec is None:
        return entry
    if spec.get("_templates"):
        raise _Unresolvable(TEMPLATE_COPY)
    base = lookup.get((str(spec.get("name", "")).lower(), str(spec.get("source", "")).lower()))
    if base is None or depth >= _MAX_DEPTH:
        raise _Unresolvable(MISSING_BASE)
    resolved = {
        k: _deep.deepcopy(v)
        for k, v in _resolve(base, lookup, depth + 1).items()
        if k not in PROVENANCE
    }
    resolved.update({k: _deep.deepcopy(v) for k, v in entry.items() if k != "_copy"})
    for field, changes in (spec.get("_mod") or {}).items():
        for change in changes if isinstance(changes, list) else [changes]:
            _apply(resolved, field, change)
    return resolved


def _apply(entry: dict, field: str, change: Any) -> None:
    if change == "remove":
        entry.pop(field, None)
        return
    if not isinstance(change, dict) or change.get("mode") not in _MODES:
        raise _Unresolvable(UNKNOWN_CHANGE)
    _MODES[change["mode"]](entry, field, change)


# ---- text ----------------------------------------------------------------------------------------


_JS_GROUP = re.compile(r"\$(\$|\d+)")


def _replace_text(entry: dict, field: str, change: dict) -> None:
    flags = re.I if "i" in change.get("flags", "") else 0
    pattern = re.compile(change["replace"], flags)
    with_ = change["with"]

    def replacement(m: re.Match) -> str:  # JavaScript's "$1" and "$$" in the replacement
        return _JS_GROUP.sub(lambda g: "$" if g[1] == "$" else (m[int(g[1])] or ""), with_)

    def sub(value: Any) -> Any:
        if isinstance(value, str):
            parts = _TAG.split(value)  # odd parts are tags
            return "".join(p if i % 2 else pattern.sub(replacement, p) for i, p in enumerate(parts))
        if isinstance(value, list):
            return [sub(v) for v in value]
        if isinstance(value, dict):  # item names stay: later changes find items by name
            return {k: v if k == "name" else sub(v) for k, v in value.items()}
        return value

    for name in _TEXT_FIELDS if field == "*" else (field,):
        if name in entry:
            entry[name] = sub(entry[name])


# ---- arrays --------------------------------------------------------------------------------------


def _items(change: dict, key: str = "items") -> list:
    items = change.get(key, [])
    return _deep.deepcopy(items if isinstance(items, list) else [items])


def _name(item: Any) -> Any:
    return item.get("name") if isinstance(item, dict) else item


def _index(array: list, target: Any) -> int:
    if isinstance(target, dict) and "index" in target:
        return int(target["index"])
    if isinstance(target, dict) and "regex" in target:
        pattern = re.compile(target["regex"], re.I if "i" in target.get("flags", "") else 0)
        found = [i for i, item in enumerate(array) if pattern.search(str(_name(item)))]
    else:
        found = [i for i, item in enumerate(array) if _name(item) == target]
    if not found:
        raise _Unresolvable(UNKNOWN_CHANGE)  # the change names an item the base lacks
    return found[0]


def _replace_arr(entry: dict, field: str, change: dict) -> None:
    array = entry.setdefault(field, [])
    i = _index(array, change["replace"])
    array[i : i + 1] = _items(change)


def _append_arr(entry: dict, field: str, change: dict) -> None:
    entry.setdefault(field, []).extend(_items(change))


def _prepend_arr(entry: dict, field: str, change: dict) -> None:
    entry[field] = _items(change) + entry.get(field, [])


def _insert_arr(entry: dict, field: str, change: dict) -> None:
    i = int(change["index"])
    array = entry.setdefault(field, [])
    array[i:i] = _items(change)


def _remove_arr(entry: dict, field: str, change: dict) -> None:
    array = entry.get(field, [])
    targets = _items(change, "names") or _items(change, "items")
    for target in targets:
        del array[_index(array, target)]
    if not array:
        entry.pop(field, None)


def _append_if_missing(entry: dict, field: str, change: dict) -> None:
    array = entry.setdefault(field, [])
    array.extend(item for item in _items(change) if item not in array)


def _set_prop(entry: dict, field: str, change: dict) -> None:
    *path, last = str(change["prop"]).split(".")
    target = entry if field == "_" else entry.setdefault(field, {})
    for key in path:
        target = target.setdefault(key, {})
    if change.get("value") is None:
        target.pop(last, None)
    else:
        target[last] = _deep.deepcopy(change["value"])


# ---- skills and spells ---------------------------------------------------------------------------

SKILL_ABILITIES = {
    "acrobatics": "dex",
    "animal handling": "wis",
    "arcana": "int",
    "athletics": "str",
    "deception": "cha",
    "history": "int",
    "insight": "wis",
    "intimidation": "cha",
    "investigation": "int",
    "medicine": "wis",
    "nature": "int",
    "perception": "wis",
    "performance": "cha",
    "persuasion": "cha",
    "religion": "int",
    "sleight of hand": "dex",
    "stealth": "dex",
    "survival": "wis",
}


def _cr_value(cr: Any) -> float:
    cr = cr.get("cr") if isinstance(cr, dict) else cr
    num, _, den = str(cr).partition("/")
    return int(num) / int(den) if den else float(num)


def proficiency_bonus(cr: Any) -> int:
    """+2 up to challenge 4, then +1 for every 4 challenge ratings."""
    return max(2, (int(_cr_value(cr)) + 7) // 4)


def _add_skills(entry: dict, field: str, change: dict) -> None:
    skills = entry.setdefault("skill", {})
    bonus = proficiency_bonus(entry.get("cr", 0))
    for skill, level in change["skills"].items():
        ability = SKILL_ABILITIES.get(skill)
        if ability is None:
            raise _Unresolvable(UNKNOWN_CHANGE)
        value = (int(entry.get(ability, 10)) - 10) // 2 + bonus * int(level)
        skills[skill] = f"{value:+d}"


def _caster(entry: dict) -> dict:
    casting = entry.get("spellcasting") or []
    if not casting:
        raise _Unresolvable(UNKNOWN_CHANGE)  # spell changes to a creature that casts none
    return casting[0]


def _add_spells(entry: dict, field: str, change: dict) -> None:
    cast = _caster(entry)
    for level, block in change.get("spells", {}).items():
        target = cast.setdefault("spells", {}).setdefault(level, {"spells": []})
        target["spells"].extend(block.get("spells", []))
        if "slots" in block:
            target["slots"] = block["slots"]
    if "will" in change:
        cast.setdefault("will", []).extend(change["will"])
    for times, spells in change.get("daily", {}).items():
        cast.setdefault("daily", {}).setdefault(times, []).extend(spells)


def _spell_lists(cast: dict, change: dict) -> list[tuple[list, Any]]:
    """(the caster's list, the change for it) for every list the change names."""
    lists = []
    for level, items in change.get("spells", {}).items():
        lists.append((cast.get("spells", {}).get(level, {}).get("spells", []), items))
    for times, items in change.get("daily", {}).items():
        lists.append((cast.get("daily", {}).get(times, []), items))
    if "will" in change:
        lists.append((cast.get("will", []), change["will"]))
    return lists


def _replace_spells(entry: dict, field: str, change: dict) -> None:
    for spells, replacements in _spell_lists(_caster(entry), change):
        for r in replacements:
            if r["replace"] not in spells:
                raise _Unresolvable(UNKNOWN_CHANGE)
            spells[spells.index(r["replace"])] = r["with"]


def _remove_spells(entry: dict, field: str, change: dict) -> None:
    for spells, names in _spell_lists(_caster(entry), change):
        spells[:] = [s for s in spells if s not in names]


_MODES: dict[str, Callable[[dict, str, dict], None]] = {
    "replaceTxt": _replace_text,
    "replaceArr": _replace_arr,
    "appendArr": _append_arr,
    "prependArr": _prepend_arr,
    "insertArr": _insert_arr,
    "removeArr": _remove_arr,
    "appendIfNotExistsArr": _append_if_missing,
    "setProp": _set_prop,
    "addSkills": _add_skills,
    "addSpells": _add_spells,
    "replaceSpells": _replace_spells,
    "removeSpells": _remove_spells,
}
