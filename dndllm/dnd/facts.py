"""Structured canonical fields and book tables → a facts block (dnd-structured-facts design).

Only values present in the source are written; nothing is computed. A value whose shape is not
known here is left out and reported as `field:<name>` (or `table:<id>`), never guessed.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from dndllm.documents import BuildError
from dndllm.fivetools.render import ABILITIES, Renderer
from dndllm.fivetools.statblocks import ItemTypes, item_lines, price
from dndllm.qa.templates import DAMAGE_TYPES

LOOKUP_TABLES = frozenset({"item types"})  # used to name things, never documents (D5)
_SIZES = {"T": "Tiny", "S": "Small", "M": "Medium", "L": "Large", "H": "Huge", "G": "Gargantuan"}
_CASTER = {"full": "full caster", "1/2": "half caster", "1/3": "third caster", "pact": "pact magic"}
_FEAT_CATEGORIES = {"O": "Origin", "G": "General", "FS": "Fighting Style", "EB": "Epic Boon"}
_ANY = {  # `{"anyStandard": 2}` → "2 standard languages of your choice"
    "any": "of your choice",
    "anyStandard": "standard language",
    "anyExotic": "exotic language",
    "anyArtisansTool": "artisan's tool",
    "anyMusicalInstrument": "musical instrument",
    "anyGamingSet": "gaming set",
}
_PROGRESSIONS = (  # 20-number lists → a column per level (D2)
    ("cantripProgression", "Cantrips Known"),
    ("spellsKnownProgression", "Spells Known"),
)
_FORMULA = re.compile(r"<\$(\w+)\$>|\b(\w+)_mod\b|\b(\w+)_level\b")


class Unknown(ValueError):
    """A value shape the formatters do not know; the field is left out and reported."""


# what a formatter raises on a shape it does not know (KeyError: a missing key, and so on)
_FAILED = (Unknown, KeyError, TypeError, AttributeError, ValueError, IndexError)


@dataclass
class Facts:
    """The facts lines of one document and what could not be written."""

    renderer: Renderer = field(default_factory=Renderer)
    lines: list[str] = field(default_factory=list)
    unrendered: set[str] = field(default_factory=set)
    columns: set[str] = field(default_factory=set)  # column labels already written (lowercase)

    def text(self, value: object) -> str:
        return self.renderer.text(value)

    def table(self, header: list[str], rows: Iterable[list[str]], title: str = "") -> None:
        rows = list(rows)
        if not rows:
            return
        self.lines += [title] if title else []
        self.lines += [" | ".join(header), *(" | ".join(r) for r in rows)]
        self.columns |= {h.lower() for h in header}


# ---- small words ---------------------------------------------------------------------------------


def _ref(value: object) -> str:
    """`"light|xphb#c"` → "light" (5etools references carry a source and flags)."""
    return str(value).split("|")[0].split("#")[0].strip()


_SMALL_WORDS = frozenset({"of", "the", "and", "or", "in", "on", "to"})


def _title(value: object) -> str:
    """ "sleight of hand" → "Sleight of Hand" (small words stay lowercase after the first)."""
    words = _ref(value).split()
    return " ".join(
        w if w.isupper() or (i and w in _SMALL_WORDS) else w[:1].upper() + w[1:]
        for i, w in enumerate(words)
    )


def _ability(code: object) -> str:
    if code not in ABILITIES:
        raise Unknown(code)
    return ABILITIES[str(code)]


def _join(words: list[str], last: str = "and") -> str:
    if not words:
        raise Unknown(words)
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} {last} {words[-1]}"


def _feet(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise Unknown(value)
    return f"{value:g} ft."


# ---- value formatters (each raises Unknown for a shape it does not know) -------------------------


def _choose(f: Facts, choose: dict, words: Callable[[object], str]) -> str:
    if not isinstance(choose, dict) or not isinstance(choose.get("from"), list):
        raise Unknown(choose)
    count = choose.get("count", 1)
    return f"choose {count} from {', '.join(words(x) for x in choose['from'])}"


def _proficiencies(f: Facts, value: Any, words: Callable[[object], str] = _title) -> str:
    """A list of alternatives, each `{name: true, anyX: n, choose: {...}}` or a plain string."""
    alternatives = []
    for alt in value if isinstance(value, list) else [value]:
        if isinstance(alt, str):
            alternatives.append(f.text(alt))
            continue
        if not isinstance(alt, dict):
            raise Unknown(alt)
        parts = []
        for key, val in alt.items():
            if key == "choose":
                parts.append(_choose(f, val, words))
            elif key in _ANY:
                noun = _ANY[key]
                plural = "s" if val != 1 and key != "any" else ""
                parts.append(
                    f"any {val}" if key == "any" else f"{val} {noun}{plural} of your choice"
                )
            elif val is True:
                parts.append(words(key))
            else:
                raise Unknown(alt)
        alternatives.append(", ".join(parts))
    return " or ".join(alternatives)


def _ability_increase(f: Facts, value: Any) -> str:
    """`[{"str": 2, "cha": 1}]`, `{"choose": {"from", "count", "amount"}}` or weighted choices."""
    alternatives = []
    for alt in value if isinstance(value, list) else [value]:
        if not isinstance(alt, dict):
            raise Unknown(alt)
        parts = []
        for key, val in alt.items():
            if key in ("hidden", "max"):
                continue
            if key in ABILITIES and isinstance(val, int):
                parts.append(f"{val:+d} {ABILITIES[key]}")
            elif key == "choose" and "weighted" in val:
                w = val["weighted"]
                names = _join([_ability(a) for a in w["from"]], "or")
                parts.append(f"{', '.join(f'{x:+d}' for x in w['weights'])} among {names}")
            elif key == "choose":
                count, amount = val.get("count", 1), val.get("amount", 1)
                names = _join([_ability(a) for a in val["from"]], "or")
                which = "one" if count == 1 else f"{count} different"
                parts.append(f"{amount:+d} to {which} of {names}")
            else:
                raise Unknown(alt)
        if parts:
            alternatives.append(", ".join(parts))
    if not alternatives:
        raise Unknown(value)
    return "; or ".join(alternatives)


def _prerequisite(f: Facts, value: Any) -> str:
    alternatives = []
    for alt in value if isinstance(value, list) else [value]:
        if not isinstance(alt, dict):
            raise Unknown(alt)
        parts = []
        for key, val in alt.items():
            if key == "level" and isinstance(val, int):
                parts.append(f"level {val}")
            elif key == "level" and isinstance(val, dict) and "level" in val:
                cls = _title((val.get("class") or {}).get("name", ""))
                parts.append(f"{cls} level {val['level']}".strip())
            elif key == "ability":
                scores = [f"{_ability(a)} {n}" for d in val for a, n in d.items()]
                parts.append(_join(scores, "or"))
            elif key in ("race", "background"):
                parts.append(_join([_title(r["name"]) for r in val], "or"))
            elif key == "feat":
                parts.append(_join([_title(x) for x in val], "or"))
            elif key in ("spellcasting", "spellcasting2020", "spellcastingFeature") and val:
                parts.append("the ability to cast at least one spell")
            elif key == "proficiency":
                kinds = [f"{_title(v)} {k} proficiency" for d in val for k, v in d.items()]
                parts.append(_join(kinds, "or"))
            elif key == "other":
                parts.append(f.text(val))
            else:
                raise Unknown(alt)
        alternatives.append(", ".join(parts))
    return " or ".join(alternatives)


def _hit_die(f: Facts, value: Any) -> str:
    if not isinstance(value, dict) or "faces" not in value:
        raise Unknown(value)
    return f"d{value['faces']}"


def _abilities(f: Facts, value: Any) -> str:
    return ", ".join(_ability(a) for a in value)


def _primary(f: Facts, value: Any) -> str:
    """`[{"str": true}, {"dex": true}]`: alternatives; keys of one dict: all needed."""
    return " or ".join(_join([_ability(a) for a in alt], "and") for alt in value)


def _formula(f: Facts, value: Any) -> str:
    """`"<$level$> / 2 + <$cha_mod$>"` → "level / 2 + Charisma modifier"."""

    def word(m: re.Match[str]) -> str:
        name = m.group(1) or ""
        if m.group(2) or name.endswith("_mod"):
            return f"{_ability((m.group(2) or name).removesuffix('_mod'))} modifier"
        if m.group(3):
            return f"{_title(m.group(3))} level"
        if name == "level":
            return "class level"
        raise Unknown(value)

    return _FORMULA.sub(word, str(value))


def _caster(f: Facts, value: Any) -> str:
    return _CASTER.get(str(value), str(value))


def _starting_equipment(f: Facts, value: Any) -> str:
    parts = []
    for part in value:
        if isinstance(part, dict) and "entries" in part:
            parts.append(" ".join(f.renderer.lines(part["entries"])))
        elif isinstance(part, dict) and set(part) == {"choose", "from"} and part["choose"] == 1:
            parts.append(" or ".join(f.text(x) for x in part["from"]))
        elif isinstance(part, dict) and set(part) == {"items"}:
            parts.append(", ".join(f.text(x) for x in part["items"]))
        elif isinstance(part, dict) and set(part) <= {"_", "A", "B", "C"}:
            for key, items in part.items():
                label = "" if key == "_" else f"({key}) "
                parts.append(label + ", ".join(_equipment_item(f, i) for i in items))
        else:
            raise Unknown(part)
    return "; ".join(parts)


def _equipment_item(f: Facts, item: Any) -> str:
    if isinstance(item, str):
        return _ref(item)
    keys = set(item) if isinstance(item, dict) else set()
    if keys == {"special"}:
        return f.text(item["special"])
    if keys == {"item"}:
        return _ref(item["item"])
    if keys == {"item", "containsValue"}:
        return f"{_ref(item['item'])} containing {_coins(item['containsValue'])}"
    if keys == {"value"}:
        return _coins(item["value"])
    raise Unknown(item)  # quantities and other keys are not written rather than dropped


def _coins(cp: Any) -> str:
    """Copper pieces in the largest coin that divides them exactly ("25 sp")."""
    if not (text := price(cp)):
        raise Unknown(cp)
    return text


def _multiclassing(f: Facts, value: Any) -> str:
    """Prerequisite scores and the proficiencies gained."""
    parts = []
    req = value.get("requirements")
    if req:
        alts = req.get("or", [req])
        joiner = "or" if "or" in req else "and"
        scores = [f"{_ability(a)} {n}" for alt in alts for a, n in alt.items()]
        parts.append(f"requires {_join(scores, joiner)}")
    gained = value.get("proficienciesGained") or {}
    for kind in ("armor", "weapons", "tools", "skills"):
        if gained.get(kind):
            parts.append(f"{kind}: {_proficiency_list(f, gained[kind])}")
    if not parts:
        raise Unknown(value)
    return "; ".join(parts)


def _proficiency_list(f: Facts, value: Any) -> str:
    """`["light", "shield", {"choose": …}]` in starting and multiclassing proficiencies."""
    words = []
    for item in value:
        if isinstance(item, str):
            words.append(f.text(item))
        elif isinstance(item, dict) and "proficiency" in item:  # {"proficiency": "x", …}
            words.append(f.text(item["proficiency"]))
        else:
            words.append(_proficiencies(f, [item]))
    return ", ".join(words)


def _starting_proficiencies(f: Facts, value: Any) -> list[str]:
    labels = {"armor": "Armor", "weapons": "Weapons", "tools": "Tools", "skills": "Skills"}
    lines = []
    for key, label in labels.items():
        if value.get(key):
            lines.append(f"{label}: {_proficiency_list(f, value[key])}")
    return lines


def _feat_category(f: Facts, value: Any) -> str:
    return _FEAT_CATEGORIES.get(str(value), str(value))


def _hp_per_level(f: Facts, value: Any) -> str:
    per = {"character": "character level", "class": "level in this class"}[value["per"]]
    return f"{value['amount']:+d} per {per}"


def _size(f: Facts, value: Any) -> str:
    return _join([_SIZES[s] for s in value], "or")


def _speed(f: Facts, value: Any) -> str:
    if not isinstance(value, dict):
        return _feet(value)
    parts = [_feet(value["walk"])] if "walk" in value else []
    for mode in ("burrow", "climb", "fly", "swim"):
        if mode in value:
            val = value[mode]
            parts.append(f"{mode} equal to your Speed" if val is True else f"{mode} {_feet(val)}")
    return ", ".join(parts)


def _damage_types(f: Facts, value: Any) -> str:
    words = []
    for item in value:
        if isinstance(item, str):
            words.append(DAMAGE_TYPES.get(item, item).lower())
        elif isinstance(item, dict) and "choose" in item:
            words.append(f"one of {_join([str(x) for x in item['choose']['from']], 'or')}")
        else:
            raise Unknown(item)
    return ", ".join(words)


def _feats(f: Facts, value: Any) -> str:
    words = []
    for alt in value:
        for key, val in alt.items():
            if key == "any":
                words.append(f"{val} feat of your choice")
            elif key == "anyFromCategory":
                cats = "/".join(_FEAT_CATEGORIES.get(c, c) for c in val["category"])
                words.append(f"{val.get('count', 1)} {cats} feat of your choice")
            elif val is True:
                name, _, option = _ref(key).partition("; ")
                words.append(_title(name) + (f" ({_title(option)})" if option else ""))
            else:
                raise Unknown(alt)
    return ", ".join(words)


def _spell_list(f: Facts, spells: Any) -> str:
    """A list of spell references, or a `{"_": […]}`/`{"rest"/"daily": {n: […]}}` grouping."""
    if isinstance(spells, list):
        words = []
        for s in spells:
            if isinstance(s, str):
                words.append(_ref(s))
            elif isinstance(s, dict) and isinstance(s.get("choose"), str):
                filters = dict(p.split("=", 1) for p in s["choose"].split("|") if "=" in p)
                level = filters.get("level", "")
                kind = "cantrip" if level == "0" else f"level {level} spell".strip()
                owner = f" {_title(filters['class'])}" if "class" in filters else ""
                words.append(f"a{owner} {kind} of your choice")
            else:
                raise Unknown(s)
        return ", ".join(words)
    if isinstance(spells, dict):
        out = []
        for key, val in spells.items():
            if key == "_":
                out.append(_spell_list(f, val))
            elif key in ("daily", "rest"):
                per = "day" if key == "daily" else "rest"
                for times, group in val.items():
                    each = " each" if times.endswith("e") else ""
                    out.append(f"{_spell_list(f, group)} ({times.removesuffix('e')}/{per}{each})")
            else:
                raise Unknown(spells)
        return ", ".join(out)
    raise Unknown(spells)


def _additional_spells(f: Facts, value: Any) -> str:
    alternatives = []
    for alt in value:
        parts = []
        for key in ("known", "innate", "prepared"):
            for level, spells in (alt.get(key) or {}).items():
                when = "" if level == "_" else f"level {level}: "
                parts.append(when + _spell_list(f, spells))
        ability = alt.get("ability")
        if isinstance(ability, str):
            parts.append(f"spellcasting ability {_ability(ability)}")
        elif isinstance(ability, dict) and "choose" in ability:
            names = _join([_ability(a) for a in ability["choose"]], "or")
            parts.append(f"spellcasting ability {names}")
        if not parts:
            raise Unknown(alt)
        name = f"{f.text(alt['name'])}: " if alt.get("name") else ""
        alternatives.append(name + "; ".join(parts))
    return " | ".join(alternatives)


def _optional_features(f: Facts, value: Any) -> list[str]:
    lines = []
    for feature in value:
        prog = feature["progression"]
        if isinstance(prog, dict):
            steps = ", ".join(f"{n} at level {lvl}" for lvl, n in prog.items())
        elif isinstance(prog, list):
            steps = ", ".join(f"{n} at level {i}" for i, n in _changes(prog))
        else:
            raise Unknown(feature)
        lines.append(f"{f.text(feature['name'])}: {steps}")
    return lines


def _changes(values: list) -> list[tuple[int, Any]]:
    """The levels at which a 20-level progression changes, with the new value."""
    out, last = [], None
    for level, value in enumerate(values, start=1):
        if value != last:
            out.append((level, value))
            last = value
    return out


# ---- tables --------------------------------------------------------------------------------------


def book_table_rows(f: Facts, table: dict) -> tuple[list[str], list[list[str]]]:
    """A book table's header and rows of cell values (markup turned into text)."""
    header = [f.text(c) for c in table.get("columns") or []]
    rows = [[f.text(c.get("value", "")) for c in row.get("cells", [])] for row in table["rows"]]
    return header, rows


