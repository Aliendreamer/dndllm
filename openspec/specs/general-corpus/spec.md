# general-corpus Specification

## Purpose

Builds the general English pretraining text: clean, reproducible, extendable text shards from
public sources, mixed by a configurable ratio, with fixed validation slices.

## Requirements

### Requirement: Configured sources and mix
The corpus SHALL be built from the sources named in a config file: FineWeb-Edu, Cosmopedia and
Project Gutenberg. Each source has a share of the total token target (default about 70 / 20 / 10).
Every source is pinned to a fixed dataset version. Changing the mix or the target requires only a
config change, not a code change.

#### Scenario: Build follows the configured mix
- **WHEN** the corpus is built with a target of T estimated tokens and shares of 70 / 20 / 10
- **THEN** each source's training text reaches its share of T, within 2% of T
- **AND** the status report lists the estimated tokens per source

#### Scenario: Invalid config is rejected before any download
- **WHEN** the shares do not add up to 1, a source is unknown, or the target is not positive
- **THEN** the build stops before downloading anything, with an error naming the bad field

### Requirement: Estimated token counts
Until the project tokenizer exists, token counts SHALL be estimates computed by one documented
rule that is the same for every source. Every report labels them as estimates.

#### Scenario: Counts are labeled as estimates
- **WHEN** the status report or the build summary shows token counts
- **THEN** they are labeled as estimates and computed by the same rule for all sources

### Requirement: Gutenberg is limited to public-domain English fiction
From Project Gutenberg the corpus SHALL keep only English books classified as fiction whose
authors all have a known death year at or before a configured cutoff (default 1955). Books
with unknown or missing author dates are excluded. Project Gutenberg license headers and
footers are removed from the text.

#### Scenario: Non-fiction or unknown authors are excluded
- **WHEN** a Gutenberg book is non-fiction, or any author's death year is missing or after the cutoff
- **THEN** that book is not in the corpus

#### Scenario: Gutenberg boilerplate is stripped
- **WHEN** a kept book's text contains Project Gutenberg start/end markers or license text
- **THEN** the stored text contains only the book's own content

### Requirement: Cleaned, deduplicated documents
Every stored document SHALL be Unicode-normalized, trimmed, non-empty, and longer than a configured
minimum length. Exact duplicate documents within a source are stored only once. Every document
records its source and its original identifier.

#### Scenario: Short and duplicate documents are dropped
- **WHEN** a source yields an empty document, one below the minimum length, or the exact text of an earlier document
- **THEN** that document is not stored, and the build summary counts it under its drop reason

#### Scenario: Documents are traceable
- **WHEN** any stored document is inspected
- **THEN** it shows which source it came from and its identifier in that source

### Requirement: Reproducible order
The order of documents SHALL be fixed by the config: the pinned dataset versions, a seed, and a
recorded list of source files in processing order. Two builds of the same config produce the
same documents in the same order.

#### Scenario: Rebuild gives identical output
- **WHEN** the corpus is built twice from the same config into empty directories
- **THEN** both builds contain the same documents in the same order

### Requirement: Staged extension never rewrites existing data
Raising the token target SHALL only add documents after the existing ones. Documents already
built, their order, and the validation slices stay unchanged and are not downloaded or
processed again.

#### Scenario: Extending from 3B to 7B appends only
- **WHEN** a corpus built for a 3B target is rebuilt with a 7B target
- **THEN** the documents of the 3B build are the first documents of the 7B build, byte for byte
- **AND** already-processed source files are neither downloaded nor processed again

#### Scenario: Lowering the target is refused
- **WHEN** the target is set below what is already built
- **THEN** the build refuses, explaining that existing data is never truncated

### Requirement: Resumable builds
An interrupted build SHALL continue from where it stopped when started again. A file that was
being written when the build stopped never counts as complete, and no completed work is repeated.

#### Scenario: Interrupted build resumes
- **WHEN** a build is stopped part-way and started again with the same config
- **THEN** it skips completed work, finishes the rest, and the result equals an uninterrupted build

#### Scenario: Unfinished files are not used
- **WHEN** a build stops while writing an output file
- **THEN** that file is not counted in the status report and is rebuilt on the next run

### Requirement: Fixed validation slices
Each source SHALL have a held-out validation slice of a configured size (default a few million
estimated tokens), taken from a fixed position in that source's recorded order. Validation
documents never appear in the training text, and the slices do not change when the corpus is
extended.

#### Scenario: Validation and training are disjoint
- **WHEN** the corpus is built
- **THEN** no validation document's identifier or text appears in that source's training text

#### Scenario: Validation slice is stable under extension
- **WHEN** the corpus is extended to a larger target
- **THEN** every source's validation slice is byte-for-byte unchanged

### Requirement: Status report
A status command SHALL show, without downloading anything: for each source, the documents and
estimated tokens built for training and validation, its progress towards the target, the dropped
documents by reason, and whether any work is still pending.

#### Scenario: Status before and after a build
- **WHEN** status runs before any build
- **THEN** it reports zero progress for every source and exits successfully
- **WHEN** status runs after a complete build
- **THEN** it reports each source at its target and no pending work

### Requirement: Local, uncommitted outputs
All downloaded and built corpus data SHALL be written under the git-ignored data directory. Tests
SHALL build small corpora from local fixtures, without network access.

#### Scenario: Build output is untracked
- **WHEN** a build writes data
- **THEN** all of it lands under the git-ignored data directory and `git status` shows no new tracked candidates

#### Scenario: Tests run offline
- **WHEN** the test suite runs with no network
- **THEN** all corpus tests pass using local fixture data
