# cosmere-documents Specification

## Purpose

Turns the Cosmere RPG PDFs into setting-tagged training documents, with the game's icons kept as
word tokens, plus fixed validation and quiz hold-out sets, so the model learns Cosmere rules and
lore and keeps Roshar and Scadrial apart.

## Requirements


### Requirement: Configured book mapping
The build SHALL read only PDF files listed in its config. Each listed file SHALL have a title, a
setting from an open list (for example Stormlight, Mistborn, or none for general material) and a
book kind, or be marked as skipped with a reason. A PDF in the source folder that is not listed
SHALL stop the build before anything is written.

#### Scenario: Every PDF must be mapped
- **WHEN** the source folder holds a PDF that the config does not list
- **THEN** the build stops with an error naming the file and writes nothing

#### Scenario: Invalid config is rejected
- **WHEN** the config has an unknown field, a missing title or setting, or a file listed twice
- **THEN** the build stops with an error naming the field and writes nothing

### Requirement: Reading order
Each page's text SHALL come out in the book's reading order: each column read top to bottom before
the next, and the text of a boxed sidebar kept together rather than mixed into the surrounding
columns.

#### Scenario: Two columns stay apart
- **WHEN** a page has two columns of body text
- **THEN** the document holds the whole first column's text before the second column's text

### Requirement: Icons as tokens
Every game icon drawn in the text SHALL become a word token in square brackets at the place where
the icon sits, for example `[1 action]`, `[2 actions]`, `[reaction]`, `[free action]`,
`[opportunity]` or `[complication]`. An icon's accessibility label decides its token; an icon
without a label SHALL be identified by its shape. A shape next to text that matches no known icon
SHALL be counted in the build report.

#### Scenario: Labelled icon
- **WHEN** a sentence reads "use ▷ to gain ▶ to Disengage" and both icons carry labels
- **THEN** the document text reads "use [free action] to gain [1 action] to Disengage"

#### Scenario: Unlabelled icon
- **WHEN** an icon carries no label but has the shape of a known labelled icon
- **THEN** it becomes the token of that icon

#### Scenario: Heading icon
- **WHEN** an icon stands just before a talent's heading
- **THEN** the token starts that heading's line, for example "[1 action] Stonestance"

#### Scenario: Unknown shape is reported
- **WHEN** a shape next to text matches no known icon
- **THEN** no token is invented and the build report counts the shape for that book

### Requirement: Graphic stat values
Stat values that a book draws as graphics with a text label, such as attribute and defense badges,
SHALL appear in the document text at their place in the stat block.

#### Scenario: Attribute badges in a stat block
- **WHEN** an adversary's stat block draws its attributes as badges labelled
  "Strength 2. Physical Defense 1"
- **THEN** the document's stat block includes that text

### Requirement: One document per titled section
Each document SHALL be one titled section of a book. Sections SHALL start at the configured heading
levels (chapter, section and subsection by default), found by font size; smaller headings SHALL
stay inside the section as lines. A section over the configured size limit (about 1,500 estimated
tokens by default) SHALL be cut again at its next heading level.

#### Scenario: Smaller headings stay inside
- **WHEN** a subsection contains two minor headings
- **THEN** it is one document, and both minor headings appear as lines in its text

#### Scenario: Long section is cut again
- **WHEN** a section is longer than the size limit and has minor headings
- **THEN** it is stored as several documents, cut at those headings, each with its own heading path

### Requirement: Page furniture removed
Text that is page furniture rather than content SHALL NOT appear in documents: running headers,
footers and page numbers at the page edges, drop-cap letters, watermarks, and decorative chapter
numbers or logo text. A line that repeats on many pages but sits inside the body, such as a stat
block's "Health" line, SHALL be kept.

#### Scenario: Running header is dropped
- **WHEN** the same chapter name appears at the top edge of many pages
- **THEN** it is not part of any document

#### Scenario: Repeated body line is kept
- **WHEN** every adversary stat block has a "Health:" line in the body of the page
- **THEN** each stat block's document keeps its own "Health:" line

