"""5etools monsters, spells and items as plain text (5etools-stat-blocks design D4).

The lines use the books' and the canonical texts' words ("Armor Class 12", "Hit Points 13 (3d8)",
"3rd-level evocation"), and the same word tables as the Q&A templates, so a template finds the
value it asks about in the text.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dndllm.fivetools.render import Renderer
from dndllm.qa.templates import (
    ABILITIES,
    DAMAGE_TYPES,
    NO_RARITY,
    PROPERTIES,
    SCHOOLS,
    SIZES,
    TIME_UNITS,
    alignment_words,
    int_value,
    ordinal,
    plural,
    price_coins,
)

_SPEED_MODES = ("walk", "burrow", "climb", "fly", "swim")
_AREAS = {"cone", "line", "cube", "sphere", "radius", "hemisphere", "cylinder", "emanation"}
_AXES = {"L": "lawful", "C": "chaotic", "G": "good", "E": "evil"}

ItemTypes = dict[str, str]  # 5etools item type code ("HA") -> its name ("Heavy Armor")


def entry_text(kind: str, data: dict, item_types: ItemTypes) -> tuple[list[str], set[str]]:
    """The entry's lines and the rendering warnings."""
    r = Renderer()
    lines = _KINDS[kind](r, data, item_types)
    return [line for line in lines if line], r.warnings


def item_type(data: dict) -> str:
    """The 5etools item type code without its source ("HA|XPHB" -> "HA")."""
    return str(data.get("type", "")).split("|")[0]


def _signed(n: int) -> str:
    return f"{n:+d}"


# ---- monsters ------------------------------------------------------------------------------------


def _creature_type(value: Any) -> str:
    if isinstance(value, str):
        return value
    if not isinstance(value, dict):
        return ""
    base = value.get("type", "")
    if isinstance(base, dict):
        base = " or ".join(base.get("choose", []))
    if value.get("swarmSize"):
        base = f"swarm of {SIZES.get(value['swarmSize'], value['swarmSize'])} {base}s"
    tags = [
        f"{t.get('prefix', '')} {t.get('tag', '')}".strip() if isinstance(t, dict) else str(t)
        for t in value.get("tags", [])
    ]
    return f"{base} ({', '.join(tags)})" if tags else base


def _alignment(value: Any) -> str:
    if isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
        parts = [v.get("special") or alignment_words(v.get("alignment")) for v in value]
        return " or ".join(p for p in parts if p)
    if isinstance(value, list) and len(value) > 2:  # ["L", "NX", "C", "E"]: all but good
        missing = [a for a in ("L", "C", "G", "E") if a not in value]
        if len(missing) == 1:
            return f"any non-{_AXES[missing[0]]} alignment"
    return alignment_words(value) or ""


def _first_line(r: Renderer, m: dict) -> str:
    size = " or ".join(SIZES.get(s, s) for s in m.get("size", []))
    words = " ".join(p for p in (size, r.text(_creature_type(m.get("type")))) if p)
    alignment = _alignment(m.get("alignment"))
    return f"{words}, {alignment}" if alignment else words


def _armor_class(r: Renderer, value: Any) -> str:
    parts = []
    for ac in value if isinstance(value, list) else [value]:
        if isinstance(ac, dict):
            if "special" in ac:
                parts.append(r.text(ac["special"]))
                continue
            text = str(ac.get("ac", ""))
            if ac.get("from"):
                text += f" ({', '.join(r.text(f) for f in ac['from'])})"
            if ac.get("condition"):
                text += f" {r.text(ac['condition'])}"
            parts.append(text)
        else:
            parts.append(str(ac))
    return ", ".join(parts)