def _table_groups(f: Facts, groups: Any) -> None:
    """Class or subclass table groups; spell-slot groups keep their rows in
    `rowsSpellProgression`. A group with no rows is not written (the caller reports it)."""
    lines, columns = [], set()
    for group in groups:
        rows = group.get("rows") or group.get("rowsSpellProgression")
        if not rows or not group.get("colLabels"):
            raise Unknown(group)
        labels = group["colLabels"]
        if len(rows) == 20:  # one row per level, as the books print it (design D2)
            labels = ["Level", *labels]
            rows = [[str(level), *row] for level, row in enumerate(rows, start=1)]
        table = {"type": "table", "caption": group.get("title"), "colLabels": labels}
        lines += f.renderer.lines({**table, "rows": rows})
        columns |= {f.text(c).lower() for c in group["colLabels"]}
    f.lines += lines
    f.columns |= columns


def _progression_table(f: Facts, fields: dict) -> None:
    """Progressions not already a column of a written table, as one table by level."""
    columns = [
        (label, fields[key])
        for key, label in _PROGRESSIONS
        if isinstance(fields.get(key), list) and label.lower() not in f.columns
    ]
    if not columns:
        return
    levels = range(1, max(len(v) for _, v in columns) + 1)
    rows = [[str(lvl)] + [_at(v, lvl) for _, v in columns] for lvl in levels]
    f.table(["Level"] + [label for label, _ in columns], rows)


