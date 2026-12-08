# Spec Delta

## ADDED Requirements

### Requirement: Entry documents
The build SHALL also read the 5etools bestiary, spell and item files and write one document for
each kept monster, spell and item. An entry SHALL be skipped, and counted by reason, when its
source is skipped, when a canonical D&D entity has the same name (case ignored), kind and edition,
when an earlier source in the config's order has the same entry, or when it is an unresolvable
copy.

#### Scenario: Adventure creature becomes a document
- **WHEN** a monster appears only in an adventure's bestiary and in no canonical entity
- **THEN** it has a document, with the adventure's setting and title

#### Scenario: Canonical creature is not repeated
- **WHEN** a 2014 adventure's bestiary has a monster whose name matches a 2014 canonical Monster
  entity
- **THEN** it has no document and is counted as in canonical

#### Scenario: Entries of skipped sources
- **WHEN** a spell's source is skipped in the config
- **THEN** the spell has no document and is counted as skipped source

### Requirement: Copied entries are resolved
A monster written as a copy of another entry with changes SHALL be built from its base (which may
itself be a copy) with the changes applied: text replacements, and replacing, adding, inserting or
removing list items, properties, skills and spells. The base may come from a skipped source. A copy
that applies a creature template, uses an unknown kind of change, or names a base that does not
exist SHALL be skipped and counted.

#### Scenario: A copy changes its base
- **WHEN** a monster is a copy of Zariel with its Multiattack action replaced and its name
  replaced in the text
- **THEN** its document has Zariel's stat block with the new Multiattack and the new name

#### Scenario: A creature template is not applied
- **WHEN** a monster is a copy that applies a creature template
- **THEN** it has no document and is counted as a template copy

### Requirement: Entry text
An entry document's body SHALL be the full entry as plain text, under a header whose heading path
is "Bestiary", "Spells" or "Items" followed by the entry's name. A monster SHALL show its whole stat
block in the books' order, from size and type to legendary actions. A spell SHALL show its level,
school, casting time, range, components, duration and its text. An item SHALL show its type,
rarity, attunement and text.

#### Scenario: A spell's text
- **WHEN** a 3rd-level evocation spell with a higher-level paragraph becomes a document
- **THEN** its text names its level and school, casting time, range, components and duration, and
  contains the higher-level paragraph

#### Scenario: A monster's stat block
- **WHEN** a monster with armor class 12, 13 hit points (3d8) and challenge 1/4 becomes a document
- **THEN** its text contains "Armor Class 12", "Hit Points 13 (3d8)" and "Challenge 1/4"

### Requirement: Entry fields
The build SHALL write, for every entry document, the entry's resolved structured fields, keyed by
the document's identifier and in the same format as the canonical entities' fields.

#### Scenario: Fields follow the document
- **WHEN** a monster entry becomes a document
- **THEN** its fields are stored under that document's identifier, with its armor class, hit
  points and challenge rating

## MODIFIED Requirements

### Requirement: Configured source mapping
The documents SHALL be built from the book and adventure files, and the bestiary, spell and item
files, of a configured 5etools data folder. A config file SHALL list every book and adventure in
the 5etools book and adventure indexes, either mapped or skipped:
- a mapped source gives its setting and its book kind (core, supplement, setting, adventure or
  extra). Its title for the header is the 5etools name unless the config gives another;
- a skipped source gives a reason.

Every other source named by a bestiary, spell or item entry SHALL also be listed, as an alias of a
listed source, as a source of its own with a setting, a title and an edition (2014 or 2024), or
skipped with a reason. The
config SHALL name the D&D build config whose canonical entities are compared against.

Settings are an open list. Adding or skipping a source is a config change, not a code change.

#### Scenario: Every source must be listed
- **WHEN** the 5etools indexes hold a book or adventure that the config neither maps nor skips
- **THEN** the build stops before writing anything, with an error naming that source

#### Scenario: Every entry source must be listed
- **WHEN** a bestiary entry names a source that is neither a listed source nor an alias of one
- **THEN** the build stops before writing anything, with an error naming that source

