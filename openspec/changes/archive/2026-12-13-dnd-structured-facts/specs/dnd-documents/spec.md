## MODIFIED Requirements

### Requirement: Cleaned page text
A document's body SHALL be the entity's page text, cleaned:
- Unicode is normalized.
- Prose lines broken by the page layout are rejoined, and a word split across lines with a
  hyphen is rejoined.
- The line layout of stat blocks and spell headers is kept.
- Exact duplicate bodies are stored once.

The cleaning uses only general rules, never per-entity edits. The facts block, when there is one,
follows the cleaned page text and is not cleaned by these rules. Duplicates are found on the
cleaned page text alone.

#### Scenario: Wrapped prose is rejoined
- **WHEN** an entity's prose is split over lines, including a word split as "dam-" and "age"
- **THEN** the document's body has the sentence on one line, with the word whole as "damage"

#### Scenario: Stat block layout is kept
- **WHEN** a monster or spell entity starts with stat lines such as "AC 11 Initiative +1 (11)" or "Casting Time: Action"
- **THEN** each of those stat lines stays on its own line in the body

#### Scenario: Duplicate bodies are stored once
- **WHEN** two entities have the same cleaned body
- **THEN** only the first, in the fixed build order, has a document; the other is counted as "duplicate"

### Requirement: Build report
The build SHALL print a report with:
- documents and estimated tokens per book, edition, setting and entity type;
- drop counts by reason;
- the sizes of the validation and quiz sets;
- the skipped book files;
- facts blocks per entity type, book tables placed in a facts block and book tables written as
  their own documents;
- the fields and tables that could not be rendered, by name.

Token counts are labelled as estimates.

#### Scenario: Report after a build
- **WHEN** a build finishes
- **THEN** the report shows the counts above and labels token counts as estimates

#### Scenario: Unrenderable values are reported
- **WHEN** a field value or table cell has a shape the build cannot turn into text
- **THEN** the build does not stop, that value is left out of the facts block, and the report names the field or table and counts it

## ADDED Requirements

### Requirement: Facts block
A document whose entity is a class, subclass, feat, race, subrace, background, item, weapon or
armor, or has an `advancement` field, and has values in its type's fields, SHALL end with a facts
block after the page text: a blank line, the line `Facts:`, then one line per field and each
table under its column labels. Each type uses a fixed list of fields; others are not written.

#### Scenario: Class facts
- **WHEN** the 2014 Rogue class becomes a document
- **THEN** after its page text it has a facts block with lines such as "Hit Die: d8" and "Saving Throws: Dexterity, Intelligence", and a table whose 5th-level row shows "+3", "3d6" and "Uncanny Dodge"

#### Scenario: Feat facts
- **WHEN** a feat with a prerequisite and an ability increase becomes a document
- **THEN** its facts block has a "Prerequisite:" line and an "Ability Score Increase:" line naming the abilities

#### Scenario: Weapon facts
- **WHEN** the 2024 Player's Handbook weapon Battleaxe, whose page text is only its name, becomes a document
- **THEN** its facts block names it a martial melee weapon and has the lines "Damage: 1d8 slashing", "Versatile damage: 1d10", "Properties: versatile", "Mastery: Topple", "Weight: 4 lb." and "Cost: 10 gp"

#### Scenario: Armor facts
- **WHEN** the 2024 Player's Handbook armor Breastplate becomes a document
- **THEN** its facts block names it Medium Armor and has the lines "Base Armor Class: 14", "Weight: 20 lb." and "Cost: 400 gp"

#### Scenario: Advancement table
- **WHEN** an entity has an `advancement` field
- **THEN** its facts block has a table "Level | XP | Proficiency Bonus" with one row per level, such as "5 | 6,500 | +3"

#### Scenario: No facts, no block
- **WHEN** an entity has none of its type's fields, or is of another type (monster, spell, magic item, rule or lore without `advancement`)
- **THEN** its document is the header and page text only, as before

#### Scenario: Page text and ids unchanged
- **WHEN** the documents are rebuilt with facts blocks
- **THEN** every document id that existed before still exists, its text still starts with the same header and page text, and its hold-out set is unchanged

### Requirement: Facts come only from the source
The facts block SHALL contain only values present in the entity's fields or book tables, written
as text. Nothing is computed, filled in or derived from other values. 5etools markup in a value
becomes its plain text.

#### Scenario: Markup becomes text
- **WHEN** a field value is "{@item thieves' tools|PHB}"
- **THEN** the facts block shows "thieves' tools"

#### Scenario: Missing values stay missing
- **WHEN** a class has no `multiclassing` field
- **THEN** its facts block has no multiclassing line, and no value is guessed for it

### Requirement: Book tables placed with their owner
A book table SHALL go into the facts block of the entity in the same book that owns it: a class
whose name equals the table name, or a subclass whose name equals the table name without its
trailing " Spells". A class with an owned book table uses it in place of its own class table
fields, so no table is written twice.

#### Scenario: Class table from the book
- **WHEN** the 2014 Player's Handbook has a table "Rogue" and a class "Rogue"
- **THEN** the Rogue's facts block contains that table once, with its Level, Proficiency Bonus, Sneak Attack and Features columns

#### Scenario: Subclass spell table
- **WHEN** the 2014 Player's Handbook has a table "Life Domain Spells" and a subclass "Life Domain"
- **THEN** the Life Domain's facts block contains that table

### Requirement: Standalone table documents
A book table that no entity owns SHALL become a document of its own: the header names the book and
`Table: <name>`, the body is the table under its column labels, its type is `Table`, and its id is
the table's id. Standalone table documents follow the same metadata and hold-out rules as entity
documents.

#### Scenario: Lookup tables are not documents
- **WHEN** a book has the "Item Types" table (item type code → name)
- **THEN** it is used to name item types in facts blocks, and it is not a document

#### Scenario: Trinket table
- **WHEN** the 2024 Player's Handbook has a table "Trinkets" that no entity owns
- **THEN** there is a document whose text starts with "D&D 5e (2024) · Player's Handbook · Table: Trinkets", its type is "Table", and it has a hold-out set
