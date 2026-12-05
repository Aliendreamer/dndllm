# Proposal

## Why

The model starts knowing nothing. Our books are only ~4.5M tokens, about 0.15% of the ~2.5B
tokens the 125M proving model needs to learn English, so it first needs billions of tokens of
general text. This is the longest-running data job (hours of downloading), so it comes first:
it can download in the background while the D&D, Cosmere and Q&A changes are built.

## What Changes

- A **general corpus builder** that downloads, filters and cleans three public sources into
  local, git-ignored text shards:
  - **FineWeb-Edu**: educational web text, the main source.
  - **Cosmopedia**: synthetic textbooks and stories.
  - **Project Gutenberg**: English fiction only, from authors who are public domain.
- The mix (about 70 / 20 / 10) and the token targets live in a config file, not in code.
- **Staged and extendable**: build ~3B tokens now (proving model). Raising the target later
  (to ~7B for the full model) only adds data; nothing already built is downloaded,
  cleaned or reordered again.
- **Resumable**: an interrupted build continues where it stopped. Partial files never count
  as done.
- **Fixed, recorded order**: the dataset versions and the order of source files are pinned and
  recorded, so two builds of the same config produce the same documents in the same order.
- **Fixed validation slices**: a small held-out slice per source that is never used for
  training and never changes when the corpus is extended.
- CLI commands to build the corpus and to show its status: what is done, how many documents
  and estimated tokens per source, and what is left.

Out of scope:
- Tokenization and the uint16 training shards (Phase 2, after the tokenizer exists).
- The D&D documents, the Cosmere extraction and the Q&A pairs (their own Phase 1 changes).
- The training-time mixing of general text with book text (Phase 3/4).

## Capabilities

### New Capabilities

- `general-corpus`: building the general English pretraining text: sources, mix, filtering
  and cleaning, staged extension, resumable downloads, reproducible order, and validation
  slices.

### Modified Capabilities

None. The existing `project-tooling` requirements already cover this change: tests stay offline,
and outputs land in git-ignored locations.

## Impact

- New package code under `src/dndllm/corpus/`, a new `dndllm corpus` CLI command group, and a
  new `configs/corpus.yaml`.
- New dependencies: `huggingface_hub` (pinned dataset downloads with resume) and `pyarrow`
  (reading and writing parquet).
- Network: downloads from Hugging Face (`huggingface.co`, already allowed in the sandbox).
  About **20 GB** of raw downloads for the 3B stage, about 50 GB at 7B. 617 GB is free.
- Disk: everything lands under git-ignored `data/` (raw downloads and cleaned shards).
- No GPU use. No change to other repos or to the book folders.
- Licenses: FineWeb-Edu ODC-By, Cosmopedia Apache-2.0, Gutenberg texts public domain (filtered
  by author death year). The NOTICE file gets attribution lines for the datasets.
