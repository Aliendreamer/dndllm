# Proposal

## Why

The D&D documents are built from each canonical entity's page text only. The source project now
keeps the exact numbers as structured fields: class tables (Sneak Attack dice, rages, ki,
invocations), multiclassing, spell progressions, feat prerequisites, race and background traits.
It also keeps clean book tables (the two Player's Handbooks and the 2024 Dungeon Master's Guide's bastion tables), 214 hand-added 2024 PHB
items (weapons, armor, gear) whose page text is often only their name ("Battleaxe") with every
number in the fields, and the XP and proficiency-by-level table as an `advancement` field. None of this reaches training.
The class tables do appear in the page text, but garbled by the PDF conversion (`6th ε+ 3d6`,
`17th +6 9P6`). Exact numbers are where a small model is weakest, so they should be in the text
it trains on, and stage 2 of the proving run (domain training) should read them.

## What Changes

- Every D&D document whose entity has structured fields gets a **facts block** after its page
  text: plain lines (`Hit Die: d8`, `Prerequisite: Dexterity 13`) and tables as rows under their
  column labels. Covered: classes, subclasses, feats, races, subraces, backgrounds, items,
  weapons and armor (type, category, damage, versatile damage, range, properties, mastery, base
  armor class, Strength, Stealth, weight, cost), and any entity with an `advancement` field (a
  Level | XP | Proficiency Bonus table). The fields each type uses are a fixed list.
- The books' "Item Types" table is a lookup (code → name) used to name item types; it is not a
  training document.
- A book table that belongs to an entity of the same book (the class table "Rogue" → the Rogue
  class; "Life Domain Spells" → the Life Domain subclass) goes into that entity's facts block.
  A class's book table replaces its `classTableGroups`, so a table is never written twice.
- A book table with no owner entity (tools, trinkets, multiclassing tables, carrying capacity,
  …) becomes a document of its own, with type `Table`.
- 5etools markup in field values becomes plain text, using the existing 5etools renderer.
- Only values in the source are written; nothing is computed or derived.
- The build report counts facts blocks per type, owned and standalone tables, and tables or
  fields it could not render.
- Document ids, the page text and the hold-out assignments of existing documents do not change.
  Standalone table documents join the hold-out sets by the existing rule.
- After the change: rebuild the D&D documents and re-tokenize D&D with the current tokenizer.

Out of scope: retraining the tokenizer; regenerating Q&A pairs; the skipped SRD file; the 5etools
documents; removing the garbled tables from the page text; facts blocks for monsters, spells and
magic items (their page text is already a stat block).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `dnd-documents`: a document's body is the cleaned page text plus a facts block built from the
  entity's structured fields and owned book tables; book tables with no owner become documents;
  the build report counts the facts.

## Impact

- Code: `dndllm/dnd/` (new facts rendering, table ownership, build and report), reusing
  `dndllm/fivetools/render.py` for markup. Tests in `tests/test_dnd_*.py` with fixture entities.
- Data: `data/dnd/documents.parquet` and `holdout.json` change (committed encrypted). The D&D
  token files are rebuilt (`tokens build --source dnd --retokenize`); the tokenizer stays.
- Training: the D&D held-out loss of the pretrained model must be re-scored on the new
  validation text before stage 2, since the old 2.26 is no longer comparable.
- No new dependencies.
