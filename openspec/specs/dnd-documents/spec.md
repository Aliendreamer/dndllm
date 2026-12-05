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

The cleaning uses only general rules, never per-entity edits.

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
- the skipped book files.

Token counts are labelled as estimates.

#### Scenario: Report after a build
- **WHEN** a build finishes
- **THEN** the report shows the counts above and labels token counts as estimates