#### Scenario: An alias takes its source's mapping
- **WHEN** monsters have the source "PSX" and the config makes it an alias of "PS-X"
- **THEN** their documents have the setting and title of "PS-X"

#### Scenario: Listed source missing from 5etools
- **WHEN** the config maps a source that the 5etools indexes or its data files do not have
- **THEN** the build stops before writing anything, with an error naming that source

#### Scenario: Invalid config is rejected
- **WHEN** the config has an unknown field, an unknown book kind, a mapped source without a setting or book kind, or a skipped source without a reason
- **THEN** the build stops before writing anything, with an error naming the bad field

#### Scenario: Skipped sources contribute nothing
- **WHEN** a source is skipped (one the canonical entities already cover, an adventure printed inside such a book, a DM screen)
- **THEN** none of its text or entries becomes a document, and the report lists it with its reason

### Requirement: Document metadata
Every document SHALL record the same columns as the other D&D documents:
- an identifier that stays the same across builds of the same 5etools data;
- `system`;
- `edition` "both";
- `source_edition`: "2024" for sources published on or after 2024-09-17, "2014" otherwise;
- `setting`, `book_kind`, and the source code and title;
- the heading path, and the warnings;
- its hold-out set;
- an estimated token count using the same rule as the other corpora.

A section document's type SHALL be "Section". An entry document's type SHALL be Monster, Spell,
Weapon, Armor, MagicItem or Item, and its book kind SHALL be `bestiary`, `spells` or `items`.

#### Scenario: Documents are traceable and filterable
- **WHEN** any document is inspected
- **THEN** it names its source code and title, setting, book kind, source edition and heading path, and can be filtered by them

#### Scenario: Edition follows the publication date
- **WHEN** documents come from Vecna: Eve of Ruin (2024-05) and Quests from the Infinite Staircase (2024-07) and Forgotten Realms: Heroes of Faerûn (2025)
- **THEN** the first two have source edition 2014, the last has 2024, and all three have edition "both"

#### Scenario: Item types
- **WHEN** a martial weapon, a heavy armor, a rare wondrous item and a mundane tool become documents
- **THEN** their types are Weapon, Armor, MagicItem and Item, and their book kind is items

### Requirement: Hold-out sets
About 2% of documents SHALL go to a validation set that is never trained on. About 5% SHALL go to a
quiz set that is trained on but never used for Q&A training. Both sets SHALL be spread over sources
and chapters for sections, and over sources and types for entries, and drawn with a fixed seed. The
quiz set SHALL only take documents with no warnings.

#### Scenario: Validation sections never reach training
- **WHEN** the build writes its outputs
- **THEN** validation documents are only in the validation file, and the training file holds the rest

#### Scenario: Quiz sections are trustworthy
- **WHEN** a document has a rendering warning
- **THEN** it is never drawn for the quiz set

#### Scenario: Entries join without moving sections
- **WHEN** the build first runs with entry documents
- **THEN** every section keeps its recorded set, and the entries are drawn by the same rule

### Requirement: Reproducible local build
Building twice from the same 5etools data, canonical entities and config SHALL produce
byte-identical outputs. The build only reads the 5etools folder and the canonical entity files and
never writes to them. It needs no network or GPU, and writes only under its output folder, which is
committed only encrypted.

#### Scenario: Rebuild is identical
- **WHEN** the documents are built twice from the same inputs
- **THEN** every output file, including the entry fields, is byte-identical

#### Scenario: Source folder is untouched
- **WHEN** a build finishes or fails
- **THEN** the 5etools folder and the canonical entity files are unchanged

### Requirement: Build report
The build SHALL print a report with:
- documents and estimated tokens per source, book kind, setting and source edition;
- drop counts by reason (empty, duplicate);
- entry counts per kind (monster, spell, item): kept, and skipped by reason (skipped source, in
  canonical, duplicate entry, template copy, unknown change, missing base);
- warning counts by tag or entry type;
- the sizes of the validation and quiz sets;
- the skipped sources with their reasons.

Token counts are labelled as estimates.

#### Scenario: Report after a build
- **WHEN** a build finishes
- **THEN** the report shows the counts above and labels token counts as estimates