def _hit_points(r: Renderer, value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    if "special" in value:
        return r.text(value["special"])
    formula = value.get("formula")
    return f"{value.get('average')} ({formula})" if formula else str(value.get("average", ""))


def _speed(r: Renderer, value: Any) -> str:
    if int_value(value) is not None:
        return f"{value} ft."
    if not isinstance(value, dict):
        return ""
    parts = []
    for mode in _SPEED_MODES:
        raw = value.get(mode)
        if raw is None or raw is False:
            continue
        feet, condition = (
            (raw.get("number"), raw.get("condition")) if isinstance(raw, dict) else (raw, "")
        )
        text = f"{feet} ft." if mode == "walk" else f"{mode} {feet} ft."
        if mode == "fly" and value.get("canHover"):
            text += " (hover)"
        if condition:
            text += f" {r.text(condition)}"
        parts.append(text)
    return ", ".join(parts)


def _abilities(m: dict) -> list[str]:
    scores = [int_value(m.get(k)) for k in ABILITIES]
    if any(s is None for s in scores):
        return []
    shown = " ".join(f"{s} ({_signed((s - 10) // 2)})" for s in scores)
    return [" ".join(k.upper() for k in ABILITIES), shown]


def _bonuses(value: Any, title: Callable[[str], str]) -> str:
    if not isinstance(value, dict):
        return ""
    return ", ".join(f"{title(k)} {v}" for k, v in value.items() if isinstance(v, str))


def _damage_list(r: Renderer, value: Any, key: str) -> str:
    """Damage or condition words; a group with a note ("from nonmagical attacks") stands apart."""
    plain: list[str] = []
    groups: list[str] = []
    for item in value if isinstance(value, list) else []:
        if isinstance(item, str):
            plain.append(r.text(item))
        elif isinstance(item, dict) and "special" in item:
            groups.append(r.text(item["special"]))
        elif isinstance(item, dict):
            inner = _damage_list(r, item.get(key, []), key)
            note = " ".join(r.text(item[n]) for n in ("preNote", "note") if item.get(n))
            groups.append(f"{inner} {note}".strip() if "preNote" not in item else f"{note} {inner}")
    return "; ".join(([", ".join(plain)] if plain else []) + groups)


def _challenge(value: Any) -> str:
    return str(value.get("cr", "")) if isinstance(value, dict) else str(value or "")


def _skill_name(key: str) -> str:
    """ "sleight of hand" -> "Sleight of Hand", as the books write it."""
    return " ".join(w if w == "of" else w.capitalize() for w in key.split())


def _section(r: Renderer, title: str, items: Any, header: Any = None) -> list[str]:
    if not items:
        return []
    lines = [title] if title else []
    lines += r.lines(header) if header else []
    return lines + [
        r.item(i) if isinstance(i, dict) and "name" in i else " ".join(r.lines(i)) for i in items
    ]


def _monster(r: Renderer, m: dict, _: ItemTypes) -> list[str]:
    lines = [
        _first_line(r, m),
        f"Armor Class {_armor_class(r, m.get('ac'))}" if m.get("ac") else "",
        f"Hit Points {_hit_points(r, m.get('hp'))}" if m.get("hp") else "",
        f"Speed {_speed(r, m.get('speed'))}" if m.get("speed") else "",
        *_abilities(m),
    ]
    saves = _bonuses(m.get("save"), str.capitalize)
    skills = _bonuses(m.get("skill"), _skill_name)
    lines += [f"Saving Throws {saves}" if saves else "", f"Skills {skills}" if skills else ""]
    for field, key, title in (
        ("vulnerable", "vulnerable", "Damage Vulnerabilities"),
        ("resist", "resist", "Damage Resistances"),
        ("immune", "immune", "Damage Immunities"),
        ("conditionImmune", "conditionImmune", "Condition Immunities"),
    ):
        if shown := _damage_list(r, m.get(field), key):
            lines.append(f"{title} {shown}")
    senses = [r.text(s) for s in m.get("senses") or []]
    if m.get("passive") is not None:
        senses.append(f"passive Perception {m['passive']}")
    lines.append(f"Senses {', '.join(senses)}" if senses else "")
    languages = [r.text(s) for s in m.get("languages") or []]
    lines.append(f"Languages {', '.join(languages) if languages else '—'}")
    if challenge := _challenge(m.get("cr")):
        lines.append(f"Challenge {challenge}")
    lines += _section(r, "", m.get("trait"))
    for casting in m.get("spellcasting") or []:
        lines += r.lines({**casting, "type": "spellcasting"})
    lines += _section(r, "Actions", m.get("action"), m.get("actionHeader"))
    lines += _section(r, "Bonus Actions", m.get("bonus"), m.get("bonusHeader"))
    lines += _section(r, "Reactions", m.get("reaction"), m.get("reactionHeader"))
    lines += _section(r, "Legendary Actions", m.get("legendary"), m.get("legendaryHeader"))
    lines += _section(r, "Mythic Actions", m.get("mythic"), m.get("mythicHeader"))
    return lines


# ---- spells --------------------------------------------------------------------------------------


def _spell_level(s: dict) -> str:
    school = SCHOOLS.get(s.get("school", ""), str(s.get("school", "")))
    level = int_value(s.get("level")) or 0
    line = f"{school} cantrip" if level == 0 else f"{ordinal(level)}-level {school.lower()}"
    return line + (" (ritual)" if (s.get("meta") or {}).get("ritual") else "")


def _casting_time(r: Renderer, value: Any) -> str:
    parts = []
    for t in value if isinstance(value, list) else []:
        n, unit = t.get("number"), t.get("unit", "")
        words = TIME_UNITS.get(unit)
        text = f"{n} {words}" if words else plural(n, unit)
        if t.get("condition"):
            text += f", {r.text(t['condition'])}"
        parts.append(text)
    return " or ".join(parts)


def _distance(distance: Any) -> str:
    if not isinstance(distance, dict):
        return ""
    kind, n = distance.get("type"), distance.get("amount")
    if kind in ("self", "touch", "sight", "unlimited"):
        return kind.capitalize()
    if kind == "feet":
        return f"{n} feet"
    if kind == "miles":
        return plural(n, "mile")
    return str(kind or "")


def _range(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    kind = value.get("type")
    if kind == "point":
        return _distance(value.get("distance"))
    if kind in _AREAS:
        n = (value.get("distance") or {}).get("amount")
        return f"Self ({n}-foot {kind})"
    return "Special" if kind == "special" else ""


def _components(r: Renderer, value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    codes = [c.upper() for c in ("v", "s", "m") if value.get(c)]
    material = value.get("m")
    if isinstance(material, dict):
        material = material.get("text")
    shown = ", ".join(codes)
    return f"{shown} ({r.text(material)})" if isinstance(material, str) and material else shown


def _duration(value: Any) -> str:
    parts = []
    for d in value if isinstance(value, list) else []:
        kind = d.get("type")
        if kind == "instant":
            parts.append("Instantaneous")
        elif kind == "timed":
            timed = d.get("duration") or {}
            shown = plural(timed.get("amount"), timed.get("type", ""))
            parts.append(f"Concentration, up to {shown}" if d.get("concentration") else shown)
        elif kind == "permanent":
            parts.append("Until dispelled")
        elif kind == "special":
            parts.append("Special")
    return " or ".join(parts)


def _spell(r: Renderer, s: dict, _: ItemTypes) -> list[str]:
    lines = [
        _spell_level(s),
        f"Casting Time: {_casting_time(r, s.get('time'))}",
        f"Range: {_range(s.get('range'))}",
        f"Components: {_components(r, s.get('components'))}",
        f"Duration: {_duration(s.get('duration'))}",
    ]
    lines += r.lines(s.get("entries", []))
    lines += r.lines(s.get("entriesHigherLevel", []))
    if s.get("classes"):
        lines.append(f"Classes: {', '.join(s['classes'])}")
    return lines


# ---- items ---------------------------------------------------------------------------------------


def price(cp: Any) -> str:
    """A price in copper pieces, in the largest coin that divides it ("15 gp")."""
    coins = price_coins(cp)
    return f"{coins[0]:,} {coins[1]}" if coins else ""


def _item_line(it: dict, item_types: ItemTypes) -> str:
    code = item_type(it)
    name = "Wondrous item" if it.get("wondrous") else item_types.get(code, code or "Item")
    if it.get("weaponCategory"):
        name += f" ({it['weaponCategory']})"
    rarity = str(it.get("rarity", ""))
    if rarity.lower() not in NO_RARITY:
        name += f", {rarity}"
    attune = it.get("reqAttune")
    if attune is True:
        name += " (requires attunement)"
    elif isinstance(attune, str) and attune:
        name += f" (requires attunement {attune})"
    return name


def item_lines(r: Renderer, it: dict, item_types: ItemTypes, *, facts: bool = False) -> list[str]:
    """An item's lines. `facts` (the D&D facts block): no `entries` (the page text has them),
    a Mastery line, and armor's `ac` as "Base Armor Class" (the books add Dexterity to it)."""
    lines = [_item_line(it, item_types)]
    if it.get("dmg1"):
        damage = DAMAGE_TYPES.get(it.get("dmgType", ""), "")
        lines.append(f"Damage: {it['dmg1']} {damage}".rstrip())
    if it.get("dmg2"):
        lines.append(f"Versatile damage: {it['dmg2']}")
    if it.get("range"):
        lines.append(f"Range: {it['range']} ft.")
    words = [PROPERTIES.get(str(p).split("|")[0], str(p)) for p in it.get("property") or []]
    lines.append(f"Properties: {', '.join(words)}" if words else "")
    if facts and it.get("mastery"):
        lines.append(f"Mastery: {', '.join(str(m).split('|')[0] for m in it['mastery'])}")
    if it.get("ac") is not None and facts and item_type(it) == "S":
        lines.append(f"Armor Class bonus: +{it['ac']}")  # a shield adds to Armor Class
    elif it.get("ac") is not None:
        lines.append(f"{'Base Armor Class' if facts else 'Armor Class'}: {it['ac']}")
    if it.get("strength"):
        lines.append(f"Strength: {it['strength']}")
    if it.get("stealth"):
        lines.append("Stealth: Disadvantage")
    if isinstance(it.get("weight"), int | float) and it["weight"] > 0:
        lines.append(f"Weight: {it['weight']:g} lb.")
    if cost := price(it.get("value")):
        lines.append(f"Cost: {cost}")
    if facts:
        return [line for line in lines if line]
    return lines + r.lines(it.get("entries", []))


def _item(r: Renderer, it: dict, item_types: ItemTypes) -> list[str]:
    return item_lines(r, it, item_types)


_KINDS: dict[str, Callable[[Renderer, dict, ItemTypes], list[str]]] = {
    "monster": _monster,
    "spell": _spell,
    "item": _item,
}
