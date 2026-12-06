# Spec Delta

## MODIFIED Requirements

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
