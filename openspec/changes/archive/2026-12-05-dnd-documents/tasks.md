# Tasks

## 1. Config and fixtures

- [x] 1.1 Write a test fixture builder `tests/dnd_fixtures.py`. It writes a small synthetic canonical folder: 3–4 book files plus side files (`.report`, `.bak`) and an empty file, in the real schema (`book` header, `entities` with id, type, name, sourceBook, edition, page, canonicalText, disposition, needsReview and checks). The text is invented, never copied from the books, and covers:
  - wrapped and unwrapped prose and a split word;
  - a monster stat block and a spell header;
  - a declined entity, an empty entity, a duplicate body and an entity with a failed check;
  - both editions.
  Verify: a test loads every fixture file as JSON and checks the side files are present.
- [x] 1.2 Write `configs/dnd.yaml` (design D1): the source folder, `data/dnd`, seed, fractions 0.02 and 0.05, and all 21 real book files with titles, settings and book kinds from decision 5. The SRD and `dragonborn-slice.json` are skipped with a reason.
- [x] 1.3 Implement the config dataclasses, loader and validation: unknown fields, a bad `book_kind`, a missing title or setting, and fractions outside (0, 0.5). Verify with tests: the repo config loads, and each invalid field gives an error naming it.

## 2. Cleaning (spec: Cleaned page text)

- [x] 2.1 Implement the joining of split words and wrapped prose (design D2). Verify with unit tests:
  - "dam-\nage" becomes "damage"; "Half-\nElf" keeps its hyphen;
  - wrapped column lines are joined; lines ending in sentence punctuation are not;
  - already unwrapped text is unchanged.
- [x] 2.2 Implement protected lines for spell headers, monster stat lines, section words and bullets. Verify with tests on a fixture spell (each header line stays its own line through `Duration:`, and the prose after it is joined) and a fixture monster (AC, HP, Speed, ability rows, Skills, Senses, Languages and CR stay on separate lines, and the action prose is joined).

## 3. Documents and hold-outs (spec: entities, header, metadata, hold-outs)

- [x] 3.1 Implement entity selection and document building:
  - drop declined and empty entities, and drop duplicate bodies, counting each by reason;
  - unmapped book files are an error;
  - skipped files are listed;
  - add the header line (design D3: type labels, name clean-up) and all metadata columns.
  Verify with fixture tests for each drop reason, the exact header for a 2024 spell, the metadata of one document, and the error for an unmapped file.
- [x] 3.2 Implement the hold-out assignment (design D5): stratified by book and type, largest-remainder split, seeded sha256 ranking, quiz only from entities with no failed checks, append-only `holdout.json`, and missing IDs reported. Verify with tests:
  - the sizes are within the spec range on a larger synthetic set, and every book with at least 100 entities has both sets;
  - no entity with a failed check is in the quiz set;
  - a rebuild keeps every assignment;
  - adding a new book file keeps every earlier assignment, and the lists only grow;
  - a removed entity is reported as missing.
- [x] 3.3 Write the outputs (design D4): `documents.parquet` (train and quiz, build order), `validation.parquet`, and `holdout.json`, each written atomically. Verify with tests: no validation ID is in `documents.parquet`; two builds give byte-identical files; the fixture source folder is byte-identical after a build (checked by hashing every file before and after).

## 4. CLI, report and the real books

- [x] 4.1 Add `dndllm dnd build [--config]` and the report: documents and estimated tokens (labelled as estimates) per book, edition, setting and type; drops by reason; hold-out sizes; skipped files. Errors are a one-line FAIL with a hint and no traceback. Verify with CLI tests: a successful fixture build, a bad config, an unmapped file, and a missing source folder.
- [x] 4.2 Add a "Build the D&D documents" section to the README; verify cspell passes.
- [x] 4.3 Run the gates: `uv run ruff check`, `uv run pytest` (offline, CPU) and cspell; verify all are green and record the counts.
- [x] 4.4 Build from the real books (`uv run dndllm dnd build`). Check by eye about 30 documents across types, books and both editions, and tune the line rules (design D2) until they read right, with tests still green. Verify:
  - about 15,200 documents and about 4.2M tokens;
  - hold-out sizes within the spec range;
  - the source folder is unchanged;
  - `git status` shows no data.
  Record the counts, drops, hold-out sizes and sample observations in `notes.md`.
