# Design

## Context

- See proposal.md (Why) and `specs/dnd-documents/spec.md`. The decisions are in the Serena memories
  `decisions/dnd-documents` (decisions 1–5) and `decisions/phase-1-data` (decision 5, hold-outs).
- Source, measured 2026-12-05: `../DndMcpAICsharpFun/books/canonical/*.json`. Files ending in
  `.overrides`, `.report`, `.errors`, `.warnings` or `.bak` are side files, not books.
  - Each book file is `{schemaVersion, book: {sourceBook, edition, displayName, fileHash},
    entities: [...], tables, choiceSets}`.
  - An entity has `id`, `type`, `name`, `sourceBook`, `edition` (`Edition2014|Edition2024`),
    `page`, `canonicalText`, `fields`, `disposition` (`Accepted|Declined`, missing in the SRD),
    `needsReview`, and `checks: [{name, passed, reason}]`.
  - 21 files: 19 books with text, the SRD (no page text) and an empty `dragonborn-slice.json`.
  - `displayName` is not clean enough for a header ("PlayerHandbook 2014", "Monster Manual 2025"),
    so titles come from config.
- After decisions 1–3: 15,198 entities, about 4.2M tokens (chars/4).
  - About 30% of these entities have page text hard-wrapped at the column width, mostly 40–60
    characters per line. The other 70% already have one paragraph per line.
  - 2,146 entities contain words split across lines ("dam-\nage").
- The general corpus (`src/dndllm/corpus/`) already has the conventions to reuse:
  - YAML config loaded into frozen dataclasses, with errors that name the field;
  - zstd parquet with `id, source, text, est_tokens, sha1`;
  - atomic writes (`.tmp`, then rename);
  - NFC `clean_text`, `est_tokens` (chars/4) and `text_sha1`;
  - one-line `FAIL` messages in the CLI.

## Goals / Non-Goals

**Goals:**

- One fast, offline command (seconds) that turns the book folder into documents and hold-out lists
  that later changes read directly: Phase 2 tokenization and the `qa-generation` change.
- The same document shape as the general corpus, plus metadata columns, so Phase 2 handles both the
  same way.

**Non-Goals:**

- No per-entity text fixes or word lists; the user's review in the C# project is the place for
  that.
- No near-duplicate detection. Revised reprints, such as a Tome of Foes monster updated in Monsters
  of the Multiverse, stay as separate documents because their text differs.
- No splitting or merging of entities. One entity is one document.

## Decisions

### D1. Config: `configs/dnd.yaml`, books listed explicitly

The config holds `source_dir`, `out_dir` (`data/dnd`), `seed`, `val_fraction` (0.02),
`quiz_fraction` (0.05), and a `books` list in build order. Each entry has `file`, `title`, `setting`
and `book_kind`, or `file` plus `skip: <reason>`.

- Any book file in `source_dir` that the config does not list is an error, so a new book is never
  silently missed or silently included.
- The list order is the build order: core books first, then supplements, then setting books. When
  two entities have the same cleaned body, the earlier book keeps the document, so shared text
  stays with the core book.
- Rejected: deriving titles from `displayName` (not clean); a mapping in code (adding a book should
  not need code).

### D2. Cleaning: general line rules, with stat lines protected

Steps, in order:
1. Normalize to NFC.
2. Turn CRLF and CR into LF.
3. Rejoin words split across lines: a line ending in a letter plus "-", followed by a line
   starting with a lowercase letter, is joined without the hyphen. "Diffi-\ncult" becomes
   "Difficult"; a hyphen before a capital letter, as in "Half-\nElf", is kept and the lines are
   joined with it.
4. Rejoin wrapped prose. A line is joined to the next with a space when both of these hold:
   - it looks like a wrapped column line: at least 30 characters, and not ending in `. ! ? : ;`
     or a closing quote or bracket;
   - neither it nor the next line is a protected line.
5. Then apply the shared `clean_text`.

Protected lines are never joined. They are:
- spell header lines, from the name line through `Duration:`;
- monster stat lines: `AC`, `HP`, `Speed`, the ability-score rows and `MOD SAVE` header,
  `Skills`, `Senses`, `Languages`, `CR`, `Saving Throws`, `Damage …`, `Condition Immunities`;
- section words: `Traits`, `Actions`, `Bonus Actions`, `Reactions`, `Legendary Actions`;
- bullet lines starting with `•`.

The rules are type-aware only through these patterns; there is no per-entity logic. Text that is
already unwrapped (70% of entities) passes through unchanged, because its lines end with
punctuation.

- Rejected: rendering from `fields` (decision 1 C); a fixed column width (the width differs by book
  and layout).
- Tuning: during implementation, a sample of about 30 real entities across types and books is
  checked by eye (task 4.x). The rule set is adjusted until the samples read right; the spec's
  scenarios stay fixed.

### D3. Header and names

The header is `{system} ({edition}) · {title} · {Type label}: {name}`, followed by a blank line
and the body.
- System is `D&D 5e`; edition is `2014` or `2024`.
- Only core books are edition-specific (decision 6). Supplements and setting books work with
  either edition, so their header leaves the edition out (`D&D 5e · Xanathar's Guide to
  Everything · …`) and their `edition` is `both`. The rule follows `book_kind`, so a future
  setting book needs no extra config. `source_edition` keeps the C# edition, so nothing is lost.
- Type labels are readable: `MagicItem` becomes `Magic Item`, `DiseasePoison` becomes
  `Disease/Poison`, `VehicleMount` becomes `Vehicle/Mount`, `BastionFacility` becomes
  `Bastion Facility`.