def _at(values: list, level: int) -> str:
    return str(values[level - 1]) if level <= len(values) else ""


def advancement_rows(value: Any) -> list[list[str]]:
    """`[{level, xp, proficiencyBonus}]` → rows "5 | 6,500 | +3" (D8)."""
    return [[str(r["level"]), f"{r['xp']:,}", f"{r['proficiencyBonus']:+d}"] for r in value]


# ---- per-type field lists (D1) ------------------------------------------------------------------

Line = Callable[[Facts, Any], str]
_PROFICIENCY = (
    ("skillProficiencies", "Skill Proficiencies", _proficiencies),
    ("toolProficiencies", "Tool Proficiencies", _proficiencies),
    ("weaponProficiencies", "Weapon Proficiencies", _proficiencies),
    ("languageProficiencies", "Languages", _proficiencies),
)
_RACE: tuple[tuple[str, str, Line], ...] = (
    ("size", "Size", _size),
    ("speed", "Speed", _speed),
    ("darkvision", "Darkvision", lambda f, v: _feet(v)),
    ("ability", "Ability Score Increase", _ability_increase),
    ("resist", "Damage Resistances", _damage_types),
    ("immune", "Damage Immunities", _damage_types),
    *_PROFICIENCY,
    ("feats", "Feats", _feats),
    ("additionalSpells", "Spells", _additional_spells),
    ("hpPerLevel", "Hit Point Maximum", _hp_per_level),
)
FIELDS: dict[str, tuple[tuple[str, str, Line], ...]] = {
    "Class": (
        ("hd", "Hit Die", _hit_die),
        ("primaryAbility", "Primary Ability", _primary),
        ("proficiency", "Saving Throws", _abilities),
        ("spellcastingAbility", "Spellcasting Ability", lambda f, v: _ability(v)),
        ("casterProgression", "Spellcasting", _caster),
        ("preparedSpells", "Prepared Spells", _formula),
        ("startingEquipment", "Starting Equipment", _starting_equipment),
        ("multiclassing", "Multiclassing", _multiclassing),
    ),
    "Subclass": (
        ("spellcastingAbility", "Spellcasting Ability", lambda f, v: _ability(v)),
        ("casterProgression", "Spellcasting", _caster),
        ("hpPerLevel", "Hit Point Maximum", _hp_per_level),
    ),
    "Feat": (
        ("category", "Category", _feat_category),
        ("prerequisite", "Prerequisite", _prerequisite),
        ("ability", "Ability Score Increase", _ability_increase),
        ("repeatable", "Repeatable", lambda f, v: "yes" if v is True else _unknown(v)),
        ("toolProficiencies", "Tool Proficiencies", _proficiencies),
        ("additionalSpells", "Spells", _additional_spells),
        ("hpPerLevel", "Hit Point Maximum", _hp_per_level),
    ),
    "Race": _RACE,
    "Subrace": _RACE,
    "Background": (
        ("ability", "Ability Scores", _ability_increase),
        *_PROFICIENCY,
        ("feats", "Feat", _feats),
        ("startingEquipment", "Equipment", _starting_equipment),
    ),
}
_ITEM_TYPES = frozenset({"Item", "Weapon", "Armor"})