### Requirement: Front and back matter skipped
Sections whose titles are on the config's skip list (by default contents, index, glossary and
index, acknowledgments and credits) SHALL produce no documents, and the report SHALL count them.

#### Scenario: Table of contents is skipped
- **WHEN** a book starts with a "Contents" section
- **THEN** no document is made from it and the report counts one skipped section

### Requirement: Cleaned text
Wrapped lines SHALL be rejoined into paragraphs, and words split by a hyphen at a line end SHALL be
rejoined, while stat-block lines, talent fields, list items and lines starting with an icon token
keep their own lines. Hyphens stored as soft hyphens SHALL appear as normal hyphens. Sections with
the same cleaned body SHALL be stored once.

#### Scenario: Wrapped paragraph is rejoined
- **WHEN** a paragraph is wrapped over five lines in a column
- **THEN** the document holds it as one line

#### Scenario: Soft hyphens become hyphens
- **WHEN** the PDF stores "thousand-foot-long" with soft hyphens
- **THEN** the document reads "thousand-foot-long"

### Requirement: Header line
Every document's text SHALL start with one header line naming the system, the setting when there is
one, the book title and the section's heading path, followed by a blank line and the body.

#### Scenario: Header names setting, book and section
- **WHEN** the Stormlight Handbook section "Step 3: Attributes" under "Character Creation" becomes a
  document
- **THEN** its text starts with
  "Cosmere (Stormlight) · Stormlight Handbook · Character Creation › Step 3: Attributes"

#### Scenario: General material names no setting
- **WHEN** a section comes from a book whose setting is none
- **THEN** its header starts with "Cosmere · " followed by the book title

### Requirement: Document metadata
Every document SHALL record the same columns as the D&D documents where they apply: an identifier
that stays the same across builds of the same books, the system, setting, book kind, book file and
title, the heading path, the first page, any extraction warnings, its hold-out set, and an estimated
token count using the same rule as the other corpora.

#### Scenario: Documents are traceable and filterable
- **WHEN** any document is inspected
- **THEN** it names its book, setting, heading path and first page, and can be filtered by them

### Requirement: Hold-out sets
About 2% of sections SHALL go to a validation set that is never trained on. About 5% SHALL go to a
quiz set that is trained on but never used for Q&A. Both sets SHALL be spread over books and
chapters, drawn with a fixed seed, and the quiz set SHALL only take sections with no extraction
warnings.

#### Scenario: Validation sections never reach training
- **WHEN** the build writes its outputs
- **THEN** validation sections are only in the validation file, and the training file holds the
  rest

#### Scenario: Quiz sections are trustworthy
- **WHEN** a section has an extraction warning
- **THEN** it is never drawn for the quiz set

### Requirement: Stable hold-out assignments
A section's hold-out set SHALL never change between builds. New sections SHALL be assigned by the
same rule, sections that disappeared SHALL keep their recorded assignment and be reported, and a
changed seed or fraction SHALL stop the build.

#### Scenario: Assignments never change
- **WHEN** the build runs again over the same books and config
- **THEN** every section keeps its set

#### Scenario: Changed seed is refused
- **WHEN** the config's seed differs from the one the sets were drawn with
- **THEN** the build stops with an error and writes nothing

### Requirement: Reproducible local build
The build SHALL run offline, read the source folder without changing it, keep all outputs in a
git-ignored folder, and produce byte-identical outputs when run again over the same books and
config. Re-running after only a config change SHALL NOT need to read the PDFs again.

#### Scenario: Rebuild is identical
- **WHEN** the build runs twice with the same books and config
- **THEN** the output files are byte-identical

#### Scenario: Source folder is untouched
- **WHEN** a build finishes
- **THEN** every file in the source folder is byte-identical to before

### Requirement: Build report
After a build, the command SHALL print, per book and in total: pages read, documents and estimated
tokens, the shortest, median and longest section, sections cut again for size, skipped sections,
icons found by label and by shape, unknown shapes, lines removed as page furniture, duplicates, and
the train, quiz and validation counts.

#### Scenario: Report after a build
- **WHEN** a build finishes
- **THEN** the report shows those counts for every book and labels token counts as estimates
