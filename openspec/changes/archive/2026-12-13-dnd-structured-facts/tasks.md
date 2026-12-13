# Tasks

## 1. Formatters and tables (spec: Facts come only from the source; design D2, D3)

- [x] 1.1 Table cell rules for `dice` (`3d6`), `bonus` (`+2`) and `bonusSpeed` (`+10 ft.`) in the
  5etools renderer's table writer. Verify tests: a table with each cell type renders
  `… | 3d6 | +2 | +10 ft.`; the existing 5etools tests still pass.
- [x] 1.2 `dndllm/dnd/facts.py` formatters: abilities, dice and hit die, proficiency lists with
  choices, prerequisites, ability score choices, speed, darkvision, resistances, progressions
  as table columns; strings through `render_tags`. Verify tests with real-shaped values from
  the canonical files (Rogue, Tough, a race with fly speed, a background with an ability choice):
  each produces the expected line, `{@item thieves' tools|PHB}` gives `thieves' tools`, and an
  unknown shape gives no line plus a `field:<name>` warning.
- [x] 1.3 Book table writer: `columns` header and one line per row of cell values. Verify a test
  on a fixture shaped like `phb14.table.rogue`: the 5th-level row reads
  `5 | +3 | Uncanny Dodge | 3d6` (columns and cells as the book table has them).

- [x] 1.4 Item facts (D7): the 5etools item lines without `entries`, with the facts-only options
  `Mastery:` and `Base Armor Class:`, item types named from the book's "Item Types" table. Verify
  tests:
  - a fixture shaped like `phb24.weapon.battleaxe` gives "Damage: 1d8 slashing", "Versatile
    damage: 1d10", "Properties: versatile", "Mastery: Topple", "Weight: 4 lb.", "Cost: 10 gp";
  - one shaped like `phb24.armor.breastplate` gives "Base Armor Class: 14" and "Cost: 400 gp";
  - an unknown type code is written as the code and warned;
  - the 5etools stat-block tests still pass unchanged (5etools text is byte-identical).
- [x] 1.5 Advancement table (D8). Verify a test: a fixture `advancement` list gives
  "Level | XP | Proficiency Bonus" and the row "5 | 6,500 | +3".

## 2. Facts blocks and table placement (spec: Facts block, Book tables placed with their owner; D1, D4)

- [x] 2.1 Field lists per type (Class, Subclass, Feat, Race, Subrace, Background, Item, Weapon,
  Armor; `advancement` on any type) and the block
  `\n\nFacts:\n…` appended after the cleaned page text in `collect_documents`; duplicates still
  found on the page text alone. Verify tests with `tests/dnd_fixtures.py` entities:
  - a class with `hd` and `proficiency` gets "Hit Die: d8" and "Saving Throws: Dexterity,
    Intelligence" after its page text;
  - a monster, a spell and a class with no listed fields get no block;
  - two entities with the same page text but different facts are still counted as one duplicate.
- [x] 2.2 Table placement by name in the same book: class table → class (and its
  `classTableGroups` not written), "<X> Spells" → subclass X, a name matching two entities stops
  the build naming both. Verify tests on fixture books: Rogue table placed once; "Life Domain
  Spells" placed in Life Domain; ambiguity error.
- [x] 2.3 Update the `dnd-documents` scenarios in the tests: ids, headers and page text of
  existing fixture documents unchanged, and hold-out sets unchanged after a rebuild with facts.
  Verify `uv run pytest tests/test_dnd_*.py`.

## 3. Standalone tables and report (spec: Standalone table documents, Build report; D5, D6)

- [x] 3.1 Unowned book tables become `Table` documents (header with edition, id = table id, page
  0) written with the entity documents. Verify tests: a fixture "Trinkets" table becomes a
  document starting "D&D 5e (2024) · Player's Handbook · Table: Trinkets", type "Table", with a
  hold-out set; an "Item Types" table becomes no document; a rebuild is byte-identical.
- [x] 3.2 Report: facts blocks per type, owned and standalone tables, unrendered fields and
  tables, renderer warnings. Verify a CLI test that the report shows these lines.
- [x] 3.3 README "Build the D&D documents": a bullet on the facts block and table documents.
  Verify by reading the section.

## 4. Real data (integration)

- [x] 4.1 `uv run dndllm dnd build` on the real books. Verify:
  - the report shows facts blocks for the covered types and lists every unrendered field or
    table; fix formatters for shapes that should render;
  - the Rogue (2014) document ends with a clean class table (row `17 | +6 | … | 9d6`);
  - the 2024 Battleaxe and Breastplate documents have their facts, and `phb24.lore.level-advancement`
    has its XP table;
  - `uv run dndllm 5etools build` leaves `data/dnd_5etools/` unchanged (`git status`);
  - no existing document id disappeared and no hold-out assignment moved (`holdout.json` only
    grew).
- [x] 4.2 `uv run dndllm tokens build --source dnd --retokenize`, then `tokens status`. Verify the
  tokenizer fingerprint is still `ca1df91d982467ff` and D&D tokens grew.
- [x] 4.3 Quality gates: `uv run pytest`, `uv run ruff check`, `uv run ruff format --check`.
  Verify all green.

## Workflow follow-up

- Re-score the pretrained model (`runs/pretrain/checkpoints/step-000038146.pt`) on the new D&D
  validation text before stage 2; that belongs to the stage 2 change.
- User review and manual check, then archive and commit (including the encrypted
  `data/dnd/` files).
