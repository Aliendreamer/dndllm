# token-shards Specification

## Purpose

Converts every training and validation document into ready-to-train uint16 token files, one set per
source, tied to the tokenizer that made them, so training reads tokens directly and resumes exactly.

## Requirements

### Requirement: Per-source token files
Each source (FineWeb-Edu, Cosmopedia, Gutenberg, D&D, D&D from 5etools, Cosmere) SHALL get its own
token files, split into training and validation. Corpus training shards and the D&D, D&D from
5etools and Cosmere documents (training and quiz hold-out alike) go to training. Corpus validation
shards and the D&D, D&D from 5etools and Cosmere validation files go to validation.

#### Scenario: Splits follow the source data
- **WHEN** all sources are tokenized
- **THEN** every corpus validation document and every D&D, D&D from 5etools or Cosmere validation document is only in that source's validation files, and every other document is only in its training files

#### Scenario: Quiz documents are trained on
- **WHEN** D&D documents marked as quiz hold-out are tokenized
- **THEN** they are in the D&D training files

#### Scenario: New source added after tokenizing
- **WHEN** the D&D from 5etools documents are built after the other sources were tokenized, and tokenizing runs for that source alone
- **THEN** it gets its own token files and index with the current tokenizer, and the other sources' token files are untouched

### Requirement: Token file format
Token files SHALL be flat arrays of little-endian uint16 token IDs. Every document SHALL be
followed by exactly one `<|endoftext|>` token. Documents keep their source order and are not
shuffled, cut or padded.

#### Scenario: Files decode back to the documents
- **WHEN** a token file is read and split at `<|endoftext|>`
- **THEN** decoding each piece gives the NFC form of the matching source document, in source order

#### Scenario: Vocabulary too big for 16 bits
- **WHEN** the tokenizer's vocabulary exceeds 65,536 entries
- **THEN** tokenizing stops before writing anything, with an error saying the vocabulary does not fit uint16

### Requirement: Token index
Each source's token folder SHALL hold an index listing, per file, its split, document count and
token count, plus the tokenizer fingerprint and the input files used. Status SHALL report, per
source and split, the exact document and token counts from the index.

#### Scenario: Status shows exact counts
- **WHEN** status runs after tokenizing
- **THEN** it shows, per source and split, the document and token counts and the total size on disk, and the counts equal the files' contents

### Requirement: Tied to one tokenizer
Token files SHALL only be used with the tokenizer whose fingerprint their index records.

#### Scenario: Tokenizer changed after tokenizing
- **WHEN** tokenizing or loading runs with a tokenizer whose fingerprint differs from the one in a source's index
- **THEN** it stops with an error naming the source and both fingerprints, and says to re-tokenize; nothing is overwritten unless re-tokenizing is asked for explicitly

### Requirement: Resumable, atomic writing
Tokenizing SHALL write each token file atomically and record it in the index only once complete.
An interrupted run continues from the first unfinished input file, and a finished source is
skipped on re-run.

#### Scenario: Resume after interruption
- **WHEN** tokenizing is interrupted partway and run again
- **THEN** finished files are kept untouched, unfinished work is redone, and the result is byte-identical to an uninterrupted run

#### Scenario: Token file missing or cut short
- **WHEN** a file the index lists as finished is missing on disk or smaller than its recorded token count
- **THEN** a re-run tokenizes that file again and leaves the other files untouched

#### Scenario: Interrupted re-tokenize
- **WHEN** a run that re-tokenizes from scratch is interrupted
- **THEN** the hint says to resume with a plain build, because asking to re-tokenize deletes the source's token files again on every run

#### Scenario: Re-run on finished data does nothing
- **WHEN** tokenizing runs again with the same tokenizer and inputs
- **THEN** no file is rewritten and it reports every source as already done

#### Scenario: Corpus extended later
- **WHEN** the general corpus gains new shards after tokenizing
- **THEN** a re-run tokenizes only the new shards and appends them to that source's index, leaving existing token files unchanged
