# Tasks

## 1. Source files and config (spec: Configured source mapping)

- [x] 1.1 Copy the bestiary, spell and item files from `/mnt/e/downloads/5etools-v2.28.0/data` into
  `sources/5etools/` (D1) and update `VERSION`. Verify:
  - `git check-attr filter` shows git-crypt for the new files;
  - the hygiene tests pass;
  - the download folder is unchanged.
- [x] 1.2 Add `dnd_config` and `entry_sources` (`{id, alias}`, `{id, setting, title}` or
  `{id, skip}`) to the 5etools config loader (D2). Verify config tests:
  - a valid config loads;
  - an alias of an unknown source, an entry source with neither setting nor alias nor skip, and
    an unknown field each fail, naming the field.
- [x] 1.3 Check entry sources against the data, using the fixture 5etools tree extended with small
  bestiary, spell and item files. Verify tests:
  - an entry source listed nowhere stops the build, naming it;
  - an alias takes its target's setting, title and skip.
- [x] 1.4 Fill `configs/5etools.yaml`: `dnd_config: configs/dnd.yaml`, the `PS*` aliases,
  `TftYP`, and a mapping or skip with a reason for each other entry source. Verify that the
  config check passes against the real data.

## 2. Entries (spec: Entry documents, Copied entries are resolved)

- [x] 2.1 Copy resolution (D3): recursive base lookup over all bestiary files; `replaceTxt` on
  `"*"`; the listed per-field modes; template copies, unknown modes and missing bases skipped with
  their reasons. Verify tests with one real-shaped entry per mode, a copy of a copy, and each skip
  reason.
- [x] 2.2 Entry selection (D2) in config order: skipped source, in canonical (name, kind, edition,
  from the canonical files that `configs/dnd.yaml` lists), duplicate entry, copy failures. Verify
  tests on fixtures:
  - a 2014 entry matching a 2014 canonical entity is skipped, but a 2024 one is not;
  - the earlier source keeps a repeated entry;
  - each reason is counted.

## 3. Entry documents (spec: Entry text, Document metadata, Entry fields)

- [x] 3.1 Render monsters, spells and items to plain text with the existing renderer for entries
  and tags (D4). Verify tests:
  - a fixture monster's text has "Armor Class 12", "Hit Points 13 (3d8)", "Speed 20 ft., fly
    50 ft.", the ability line and "Challenge 1/4", then its traits and actions;
  - a spell's text has its level, school, casting time, range, components, duration and its
    higher-level text;
  - an item's text has its type, rarity and attunement.
- [x] 3.2 Build entry documents (header path "Bestiary"/"Spells"/"Items" › name, ids, the item type
  rule, book kinds, source edition) and write `fields.jsonl` (D5). Verify tests:
  - metadata for each kind, and the four item types;
  - the fields stored under the document id, without provenance keys;
  - two builds are byte-identical.
- [x] 3.3 Hold-out stratum `book · type` for entries, `chapter` for sections (D6). Verify tests:
  - existing section assignments are unchanged when entries are added;
  - entries are drawn for both sets;
  - an entry with a warning never goes to quiz.
- [x] 3.4 Report: entry counts per kind, kept and skipped by reason (spec: Build report). Verify
  with a report test.

## 4. Q&A (spec: qa-pairs Sources and settings, Template pairs)

- [x] 4.1 `load_sources` reads `fields.jsonl` into the fields map for 5etools entry documents.
  Verify tests:
  - an entry document gets template pairs from its fields;
  - a section document gets none;
  - Q&A still works when there is no fields file (D5).

## 5. Gates and the real build

- [x] 5.1 Run the gates: `uv run ruff check`, `uv run ruff format --check dndllm`,
  `uv run pytest`, and cspell on the changed files. Verify they are all green and record the counts
  here. Green on 2026-12-08: ruff clean, 66 files formatted, 755 passed and 3 skipped (no GPU in
  the sandbox), cspell clean on the 26 changed files.
- [x] 5.2 Run `dndllm 5etools build` on the real data. Record in `notes.md`:
  - kept entries and skips per kind and reason (expected about 2,200 monsters, 40 spells,
    650 items);
  - that the section documents and their hold-out sets are unchanged.

  Then show the user a resolved copy (Archduke Zariel of Avernus) next to its base, and a few
  monster, spell and item documents.
- [x] 5.3 Measure the template pairs on entry documents without the model (templates only):
  pairs per field and the "value not in text" rate, against the canonical monsters' rate. Fix
  the renderer where an entry's rate is clearly higher. Record both rates in `notes.md`.
- [x] 5.4 Rebuild the token files (`dndllm tokens build`). Verify that the token index lists the new
  5etools token count, and record it in `notes.md`.

## Workflow follow-up

- Simplify pass, then code review (developer-flow), then user approval and a manual check
- Archive the change (update the `dnd-5etools-documents` and `qa-pairs` specs) and commit
- Update ROADMAP.md (step 2 done) and `mem:decisions/phase-1-data`
- Q&A pilot of the new documents and the full Q&A run only on the user's go-ahead
