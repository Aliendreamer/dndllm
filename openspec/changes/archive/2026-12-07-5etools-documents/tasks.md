# Tasks

## 1. Config

- [x] 1.1 Implement the frozen config dataclasses and loader with `config_util` validation (D2):
  - fields: `source_dir`, `out_dir`, `seed`, `val_fraction`, `quiz_fraction`, `max_tokens`, and
    `sources` entries of `{id, setting, book_kind, title?}` or `{id, skip}`;
  - book kinds: core, supplement, setting, adventure, extra;
  - verify with tests for a valid config and for each invalid case: unknown field, unknown book
    kind, mapped source without setting or kind, skip without reason, duplicate id. Each error
    must name the field.
- [x] 1.2 Check the config against the 5etools indexes, using a tiny fixture 5etools tree
  (`tests/fivetools_fixtures.py`). Verify tests:
  - an index id missing from the config stops the build with an error naming it;
  - a mapped id missing from the indexes or with no data file stops it the same way;
  - skipped sources are listed with their reasons.
- [x] 1.3 Write `configs/5etools.yaml` covering all 159 sources in build order:
  - books, then adventures by publication date;
  - D6 skips: the 18 canonical books, adventures whose parent is one of them, the 5 screens,
    RMR and RMBRE;
  - settings and book kinds for the rest.

  Verify that the config check passes against the real 5etools indexes.

## 2. Rendering (spec: plain-text rendering)

- [x] 2.1 Implement inline-tag rendering (D4: the general display-text rule, the exception
  table, nesting, warnings for unknown tags). Verify tests:
  - the spec example "{@creature goblin|MM|goblins} … {@dice 2d6} … DC {@dc 13}" renders as
    in the spec;
  - each exception tag renders as listed;
  - a nested tag renders correctly;
  - an unknown tag gives its first field and a `tag:<name>` warning.
- [x] 2.2 Implement entry rendering (D5). Verify one fixture test per type:
  - list → "- " lines;
  - table → caption, header and " | " rows;
  - inset → title heading line plus text;
  - read-aloud text;
  - quote → text plus "— by";
  - statblock → "<kind>: <name>" ("Stat block: Goblin", "Recipe: Hogs in Bedrolls");
  - image, gallery and hr → nothing;
  - an unknown type → its strings plus an `entry:<type>` warning.

## 3. Sections and documents (spec: one document per titled section, header, metadata)

- [x] 3.1 Implement section splitting (D3: three heading levels, deeper titles as heading lines,
  untitled text before the first child as its own document, cutting past `max_tokens`, empty
  sections counted). Verify fixture tests for each spec scenario: deeper headings stay inside,
  long section cut with its own heading paths, text before the first subsection kept.
- [x] 3.2 Build document rows in the shared SCHEMA:
  - header line (setting omitted for Multiverse);
  - ids `<source>/<path>` with ` #n` for repeats;
  - `edition` "both", and `source_edition` by the 2024-09-17 cut-off (D7);
  - `book_kind`, setting, title and heading path;
  - warnings in `checks_failed`;
  - `est_tokens`.

  Verify tests:
  - the Curse of Strahd header example, using a fixture with that structure;
  - the Multiverse header;
  - the spec's edition example dates: 2024-05 and 2024-07 give 2014, 2025 gives 2024;
  - the same input gives the same ids.

## 4. Build, hold-outs and report

- [x] 4.1 Implement the build:
  - read only the mapped sources, in config order;
  - drop exact duplicate bodies and count them;
  - `assign(..., stratum=chapter)` with `holdout.json`;
  - `write_documents` to `out_dir`.

  Verify tests:
  - no validation section in `documents.parquet`;
  - sections with warnings are never in quiz;
  - a reprinted section is stored once, by the first source in config order;
  - assignments survive a rebuild and adding a source;
  - a changed seed is refused before writing;
  - two builds are byte-identical;
  - the fixture source folder is unchanged (hash before and after).
- [x] 4.2 Implement the report (documents and estimated tokens per source, book kind, setting
  and source edition; drops by reason; warnings by tag or type; hold-out sizes; skipped sources
  with reasons; estimates labelled). Verify with a fixture test of the printed report.
- [x] 4.3 Add `dndllm 5etools build` (lazy imports; one FAIL line plus a hint for config, index
  and build errors; non-zero exit). Verify CLI tests: help lists the command, a bad config fails
  cleanly, a fixture build prints the report.

## 5. Tokens (spec: token-shards)

- [x] 5.1 Add `dnd_5etools` to `DOMAIN_BUILD` and to `domain_dirs` in `configs/tokenizer.yaml`.
  Verify tests:
  - its validation file maps to val, and documents (train and quiz) map to train;
  - the missing-input hint names `dndllm 5etools build`;
  - tokenizing that source alone after the others leaves their bins and indexes byte-identical.
- [x] 5.2 Add a "5etools documents" section to the README (command, order: 5etools build →
  tokens build `--source dnd_5etools`, local-only data) and new words to `cspell.json`.

## 5a. Full text for pointed-to blocks (spec: full text for recipes, crochet patterns and card decks)

- [x] 5a.1 Copy `recipes.json`, `homecrafts.json` and `decks.json` into `sources/5etools/` and
  check that git-crypt covers them. Fail the build with a message naming a missing file.
- [x] 5a.2 Render amounts and `{@unit}` (D5a). Verify with tests: ½, 1⅓, the word and capital
  flags, and singular or plural units.
- [x] 5a.3 Expand recipe, crochet and deck pointers (D5a). Verify with fixture tests: a recipe
  with an ingredient group, a crochet pattern, a deck whose card ids leave out the source, and an
  unknown pointer that keeps one line and records `ref:recipe`.
- [x] 5a.4 Rebuild. Verify the warnings are empty, no `{=` is left, and show the user one recipe
  and one deck document.

## 6. Gates and real runs

- [x] 6.1 Run the gates (ruff clean; pytest 633 passed, 3 skipped): `uv run ruff check`, `uv run ruff format --check dndllm`,
  `uv run pytest`. Verify they are all green and record the counts here.
- [x] 6.2 Run `dndllm 5etools build` on the real data. Verify:
  - no document contains "{@" (a check over `documents.parquet` and `validation.parquet`);
  - the warnings are reviewed down to a short list, with any remaining ones explained in
    `notes.md`;
  - the hold-out sizes are within 1.5–2.5% and 4–6%;
  - the report table is recorded in `notes.md`;
  - `git crypt status -e` lists the new `data/dnd_5etools/` files as encrypted.
- [x] 6.3 Spot-check 10 random documents (2 adventures, 2 books, 1 extra, 1 table-heavy,
  1 read-aloud, 3 others) and show them to the user for review. Record any rendering fixes.
- [x] 6.4 After asking the user, run `dndllm tokens build --source dnd_5etools`. Verify that
  `dndllm tokens status` shows the source done, the other sources are unchanged, and the token
  counts are in `notes.md`.

## Workflow follow-up

- Simplify pass, then code review (developer-flow), then user approval and a manual check
- Archive the change (create the `dnd-5etools-documents` spec, update `token-shards`) and commit
- Record the decisions and measured numbers in `mem:decisions/5etools-documents`
- Follow-up change: stat blocks (bestiary, spells, items) from sources canonical does not cover