- Names have their whitespace normalized, and a trailing tag that repeats the type is dropped:
  `Invisible [Condition]` becomes `Invisible`.
- The body keeps its own first line, which is usually the name as printed. That is the book's text,
  so it stays.

### D4. Outputs in `data/dnd/`

All outputs are git-ignored and written atomically:

- `documents.parquet`: the train and quiz documents, in build order.
- `validation.parquet`: the validation documents.
- `holdout.json`: `{"seed", "val_fraction", "quiz_fraction", "assignments": {entity_id: "val" |
  "quiz" | "train"}}`. Every entity is listed, train included, so that a rebuild can tell an
  entity it has already seen from a new one. (Found in testing: when train was left implicit, a
  rebuild re-drew those entities.)

The parquet columns are:
- the general-corpus columns: `id` (entity id), `source` (`"dnd"`), `text`, `est_tokens`, `sha1`;
- metadata: `system`, `edition`, `source_edition`, `setting`, `book_kind`, `book` (code), `book_title`, `type`,
  `name`, `page`, `checks_failed` (a list of strings) and `holdout` (`train | quiz | val`).

Rejected: one shard per book (17 MB in total does not need sharding); JSON lines (parquet matches
the corpus and keeps types).

### D5. Hold-out assignment: stratified, seeded, append-only

- **Stratum:** a stratum is a (book, type) pair. The book fixes the edition.
- **Sizes per book:**
  - the validation size is `round(N_book × val_fraction)` over the book's kept entities;
  - the quiz size is `round(N_book × quiz_fraction)` over the book's eligible entities: no failed
    checks, and not already in validation.
- **Spread over types:** each book's size is split across its types by largest remainder, so small
  types are not always rounded to zero.
- **Which entities:** within each stratum, entities are ranked by `sha256(f"{seed}:{id}")`, and the
  lowest-ranked are taken. This ranking is random but fixed, and it doesn't depend on file order.
- **Append-only:**
  - entities already in `holdout.json` keep their set;
  - entities not yet assigned are run through the same rule, with sizes computed from the new
    entities only;
  - entities in the file but no longer in the source stay in the file and are reported as
    "missing";
  - so the lists only grow.

Rejected:
- A pure hash threshold per entity: it's stable, but small books can end up with no validation
  entities at all. At 2% over 50 entities, the chance of none is about 36%.
- Whole-book hold-outs: phase-1 decision 5 C.

### D6. CLI: `dndllm dnd build [--config configs/dnd.yaml]`

- It builds and prints the report: per book, edition, setting and type; drops by reason; hold-out
  sizes; skipped files.
- There's no separate status command; the build takes seconds and is safe to re-run.
- Errors are one `FAIL` line with a hint: config errors, an unmapped book file, or a missing source
  folder.

### D7. Code layout and tests

- **Code:** `src/dndllm/dnd/` holds `config.py`, `clean.py` (line rules), `holdout.py`, `build.py`
  and `report.py`. It reuses `clean_text`, `est_tokens`, `text_sha1` and the atomic write from the
  corpus package. The shared write helper moves to a small common module only if it is needed by
  name.
- **Tests:** the tests build a small synthetic canonical folder in a temporary directory, with the
  same schema and invented text in wrapped and unwrapped styles. They never use the real books.
- **Real books:** checked once by hand in the final task, with the results recorded in
  `notes.md`.

## Risks / Trade-offs

- [An entity's twin in the other edition stays in training while it is held out, e.g. Ice Storm
  2014 vs 2024, so validation loss reads a little optimistic] → Accepted and documented. Validation
  loss is compared across runs, not read as an absolute number. Tying twins together would mean
  guessing which entities are "the same" across revisions.
- [The joining rules sometimes join a short stat-like line or leave a wrapped line split] → Stat
  lines are protected by pattern, and the real-book sample review is a task. Leftover noise is
  small next to 3B tokens of general text.
- [Entities that run on into a neighboring section repeat a little text] → Accepted (decision 2
  A). Their failed checks are in the metadata, and the quiz skips them.
- [The user re-cleans books in the C# project and entity IDs change] → `holdout.json` keeps old
  assignments and reports missing IDs, and new IDs are assigned by the same rule. A held-out
  entity that comes back under a new ID can then be drawn for training, so the report's
  "missing" line is the signal to look. If the validation set must be rebuilt from scratch, that
  is an explicit action: delete `data/dnd/`. (Matching held-out text by hash across IDs was
  considered in code review and left out: the C# IDs are stable slugs.)
- [A crash between the three output files leaves them out of step] → Each file is replaced
  atomically and `holdout.json` is written last, so a rerun with the same books and config redraws
  the same sets and rewrites all three.
- [The source folder is the user's working data] → The build only opens files for reading. A test
  checks that the fixture source folder is byte-identical after a build.

## Open Questions

- Whether the SRD's structured fields feed template Q&A. This is deferred to `qa-generation`
  (decision 3 C) and doesn't affect this change.

## Left for the Cosmere change

The simplify review found two things that only pay off once a second book-based builder exists:

- **A shared document module.** The output schema, the parquet and `holdout.json` writing, and
  `holdout.assign` are not D&D-specific. Move them to a neutral module (for example
  `dndllm/documents.py`) when Cosmere needs them, so both builders write the same columns.
- **System-specific layout lines.** `_PROTECTED` in `dnd/clean.py` mixes general rules (bullets,
  "Label: " fields) with D&D stat-block words ("MOD SAVE", "CR 1"). Split it then: the general
  joining rules stay shared, and each system passes its own stat-line list.

A rule that also protects a bare "Label:" line was tried. It fixed name lists ("Male Adult Names:")
but split "section of / Dungeon Master's Guide:", so it was not kept.