def _unknown(value: Any) -> str:
    raise Unknown(value)


def _guarded(f: Facts, name: str, write: Callable[[], None]) -> None:
    """Run one field's writer; on a shape it does not know, leave the field out and report it."""
    before = len(f.lines)
    try:
        write()
    except _FAILED:
        del f.lines[before:]
        f.unrendered.add(name if ":" in name else f"field:{name}")


def _line(f: Facts, label: str, fmt: Line, value: Any) -> None:
    if text := fmt(f, value):
        f.lines.append(f"{label}: {text}")


def facts_for(
    entity: dict, owned: list[dict], item_types: ItemTypes, unrendered: set[str]
) -> list[str]:
    """The facts lines of one entity (empty: no facts block); unrenderable names are added."""
    fields = entity.get("fields") or {}
    etype = entity.get("type")
    f = Facts()
    if etype in _ITEM_TYPES:
        _guarded(
            f,
            "type",
            lambda: f.lines.extend(item_lines(f.renderer, fields, item_types, facts=True)),
        )
    # each lambda below runs inside `_guarded` before the loop moves on (B023 does not apply)
    for name, label, fmt in FIELDS.get(str(etype), ()):
        if fields.get(name) not in (None, [], {}, ""):
            _guarded(f, name, lambda: _line(f, label, fmt, fields[name]))  # noqa: B023
    if etype == "Class":
        for name, write in (
            ("startingProficiencies", _starting_proficiencies),
            ("optionalfeatureProgression", _optional_features),
        ):
            if fields.get(name):
                _guarded(f, name, lambda: f.lines.extend(write(f, fields[name])))  # noqa: B023
    for table in owned:
        _guarded(f, f"table:{table.get('id')}", lambda: f.table(*_titled_table(f, table)))  # noqa: B023
    groups = "classTableGroups" if etype == "Class" else "subclassTableGroups"
    if etype in ("Class", "Subclass") and fields.get(groups) and not owned:
        _guarded(f, groups, lambda: _table_groups(f, fields[groups]))
    if etype in ("Class", "Subclass"):
        _guarded(f, "progression", lambda: _progression_table(f, fields))
    if fields.get("advancement"):
        rows = fields["advancement"]
        _guarded(
            f,
            "advancement",
            lambda: f.table(["Level", "XP", "Proficiency Bonus"], advancement_rows(rows)),
        )
    unrendered |= f.unrendered | f.renderer.warnings
    return f.lines


