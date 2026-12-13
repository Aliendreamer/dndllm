# Design

## Context

- **D&D build today** (`dndllm/dnd/build.py`): one document per reviewed entity, from its
  `canonicalText` only (cleaned by `clean_page`). The documents and hold-out store are shared
  with the other builds (`dndllm/documents.py`: `make_document`, `write_documents`).
- **Canonical entities** (`../DndMcpAICsharpFun/books/canonical/`, read-only): every entity has
  a `fields` object, a copy of its 5etools JSON. Each book file can also have top-level `tables`
  (`{id, name, columns, rows: [{cells: [{value, provenance}]}]}`); today `phb14.json` (61),
  `phb24.json` (49) and `dmg24.json` (5 bastion tables) have them. The build reads the tables of
  every built book, so tables added later need no code change.
- **Measured 2026-12-13** in the books the build reads (the SRD file is skipped):
  - every non-declined entity has page text, so no entity is built from fields alone;
  - fields with values: Class (`hd`, `proficiency`, `startingProficiencies`,
    `startingEquipment`, `multiclassing`, `primaryAbility`, `spellcastingAbility`,
    `casterProgression`, `cantripProgression`, `spellsKnownProgression`,
    `spellsKnownProgressionFixed`, `preparedSpells`, `optionalfeatureProgression`,
    `classTableGroups`), Subclass (`subclassTableGroups`, `casterProgression`,
    `cantripProgression`, `spellsKnownProgression`, `spellcastingAbility`, `hpPerLevel`), Feat
    (`prerequisite` 109, `ability` 98, `category` 75, `repeatable`, `hpPerLevel`,
    `toolProficiencies`, `additionalSpells`), Race (`size`, `speed`, `darkvision`, `ability`,
    `resist`, `immune`, `languageProficiencies`, `skillProficiencies`, `toolProficiencies`,
    `weaponProficiencies`, `additionalSpells`, `feats`, `hpPerLevel`), Background
    (`skillProficiencies`, `toolProficiencies`, `languageProficiencies`, `feats`, `ability`,
    `startingEquipment`);
  - Weapon (88), Armor (27) and Item (550) fields: `type`, `rarity`, `value` (copper pieces),
    `weight`, `weaponCategory`, `dmg1`, `dmgType`, `dmg2`, `range`, `property` (codes such as
    `2H`, `V`, `AF|DMG`), `mastery`, `ac`, `strength`, `stealth`, plus a few firearm fields;
  - 214 of these were hand-added to `phb24.json` on 2026-12-13; 83 of their documents are only
    the item's name (`Battleaxe`), so every number is in the fields;
  - `advancement` (`[{level, xp, proficiencyBonus}]`) on `phb14.lore.beyond-1st-level` and
    `phb24.lore.level-advancement`;
  - both PHB files have an "Item Types" table (`code`, `name`) for naming item type codes;
  - class table cells are plain text or `{type: dice | bonus | bonusSpeed}` objects;
  - the page text holds the class tables garbled by the PDF conversion (Rogue: `6th ε+ 3d6`).
- **5etools renderer** (`dndllm/fivetools/render.py`, `Renderer`): renders entries, inline tags
  and `table` entries (`colLabels`, `rows`) to lines, collecting warnings for unknown tags and
  entry types. It renders the Artificer's `classTableGroups` already, except `dice`, `bonus` and
  `bonusSpeed` cells.

## Goals / Non-Goals

**Goals:**
- The exact numbers of classes, subclasses, feats, races and backgrounds are in the D&D training
  text, cleanly written, once each.
- Existing document ids, headers, page text and hold-out sets stay the same.

**Non-Goals:**
- Removing or repairing the garbled tables inside the page text.
- Facts blocks for monsters, spells and magic items; the SRD file; Q&A pairs from the new facts.

## Decisions

### D1. A facts block after the page text, per type, from a fixed field list

Each covered type has an ordered list of `(field, label, formatter)`; the block is
`\n\nFacts:\n` plus the lines of the fields that have a value. A fixed list (not "every field")
keeps out `entries` (it repeats the page text), internal `_…` fields and anything unreviewed.
New fields need a code change, on purpose.

Alternatives: separate fact documents (the facts lose their context), template sentences (as for
5etools stat blocks; repetitive as training text, better kept for Q&A later). The user chose the
facts block.

### D2. Formatters write what the source says, in the books' words

- Abilities: `dex` → Dexterity. Dice: `{number: 1, faces: 8}` → `1d8`; `hd` → `Hit Die: d8`.
- Proficiency lists: `Armor: light armor`, `Skills: choose 4 from Acrobatics, …`.
- Prerequisites and ability choices: `Prerequisite: Dexterity 13`, `Ability Score Increase: +1
  to Strength, Constitution or Wisdom`.
- Speeds: `Speed: 25 ft., fly 50 ft.`; darkvision: `Darkvision: 60 ft.`.
- Progressions (lists of 20 numbers) become a table column per level, not a sentence.
- Strings go through `render_tags`, so `{@item thieves' tools|PHB}` → `thieves' tools`.
- A shape a formatter does not know is left out and reported as `field:<name>` (D6). No value is
  computed; the level column (1st–20th) is the row position of a 20-row class table, as the
  books print it.

