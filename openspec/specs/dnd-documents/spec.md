# dnd-documents Specification

## Purpose

Turns the reviewed D&D canonical entities into edition-tagged training documents with metadata,
plus fixed validation and quiz hold-out sets, so the model can tell D&D editions, books and
settings apart.

## Requirements

### Requirement: Configured book mapping
The documents SHALL be built from the canonical entity files in a configured folder. A config file
gives every book file its title for the header, its setting and its book kind (core, supplement or
setting), or marks it as skipped. Settings are an open list. Adding a book means a config change,
not a code change.

#### Scenario: Every book file must be mapped
- **WHEN** the source folder holds an entity file that the config neither maps nor skips
- **THEN** the build stops before writing anything, with an error naming that file

#### Scenario: Invalid config is rejected
- **WHEN** the config has an unknown field, a book kind other than core, supplement or setting, or a missing title or setting
- **THEN** the build stops before writing anything, with an error naming the bad field

#### Scenario: Skipped books contribute nothing
- **WHEN** a book file is marked as skipped (the SRD, an empty file)
- **THEN** none of its entities become documents, and the report lists it as skipped

### Requirement: Reviewed entities only
A document SHALL be made for every entity that the review did not decline and whose page text is
not empty after cleaning. Each entity that is not used is counted under its reason in the build
report.

#### Scenario: Declined and empty entities are dropped
- **WHEN** an entity is marked declined, or its page text is empty after cleaning
- **THEN** it has no document, and the report counts it under "declined" or "empty"

#### Scenario: Accepted entities with failed checks are kept
- **WHEN** an entity was accepted in review but failed some automatic checks
- **THEN** it has a document, and the document's metadata lists the names of the failed checks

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

### Requirement: Header line
Every document's text SHALL start with one header line naming the system, the book title and the
entity type and name, followed by a blank line and the body. Documents from core books also name
their edition in the header; supplements and setting books work with either edition and name none.
The same values are also stored as metadata.

#### Scenario: Header names edition and book
- **WHEN** the 2024 Player's Handbook spell Ice Storm becomes a document
- **THEN** its text starts with "D&D 5e (2024) · Player's Handbook · Spell: Ice Storm", followed by a blank line

#### Scenario: Supplements and setting books name no edition
- **WHEN** a subclass from Xanathar's Guide to Everything becomes a document
- **THEN** its text starts with "D&D 5e · Xanathar's Guide to Everything · Subclass: …", its
  `edition` is "both", and its `source_edition` keeps the edition the book was written for

### Requirement: Document metadata
Every document SHALL record:
- its entity identifier;
- `system`, `edition` (`2014` or `2024` for core books, `both` otherwise), `source_edition` (the
  edition the book was written for), `setting`, `book_kind`, the book code and title, and the
  entity type;
- the names of the failed automatic checks;
- its hold-out set;
- an estimated token count, using the same rule as the general corpus.

#### Scenario: Documents are traceable and filterable
- **WHEN** any document is inspected
- **THEN** it shows its entity identifier, source book and page, and every metadata field above

### Requirement: Hold-out sets
The entities SHALL be split into three sets:
- **validation**: about 2% of entities. Kept out of the training documents and used only for
  validation loss.
- **quiz**: about 5% of entities. In the training documents, but marked so that no Q&A is made
  from them.
- **train**: everything else.

Both hold-out sets are spread over edition, book and type. The quiz set only takes entities with no
failed checks.

#### Scenario: Validation entities never reach training
- **WHEN** the documents are built
- **THEN** no validation entity appears in the training documents, and every validation entity is in the validation output

#### Scenario: Sizes and spread
- **WHEN** the documents are built from the full set of books
- **THEN** the validation set is 1.5–2.5% and the quiz set 4–6% of kept entities, and every book with at least 100 kept entities has entities in both sets

#### Scenario: Quiz entities are trustworthy
- **WHEN** an entity failed any automatic check
- **THEN** it is not in the quiz set

### Requirement: Stable hold-out assignments
The split SHALL be decided by a fixed seed and saved as ID lists. Once an entity is in a set, later
builds never move it. Entities added later get a set by the same rule, and earlier assignments do
not change.

#### Scenario: Assignments never change
- **WHEN** the documents are rebuilt, or rebuilt after a new book file is added
- **THEN** every previously assigned entity keeps its set, and the saved ID lists only grow

### Requirement: Reproducible local build
Building twice from the same entity files and config SHALL produce byte-identical outputs. The
build reads the source folder only and never writes to it. It needs no network or GPU, and writes
only under a git-ignored output folder.

#### Scenario: Rebuild is identical
- **WHEN** the documents are built twice from the same inputs
- **THEN** every output file is byte-identical

#### Scenario: Source folder is untouched
- **WHEN** a build finishes or fails
- **THEN** the canonical source folder is unchanged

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
