# Proposal

## Why

The model has to learn D&D from the books, and the books are already cleaned and reviewed as
canonical entities in the C# project (18,043 entities, about 4.5M tokens). A model sees only the
text, though, so the entities need to become training documents that say which edition and book
they come from. Otherwise the 2014 and 2024 rules blend together: 1,774 of the 2024 entities share
a name with a 2014 entity. The quiz and validation hold-outs (phase-1 decision 5) are also picked
at the entity level, so they have to be chosen here, before any Q&A is generated.

## What Changes

- A **D&D document builder** that reads the canonical entity files from
  `../DndMcpAICsharpFun/books/canonical/` (read-only) and writes one training document per entity
  into a local, git-ignored `data/dnd/`. Decisions are recorded in the Serena memory
  `decisions/dnd-documents`.
- **Which entities**: everything the user's review did not decline and that has text, about
  15,200 entities and 4.2M tokens (decision 2 A). The SRD is left out: it has no page text and
  duplicates the 2014 core books (decision 3 A).
- **Which text**: the entity's page text (`canonicalText`), cleaned (decision 1 B):
  - wrapped prose lines and words split across lines are rejoined;
  - the line layout of stat blocks and spell headers is kept;
  - exact duplicates are dropped.
- **A header line in every document**: system, edition, book and entity, for example
  `D&D 5e (2024) · Player's Handbook · Spell: Ice Storm` (decision 4 B). Supplements and setting
  books work with both editions, so their header names no edition (decision 6).
- **Metadata on every document** (decision 5): `system`, `edition`, `setting` (Multiverse,
  Forgotten Realms, Eberron, Exandria, Ravnica, Strixhaven, Ravenloft; an open list), `book_kind`
  (core, supplement or setting), `book`, `type`, and the names of any failed automatic checks
  (decision 2 C).
- **Book mapping in a config file** (`configs/dnd.yaml`): the clean title, setting and book kind
  of each book file, and which files to skip. Adding a book means adding config, not code.
- **Two fixed hold-out sets** (phase-1 decision 5):
  - about 2% of entities are kept out of training completely, for validation loss;
  - about 5% stay in training but are marked "no Q&A", for the knowledge quiz.
  - Both are stratified by edition, book and type, drawn with a fixed seed, and saved as ID lists
    that never change once written.
- A CLI command to build the documents and report counts, tokens, drops and hold-out sizes.

Out of scope:
- The SRD as structured facts for template Q&A (kept as an open option for `qa-generation`).
- The roughly 100 adventure PDFs that have no entities (an open item in phase-1 decision 3).
- Tokenization and the training mix of D&D with general text (Phases 2–4).
- Cosmere (its own change, `cosmere-extraction`), which will reuse the same document shape.

## Capabilities

### New Capabilities

- `dnd-documents`: turning reviewed D&D entities into edition-tagged training documents. This
  covers which entities and which text are used, cleaning, the header, the metadata, the book
  mapping, and the fixed validation and quiz hold-out sets.

### Modified Capabilities

None. `project-tooling` already requires that tests never need the source book folders and that
processed data stays out of version control; this change follows both. `general-corpus` is
unchanged.

## Impact

- New package code under `src/dndllm/dnd/`, a new `dndllm dnd` CLI command group, and a new
  `configs/dnd.yaml`.
- No new dependencies: it reads JSON and writes parquet with the existing `pyarrow`.
- Reads `../DndMcpAICsharpFun/books/canonical/*.json` (about 21 files). It never writes there.
- Writes only to git-ignored `data/dnd/`: about 20 MB of documents and the hold-out ID lists. It
  runs in seconds, with no network and no GPU.
- Tests use small synthetic entity fixtures, never the real books, which are copyrighted.