### D3. Tables are rendered as one header line plus one line per row

`Level | Proficiency Bonus | Sneak Attack | Features`, then `1st | +2 | 1d6 | Expertise, …`. The
book tables, `classTableGroups` and `subclassTableGroups` all go through the same table writer
(the renderer's `_table`), with cell rules added for `dice` (`3d6`), `bonus` (`+2`) and
`bonusSpeed` (`+10 ft.`). The ` | ` layout is what the 5etools documents already use.

### D4. Book tables are placed by name, within the same book

- Table name equal to a class name in the same book → that class. Its `classTableGroups` are
  then not written (the book table has the same columns plus Level, Proficiency Bonus and
  Features).
- Table name ending in " Spells" whose rest equals a subclass name in the same book → that
  subclass.
- Anything else is a standalone table (D5). Names are compared case-insensitively, after
  whitespace normalisation.
- A table that matches two entities is a build error naming both: the rule must stay
  unambiguous.

Unmatched spell tables (if the 2024 subclass names differ, e.g. "Archfey Patron Spells") are not
an error; they become standalone documents, and the report lists them so the rule can be
extended.

### D5. Standalone tables are documents of type `Table`

Lookup tables (today only "Item Types") are listed by name in the code and never become
documents. Every other unowned table: header `D&D 5e (2014) · Player's Handbook · Table: Trinkets`, edition from the book (all three are
core books, so the header names it), id = table id, page 0, no failed checks. They go through
`write_documents` with the entity documents, so they get hold-out sets by the existing rule and
stratum (type).

### D6. Report and warnings

`CollectReport` gains: facts blocks per type, owned tables, standalone tables, and a counter of
unrendered `field:<name>` / `table:<id>` and the renderer's `tag:` / `entry:` warnings. The build
never stops for an unknown shape; it stops only for the table ambiguity in D4.

### D7. Items, weapons and armor reuse the 5etools item lines

The 5etools stat-block code already writes an item's lines from the same 5etools fields
(`dndllm/fivetools/statblocks.py`: type line, Damage, Versatile damage, Range, Properties,
Armor Class, Strength, Stealth, Weight, Cost), using the Q&A word tables (`PROPERTIES`,
`DAMAGE_TYPES`, `price`). The facts block uses those lines without `entries` (already in the page
text), plus two options that only the facts block turns on, so the 5etools documents stay
byte-identical:
- a `Mastery: Topple` line;
- `Base Armor Class` in place of `Armor Class` for armor: the field is the base value, and the
  books add the Dexterity modifier for light and medium armor, so "Armor Class: 14" for a
  breastplate would teach a wrong number. The 5etools documents have the same wording problem;
  changing them is left for later (it changes their tokens and Q&A checks).

Item type codes are named from the "Item Types" table of the entity's own book. That table is a
lookup and never becomes a document (D5). A code it does not have is written as the code and
reported.

### D8. The advancement table

An `advancement` field becomes a `Level | XP | Proficiency Bonus` table, XP with thousands
separators and the bonus signed (`5 | 6,500 | +3`), whatever the entity's type.

### D9. Where the code goes

A new `dndllm/dnd/facts.py` (field lists, formatters, table placement) used by
`collect_documents`. It imports the 5etools renderer; the D&D build does not otherwise depend on
the 5etools package.

## Risks / Trade-offs

- **The page text keeps the garbled table** next to the clean one, so the model still sees `9P6`
  once per class. Accepted for now; the clean copy is the more regular pattern, and repairing the
  page text is its own change.
- **Hold-out leakage through tables:** a validation entity's numbers can also appear in a
  standalone table or another entity's facts (e.g. a multiclassing table). The amount is small
  and the same was already true of the page text.
- **Document hashes change** for every entity with facts, so D&D must be re-tokenized and its
  held-out loss re-scored; the stage 1 figure (2.26) is not comparable.
- **Formatters cover the shapes seen today.** New shapes from source updates appear in the
  report as `field:<name>` rather than silently disappearing.

## Decisions made while building

- **Item type names:** a book with no "Item Types" table (the DMG and the supplements) uses the
  names from the books built before it, so `M` is "Melee Weapon" everywhere.
- **Spell-slot groups:** 5etools keeps spell-slot rows in `rowsSpellProgression`, not `rows`; both
  are read. A group with neither is left out and reported (`field:classTableGroups`).
- **Level column:** a 20-row class or subclass table group gets a `Level` column (1–20), the row
  position the books print. Book tables already have their own Level column.
- **Item properties** use the Q&A word table, so they are lowercase ("Properties: versatile"), as
  in the 5etools documents.
- **Shields** get "Armor Class bonus: +2", not a base Armor Class.
- **Starting equipment:** shapes the formatter does not fully cover (a choice of more than one,
  quantities) are reported rather than written incompletely; coins use the exact coin ("25 sp").