def _titled_table(f: Facts, table: dict) -> tuple[list[str], list[list[str]], str]:
    header, rows = book_table_rows(f, table)
    return header, rows, f.text(table["name"])


# ---- book tables: lookups, owners and standalone tables (D4, D5) -------------------------------


def _key(name: object) -> str:
    return " ".join(str(name).split()).lower()


def item_type_names(tables: list[dict]) -> ItemTypes:
    """The book's "Item Types" table as code → name."""
    names: ItemTypes = {}
    for table in tables:
        if _key(table.get("name")) == "item types":
            for row in table["rows"]:
                code, name = (c.get("value", "") for c in row["cells"][:2])
                names.setdefault(code, name)
    return names


@dataclass
class Placement:
    owned: dict[str, list[dict]] = field(default_factory=dict)  # entity id -> its tables
    standalone: list[dict] = field(default_factory=list)


def place_tables(book_file: str, tables: list[dict], entities: list[dict]) -> Placement:
    """Each table goes to the class named like it, or the subclass named like it minus " Spells";
    lookup tables go nowhere; the rest stand alone. A name matching two entities is an error."""
    by_name: dict[tuple[str, str], list[dict]] = {}
    for e in entities:
        etype = e.get("type")
        if etype in ("Class", "Subclass") and e.get("disposition") != "Declined" and e.get("name"):
            by_name.setdefault((etype, _key(e["name"])), []).append(e)
    placement = Placement()
    for table in tables:
        name = _key(table.get("name"))
        if name in LOOKUP_TABLES:
            continue
        owners = by_name.get(("Class", name), [])
        if not owners and name.endswith(" spells"):
            owners = by_name.get(("Subclass", name.removesuffix(" spells")), [])
        if len(owners) > 1:
            ids = ", ".join(o["id"] for o in owners)
            raise BuildError(f"{book_file}: table {table.get('id')} matches {ids}")
        if owners:
            placement.owned.setdefault(owners[0]["id"], []).append(table)
        else:
            placement.standalone.append(table)
    return placement


def table_body(table: dict, unrendered: set[str]) -> str:
    """A standalone table's document body: its name, then the table."""
    f = Facts()
    _guarded(f, f"table:{table.get('id')}", lambda: f.table(*_titled_table(f, table)))
    unrendered |= f.unrendered | f.renderer.warnings
    return "\n".join(f.lines)
